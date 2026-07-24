"""
Context Evaluator
=================
Evaluates if retrieved context is sufficient to answer the question.
"""

import json
import logging
import time
from typing import Optional

# Import both APIs - use new API only for Gemini 3 models
_NEW_API_AVAILABLE = False
try:
    from google import genai as new_genai
    from google.genai import types as genai_types
    _NEW_API_AVAILABLE = True
except ImportError:
    new_genai = None
    genai_types = None

# Always import legacy API for non-Gemini-3 models
import google.generativeai as legacy_genai

from .data_types import (
    AccumulatedContext,
    ContextEvaluation,
    ReasoningStep,
    StepType,
)
from .prompts import (
    CONTEXT_EVALUATION_PROMPT,
    format_entities_for_prompt,
    format_articles_for_prompt,
    format_relationships_for_prompt,
)
from .llm_provider import LLMProvider, GeminiProvider

logger = logging.getLogger(__name__)


class ContextEvaluator:
    """
    Evaluates if retrieved context is sufficient to answer the question.
    
    Responsibilities:
    - Assess entity coverage
    - Assess article coverage
    - Assess relationship coverage
    - Calculate overall confidence score
    - Identify missing information
    - Suggest additional queries if needed
    """
    
    def __init__(
        self,
        model_name: str = "gemini-3-pro-preview",
        temperature: float = 0.1,
        confidence_threshold: float = 0.7,
        api_key: Optional[str] = None,
        provider: Optional[LLMProvider] = None
    ):
        self.temperature = temperature
        self.confidence_threshold = confidence_threshold
        self.api_key = api_key
        
        if provider:
            self.provider = provider
            self.model_name = provider.model_name
        else:
            self.provider = GeminiProvider(model=model_name, api_key=api_key)
            self.model_name = model_name
        
        self.use_new_api = False
        self.client = None
        self.model = None
        
        logger.info(f"ContextEvaluator using {self.provider.provider_name}: {self.provider.model_name} (threshold={confidence_threshold})")
    
    def evaluate(
        self,
        question: str,
        context: AccumulatedContext,
        iteration: int = 1
    ) -> tuple[ContextEvaluation, ReasoningStep]:
        """
        Evaluate if context is sufficient.
        
        Args:
            question: Original user question
            context: Accumulated context from retrieval
            iteration: Current iteration number
            
        Returns:
            Tuple of (ContextEvaluation, ReasoningStep)
        """
        start_time = time.time()
        
        try:
            # Format context for prompt
            entities_text = format_entities_for_prompt(
                [e.to_dict() for e in context.entities]
            )
            articles_text = format_articles_for_prompt(
                [a.to_dict() for a in context.articles]
            )
            relationships_text = format_relationships_for_prompt(
                context.relationships
            )
            
            # Build prompt
            prompt = CONTEXT_EVALUATION_PROMPT.format(
                question=question,
                entity_count=len(context.entities),
                entities_text=entities_text,
                relationship_count=len(context.relationships),
                relationships_text=relationships_text,
                article_count=len(context.articles),
                articles_text=articles_text
            )
            
            # Call LLM via provider
            if self.use_new_api and self.client:
                # Legacy path (unused when provider is set)
                response = self.client.models.generate_content(
                    model=self.model_name,
                    contents=prompt,
                    config=genai_types.GenerateContentConfig(
                        temperature=self.temperature,
                        max_output_tokens=16384,
                    )
                )
                response_text = response.text
            else:
                response_text = self.provider.generate(
                    prompt=prompt,
                    temperature=self.temperature,
                    max_tokens=16384,
                )
            
            # Parse response
            eval_dict = self._parse_json_response(response_text.strip())
            
            # Convert to ContextEvaluation
            evaluation = self._dict_to_evaluation(eval_dict)
            
            duration_ms = int((time.time() - start_time) * 1000)
            
            # Build reason for this step
            reason_for_step = (
                f"Retrieve step đã tìm được {len(context.entities)} entities, {len(context.relationships)} relationships, "
                f"{len(context.articles)} articles. Cần đánh giá context này có đủ thông tin để trả lời câu hỏi không."
            )
            
            # Build decision explanation
            if evaluation.is_sufficient:
                decision_explanation = (
                    f"Confidence = {evaluation.confidence_score:.2f} >= threshold {self.confidence_threshold}. "
                    f"Context ĐỦ thông tin. Tiếp theo: Generate Response."
                )
            else:
                decision_explanation = (
                    f"Confidence = {evaluation.confidence_score:.2f} < threshold {self.confidence_threshold}. "
                    f"Context CHƯA ĐỦ thông tin. Cần: {evaluation.missing_info[:2] if evaluation.missing_info else 'N/A'}. "
                    f"Tiếp theo: Refine Keywords hoặc Direct Fetch."
                )
            
            # Create enhanced reasoning step
            step = ReasoningStep(
                step_name=f"Context Evaluation (Iteration {iteration})",
                step_type=StepType.EVALUATE,
                input_summary=f"Entities: {len(context.entities)}, Articles: {len(context.articles)}, Rels: {len(context.relationships)}",
                output_summary=f"Confidence: {evaluation.confidence_score:.2f}, Sufficient: {evaluation.is_sufficient}",
                full_output={
                    "reason_for_step": reason_for_step,
                    "input_context_summary": {
                        "entity_count": len(context.entities),
                        "article_count": len(context.articles),
                        "relationship_count": len(context.relationships),
                        "entity_names": [e.name for e in context.entities[:10]],
                        "article_numbers": [a.article_number for a in context.articles[:10]]
                    },
                    "evaluation_result": {
                        "confidence_score": evaluation.confidence_score,
                        "is_sufficient": evaluation.is_sufficient,
                        "confidence_threshold": self.confidence_threshold,
                        "entity_coverage": evaluation.entity_coverage,
                        "article_coverage": evaluation.article_coverage,
                        "relationship_coverage": evaluation.relationship_coverage
                    },
                    "missing_info": evaluation.missing_info,
                    "suggestions": evaluation.suggestions,
                    "direct_article_requests": evaluation.direct_article_requests,
                    "evaluation_reasoning": evaluation.evaluation_reasoning,
                    "decision_explanation": decision_explanation,
                    "next_possible_actions": self._get_next_actions(evaluation)
                },
                duration_ms=duration_ms
            )
            
            logger.info(f"✓ Context evaluated: confidence={evaluation.confidence_score:.2f}, sufficient={evaluation.is_sufficient}")
            return evaluation, step
            
        except Exception as e:
            logger.error(f"Context evaluation LLM call failed, using fallback: {e}", exc_info=True)
            # P0 FIX: Use fallback instead of crashing in production
            evaluation = self._fallback_evaluation(context)
            step = self._fallback_step(str(e))
            return evaluation, step
    
    def _get_next_actions(self, evaluation: ContextEvaluation) -> list:
        """Determine possible next actions based on evaluation"""
        actions = []
        if evaluation.is_sufficient:
            actions.append("generate_response")
        else:
            if evaluation.direct_article_requests:
                actions.append(f"direct_fetch: {len(evaluation.direct_article_requests)} articles")
            if evaluation.suggestions:
                actions.append("refine_keywords")
            actions.append("continue_iteration")
        return actions
    
    def _parse_json_response(self, response_text: str) -> dict:
        """Parse JSON from LLM response with auto-fix for truncated JSON"""
        import re
        
        text = response_text.strip()
        
        # Remove markdown code blocks
        if "```json" in text:
            text = text.split("```json")[1].split("```")[0]
        elif "```" in text:
            parts = text.split("```")
            if len(parts) > 1:
                text = parts[1]
        
        text = text.strip()
        
        # Try direct parse first
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass
        
        # Try to find JSON object
        json_match = re.search(r'\{[\s\S]*\}', text)
        if json_match:
            try:
                return json.loads(json_match.group())
            except json.JSONDecodeError:
                pass
        
        # Try to fix truncated JSON (e.g. LLM output cut off mid-string)
        json_match = re.search(r'\{[\s\S]*', text)
        if json_match:
            partial_json = json_match.group()
            
            # Single-pass: track string state AND bracket nesting
            in_string = False
            stack = []  # nesting stack: '{' or '['
            i = 0
            while i < len(partial_json):
                ch = partial_json[i]
                if ch == '\\' and in_string:
                    i += 2
                    continue
                if ch == '"':
                    in_string = not in_string
                elif not in_string:
                    if ch in ('{', '['):
                        stack.append(ch)
                    elif ch == '}' and stack and stack[-1] == '{':
                        stack.pop()
                    elif ch == ']' and stack and stack[-1] == '[':
                        stack.pop()
                i += 1
            
            # Close unclosed string
            if in_string:
                partial_json += '"'
            
            # Remove trailing comma, incomplete key-value pair, or bare key
            partial_json = re.sub(r',\s*$', '', partial_json)
            partial_json = re.sub(r',\s*"[^"]*"\s*:\s*[\d.]*\s*$', '', partial_json)  # key: partial_num
            partial_json = re.sub(r',\s*"[^"]*"\s*:\s*$', '', partial_json)  # key: (no value)
            partial_json = re.sub(r',\s*"[^"]*"\s*$', '', partial_json)      # bare key (no colon)
            # Fix trailing incomplete number (e.g. "score": 0.)
            partial_json = re.sub(r'(:\s*)(\d+)\.\s*$', r'\g<1>\g<2>', partial_json)
            partial_json = re.sub(r',\s*$', '', partial_json)
            
            # Close brackets/braces in LIFO order
            closing_map = {'{': '}', '[': ']'}
            partial_json += ''.join(closing_map[ch] for ch in reversed(stack))
            
            try:
                result = json.loads(partial_json)
                logger.warning(f"Parsed truncated JSON (fixed unclosed strings/brackets)")
                return result
            except json.JSONDecodeError as e2:
                logger.error(f"Failed to fix truncated JSON: {e2}")
                logger.error(f"Attempted fix: {partial_json[:500]}")
        
        raise ValueError(f"Could not parse JSON: {text[:200]}")
    
    def _dict_to_evaluation(self, eval_dict: dict) -> ContextEvaluation:
        """Convert parsed dict to ContextEvaluation"""
        confidence = float(eval_dict.get('confidence_score', 0.5))
        
        # Parse direct_article_requests
        direct_requests = eval_dict.get('direct_article_requests', [])
        if not isinstance(direct_requests, list):
            direct_requests = []
        
        # P0 FIX: Hard-cap direct_article_requests to prevent LLM dumping entire laws
        MAX_DIRECT_REQUESTS = 10
        if len(direct_requests) > MAX_DIRECT_REQUESTS:
            logger.warning(
                f"⚠️ LLM requested {len(direct_requests)} direct articles (cap={MAX_DIRECT_REQUESTS}). "
                f"Truncating to top {MAX_DIRECT_REQUESTS}. This may indicate LLM is dumping an entire law."
            )
            direct_requests = direct_requests[:MAX_DIRECT_REQUESTS]
        
        # Parse article_relevance_scores from LLM
        article_relevance_scores = eval_dict.get('article_relevance_scores', [])
        if not isinstance(article_relevance_scores, list):
            article_relevance_scores = []
        
        return ContextEvaluation(
            confidence_score=confidence,
            is_sufficient=confidence >= self.confidence_threshold,
            missing_info=eval_dict.get('missing_info', []),
            suggestions=eval_dict.get('suggestions', []),
            direct_article_requests=direct_requests,
            evaluation_reasoning=eval_dict.get('evaluation_reasoning', ''),
            article_relevance_scores=article_relevance_scores,
            entity_coverage=float(eval_dict.get('entity_coverage', 0.5)),
            article_coverage=float(eval_dict.get('article_coverage', 0.5)),
            relationship_coverage=float(eval_dict.get('relationship_coverage', 0.5))
        )
    
    def _fallback_evaluation(self, context: AccumulatedContext) -> ContextEvaluation:
        """Fallback evaluation based on simple heuristics"""
        # Simple scoring based on counts
        entity_score = min(len(context.entities) / 5, 1.0)
        article_score = min(len(context.articles) / 3, 1.0)
        rel_score = min(len(context.relationships) / 5, 1.0)
        
        confidence = (entity_score + article_score * 2 + rel_score) / 4
        
        missing = []
        if len(context.entities) < 2:
            missing.append("Cần thêm entities liên quan")
        if len(context.articles) < 1:
            missing.append("Cần tìm điều luật cụ thể")
        
        return ContextEvaluation(
            confidence_score=confidence,
            is_sufficient=confidence >= self.confidence_threshold,
            missing_info=missing,
            suggestions=["Mở rộng tìm kiếm entities", "Tìm điều luật liên quan"],
            evaluation_reasoning="Fallback evaluation based on counts",
            entity_coverage=entity_score,
            article_coverage=article_score,
            relationship_coverage=rel_score
        )
    
    def _fallback_step(self, error: str) -> ReasoningStep:
        """Create fallback reasoning step"""
        return ReasoningStep(
            step_name="Context Evaluation (Fallback)",
            step_type=StepType.EVALUATE,
            input_summary="Evaluation failed",
            output_summary=f"Used fallback due to error: {error[:50]}",
            full_output={"error": error, "fallback": True},
            duration_ms=0
        )
    
    def quick_evaluate(self, context: AccumulatedContext) -> bool:
        """
        Quick evaluation without LLM call.
        Use for fast checks during iteration.
        
        Args:
            context: Current context
            
        Returns:
            True if context looks sufficient
        """
        # Basic heuristics
        has_entities = len(context.entities) >= 2
        has_articles = len(context.articles) >= 1
        has_article_content = any(
            len(a.content) > 100 for a in context.articles
        )
        
        return has_entities and has_articles and has_article_content
