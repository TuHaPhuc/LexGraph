"""
Query Planner
=============
Analyzes user questions and creates execution plans.
"""

import json
import logging
import time
from typing import Optional

# Import both APIs
_NEW_API_AVAILABLE = False
try:
    from google import genai as new_genai
    from google.genai import types as genai_types
    _NEW_API_AVAILABLE = True
except ImportError:
    new_genai = None
    genai_types = None

import google.generativeai as legacy_genai

from .data_types import (
    QueryPlan,
    QueryIntent,
    QueryComplexity,
    RetrievalStrategy,
    ReasoningStep,
    StepType,
)
from .prompts import QUERY_ANALYSIS_PROMPT
from .llm_provider import LLMProvider, GeminiProvider

logger = logging.getLogger(__name__)


class QueryPlanner:
    """
    Analyzes user questions and creates query execution plans.
    
    Responsibilities:
    - Analyze query intent (factual, procedural, comparative, etc.)
    - Assess complexity (simple, moderate, complex)
    - Extract keywords (high-level concepts, low-level entities)
    - Select retrieval strategy
    - Decompose complex questions into sub-questions
    """
    
    def __init__(
        self,
        model_name: str = "gemini-3-pro-preview",
        temperature: float = 0.3,
        api_key: Optional[str] = None,
        provider: Optional[LLMProvider] = None
    ):
        """
        Initialize QueryPlanner.
        
        Args:
            model_name: Gemini model to use
            temperature: LLM temperature for planning
            api_key: Optional API key (uses env if not provided)
            provider: Optional LLM provider (overrides model_name/api_key)
        """
        self.temperature = temperature
        
        # Use provider if given, otherwise create Gemini provider for backward compat
        if provider:
            self.provider = provider
            self.model_name = provider.model_name
        else:
            self.provider = GeminiProvider(model=model_name, api_key=api_key)
            self.model_name = model_name
        
        # Keep legacy attributes for backward compat
        self.api_key = api_key
        self.use_new_api = False
        self.client = None
        self.model = None
        
        logger.info(f"QueryPlanner using {self.provider.provider_name}: {self.provider.model_name}")
    
    def plan(self, question: str) -> tuple[QueryPlan, ReasoningStep]:
        """
        Analyze question and create execution plan.
        
        Args:
            question: User's question
            
        Returns:
            Tuple of (QueryPlan, ReasoningStep for trace)
        """
        start_time = time.time()
        
        try:
            # Build prompt
            prompt = QUERY_ANALYSIS_PROMPT.format(question=question)
            
            # Call LLM via provider
            response_text = self.provider.generate(
                prompt=prompt,
                temperature=self.temperature,
                max_tokens=16384,
            )
            
            # Extract JSON from response
            plan_dict = self._parse_json_response(response_text)
            
            # Convert to QueryPlan
            plan = self._dict_to_plan(question, plan_dict)
            
            duration_ms = int((time.time() - start_time) * 1000)
            
            # Build detailed full_output for trace
            plan_output = plan.to_dict()
            
            # Add reason for this step and explanation
            plan_output["reason_for_step"] = (
                "Đây là bước đầu tiên trong pipeline. Phân tích câu hỏi để xác định: "
                "(1) Có phải câu hỏi pháp luật không, (2) Intent/Complexity, (3) Keywords để retrieve."
            )
            
            # Add analysis breakdown
            plan_output["analysis_breakdown"] = {
                "is_legal_question": plan.is_legal_question,
                "non_legal_category": plan.non_legal_category if not plan.is_legal_question else None,
                "intent_detected": plan.intent.value,
                "intent_explanation": self._explain_intent(plan.intent),
                "complexity_assessed": plan.complexity.value,
                "complexity_explanation": self._explain_complexity(plan.complexity),
                "strategy_selected": plan.retrieval_strategy.value,
                "strategy_explanation": self._explain_strategy(plan.retrieval_strategy),
                "keywords_extracted": plan.initial_keywords,
                "sub_questions": plan.sub_questions if plan.sub_questions else []
            }
            
            # Add next action
            if plan.is_legal_question:
                plan_output["next_action"] = f"Chuyển sang Retrieve với keywords: {plan.initial_keywords.get('low_level', [])}"
            else:
                plan_output["next_action"] = f"Route sang xử lý câu hỏi {plan.non_legal_category} (không cần retrieve)"
            
            # Create reasoning step
            step = ReasoningStep(
                step_name="Query Analysis & Planning",
                step_type=StepType.PLANNING,
                input_summary=f"Question: {question}",
                output_summary=f"Intent: {plan.intent.value}, Complexity: {plan.complexity.value}, Strategy: {plan.retrieval_strategy.value}",
                full_output=plan_output,
                duration_ms=duration_ms
            )
            
            logger.info(f"✓ Query planned: intent={plan.intent.value}, complexity={plan.complexity.value}")
            return plan, step
            
        except Exception as e:
            logger.error(f"Query planning failed: {e}")
            # Return fallback plan
            return self._fallback_plan(question), self._fallback_step(question, str(e))
    
    def _parse_json_response(self, response_text: str) -> dict:
        """Parse JSON from LLM response with auto-fix for truncated JSON"""
        import re
        
        text = response_text.strip()
        
        # Remove markdown code blocks if present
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
        
        # Try to find JSON object in text
        json_match = re.search(r'\{[\s\S]*\}', text)
        if json_match:
            try:
                return json.loads(json_match.group())
            except json.JSONDecodeError:
                pass
        
        # Try to fix truncated JSON by adding closing brackets
        json_match = re.search(r'\{[\s\S]*', text)
        if json_match:
            partial_json = json_match.group()
            # Count open brackets
            open_braces = partial_json.count('{') - partial_json.count('}')
            open_brackets = partial_json.count('[') - partial_json.count(']')
            
            # Try to fix by adding missing closures
            fixed_json = partial_json
            # Remove trailing comma if any
            fixed_json = re.sub(r',\s*$', '', fixed_json)
            # Add missing brackets
            fixed_json += ']' * open_brackets
            fixed_json += '}' * open_braces
            
            try:
                return json.loads(fixed_json)
            except json.JSONDecodeError:
                pass
        
        raise ValueError(f"Could not parse JSON from response: {text[:200]}")
    
    def _dict_to_plan(self, question: str, plan_dict: dict) -> QueryPlan:
        """Convert parsed dict to QueryPlan object"""
        
        # First, check if this is a legal question
        is_legal = plan_dict.get('is_legal_question', True)
        non_legal_category = plan_dict.get('non_legal_category', None)
        non_legal_response = plan_dict.get('non_legal_response', None)
        
        # If non-legal question, return minimal plan with routing info and response
        if not is_legal:
            return QueryPlan(
                original_query=question,
                intent=QueryIntent.FACTUAL,  # Default
                complexity=QueryComplexity.SIMPLE,
                sub_questions=[],
                retrieval_strategy=RetrievalStrategy.HYBRID,
                initial_keywords={"high_level": [], "low_level": []},
                reasoning=plan_dict.get('reasoning', ''),
                is_legal_question=False,
                non_legal_category=non_legal_category,
                non_legal_response=non_legal_response  # Include direct response
            )
        
        # Parse intent
        intent_str = plan_dict.get('intent', 'factual').lower()
        try:
            intent = QueryIntent(intent_str)
        except ValueError:
            intent = QueryIntent.FACTUAL
        
        # Parse complexity
        complexity_str = plan_dict.get('complexity', 'simple').lower()
        try:
            complexity = QueryComplexity(complexity_str)
        except ValueError:
            complexity = QueryComplexity.SIMPLE
        
        # Parse retrieval strategy
        strategy_str = plan_dict.get('retrieval_strategy', 'hybrid').lower()
        try:
            strategy = RetrievalStrategy(strategy_str)
        except ValueError:
            strategy = RetrievalStrategy.HYBRID
        
        # Parse keywords
        keywords = plan_dict.get('keywords', {})
        if not isinstance(keywords, dict):
            keywords = {"high_level": [], "low_level": []}
        
        return QueryPlan(
            original_query=question,
            intent=intent,
            complexity=complexity,
            sub_questions=plan_dict.get('sub_questions', []),
            retrieval_strategy=strategy,
            initial_keywords={
                "high_level": keywords.get('high_level', []),
                "low_level": keywords.get('low_level', [])
            },
            reasoning=plan_dict.get('reasoning', ''),
            is_legal_question=True,
            non_legal_category=None
        )
    
    def _fallback_plan(self, question: str) -> QueryPlan:
        """Create fallback plan when LLM fails"""
        # Simple keyword extraction
        keywords = self._extract_keywords_simple(question)
        
        return QueryPlan(
            original_query=question,
            intent=QueryIntent.FACTUAL,
            complexity=QueryComplexity.MODERATE,
            sub_questions=[],
            retrieval_strategy=RetrievalStrategy.HYBRID,
            initial_keywords=keywords,
            reasoning="Fallback plan due to LLM error"
        )
    
    def _fallback_step(self, question: str, error: str) -> ReasoningStep:
        """Create fallback reasoning step"""
        return ReasoningStep(
            step_name="Query Analysis & Planning (Fallback)",
            step_type=StepType.PLANNING,
            input_summary=f"Question: {question}",
            output_summary=f"Used fallback plan due to error: {error}",
            full_output={"error": error, "fallback": True},
            duration_ms=0
        )
    
    def _extract_keywords_simple(self, question: str) -> dict:
        """Simple keyword extraction without LLM"""
        import re
        
        # Remove common question words
        stopwords = [
            'là', 'gì', 'như', 'thế', 'nào', 'bao', 'nhiêu', 'khi',
            'có', 'được', 'không', 'những', 'các', 'của', 'và', 'hoặc',
            'trong', 'theo', 'với', 'cho', 'đến', 'từ', 'về', 'bởi'
        ]
        
        # Tokenize
        words = re.findall(r'\b\w+\b', question.lower())
        
        # Filter stopwords
        keywords = [w for w in words if w not in stopwords and len(w) > 2]
        
        # Legal domain keywords as high-level
        legal_keywords = [
            'luật', 'điều', 'khoản', 'nghị định', 'thông tư',
            'quyền', 'nghĩa vụ', 'hợp đồng', 'lao động', 'hôn nhân',
            'dân sự', 'hình sự', 'hành chính', 'kinh doanh'
        ]
        
        high_level = [k for k in keywords if any(lk in k for lk in legal_keywords)]
        low_level = [k for k in keywords if k not in high_level]
        
        return {
            "high_level": high_level,
            "low_level": low_level
        }
    
    def _explain_intent(self, intent: QueryIntent) -> str:
        """Explain what the intent means"""
        explanations = {
            QueryIntent.FACTUAL: "Câu hỏi về sự kiện, con số, thông tin cụ thể trong luật",
            QueryIntent.PROCEDURAL: "Câu hỏi về quy trình, thủ tục, các bước thực hiện",
            QueryIntent.COMPARATIVE: "Câu hỏi so sánh giữa các đối tượng, trường hợp pháp lý",
            QueryIntent.MULTI_PART: "Câu hỏi có nhiều phần cần trả lời riêng",
            QueryIntent.DEFINITIONAL: "Câu hỏi về định nghĩa, khái niệm pháp lý",
            QueryIntent.CONDITIONAL: "Câu hỏi về điều kiện (nếu...thì...), các trường hợp áp dụng"
        }
        return explanations.get(intent, "Unknown intent")
    
    def _explain_complexity(self, complexity: QueryComplexity) -> str:
        """Explain what the complexity means"""
        explanations = {
            QueryComplexity.SIMPLE: "Đơn giản - 1 entity, 1 điều luật, trả lời trực tiếp",
            QueryComplexity.MODERATE: "Trung bình - 2-3 entities, cần tổng hợp từ nhiều điều luật",
            QueryComplexity.COMPLEX: "Phức tạp - nhiều entities, cần reasoning phức tạp"
        }
        return explanations.get(complexity, "Unknown complexity")
    
    def _explain_strategy(self, strategy: RetrievalStrategy) -> str:
        """Explain what the strategy means"""
        explanations = {
            RetrievalStrategy.ENTITY_FOCUSED: "Tập trung tìm entities (người, quyền, nghĩa vụ)",
            RetrievalStrategy.RELATIONSHIP_FOCUSED: "Tập trung tìm relationships giữa các entities",
            RetrievalStrategy.HYBRID: "Kết hợp cả entities và relationships để có context đầy đủ",
            RetrievalStrategy.ARTICLE_DIRECT: "Tìm trực tiếp điều luật cụ thể theo số điều"
        }
        return explanations.get(strategy, "Unknown strategy")
