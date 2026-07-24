"""
Citation Response Generator
===========================
Generates responses with proper legal citations.
"""

import json
import logging
import time
import re
from typing import Optional, List, Dict, Any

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
    Citation,
    DraftResponse,
    ReasoningStep,
    StepType,
    WebCitation,
)
from .prompts import (
    CITATION_RESPONSE_PROMPT,
    SIMPLE_CITATION_PROMPT,
    format_entities_for_prompt,
    format_articles_for_prompt,
    format_relationships_for_prompt,
)
from .llm_provider import LLMProvider, GeminiProvider

logger = logging.getLogger(__name__)


class CitationResponseGenerator:
    """
    Generates responses with proper legal citations.
    
    Responsibilities:
    - Generate answer with inline citations [1], [2], etc.
    - Extract and validate citations
    - Format citation references
    - Ensure each claim is supported by evidence
    - Leverage Gemini 3 Pro's built-in thinking for reasoning (if available)
    """
    
    def __init__(
        self,
        model_name: str = "gemini-3-pro-preview",
        temperature: float = 0.3,
        api_key: Optional[str] = None,
        thinking_level: str = "high",
        enable_streaming: bool = True,
        show_thinking: bool = True,
        use_simple_prompt: bool = True,
        provider: Optional[LLMProvider] = None
    ):
        self.temperature = temperature
        self.thinking_level = thinking_level
        self.api_key = api_key
        self.enable_streaming = enable_streaming
        self.show_thinking = show_thinking
        self.use_simple_prompt = use_simple_prompt
        
        if provider:
            self.provider = provider
            self.model_name = provider.model_name
            self.use_thinking = True  # Let provider handle thinking capability
        else:
            self.provider = GeminiProvider(model=model_name, api_key=api_key)
            self.model_name = model_name
            self.use_thinking = "gemini-3" in model_name.lower() or "gemini-2.5-pro" in model_name.lower()
        
        # Keep legacy attributes for backward compat of non-streaming generate()
        if _NEW_API_AVAILABLE and self.use_thinking and not provider:
            self.client = new_genai.Client(api_key=api_key)
            self.model = None
        elif not provider:
            if api_key:
                legacy_genai.configure(api_key=api_key)
            self.model = legacy_genai.GenerativeModel(model_name)
            self.client = None
        else:
            self.client = None
            self.model = None
        
        logger.info(f"CitationResponseGenerator using {self.provider.provider_name}: {self.provider.model_name}")
    
    def generate(
        self,
        question: str,
        context: AccumulatedContext
    ) -> tuple[DraftResponse, ReasoningStep]:
        """
        Generate response with citations.
        
        Args:
            question: Original user question
            context: Accumulated context with entities, articles, relationships
            
        Returns:
            Tuple of (DraftResponse, ReasoningStep)
        """
        start_time = time.time()
        
        try:
            # Format context for prompt
            articles_context = self._format_articles_with_ids(context.articles)
            web_context = self._format_web_context(context)
            
            # Build prompt - use simple or complex based on setting
            if self.use_simple_prompt:
                prompt = SIMPLE_CITATION_PROMPT.format(
                    question=question,
                    articles_context=articles_context,
                    web_context=web_context
                )
                logger.info(f"Using SIMPLE prompt ({len(prompt)} chars)")
            else:
                entities_context = format_entities_for_prompt(
                    [e.to_dict() for e in context.entities]
                )
                relationships_context = format_relationships_for_prompt(
                    context.relationships
                )
                prompt = CITATION_RESPONSE_PROMPT.format(
                    question=question,
                    articles_context=articles_context,
                    entities_context=entities_context,
                    relationships_context=relationships_context,
                    web_context=web_context
                )
                logger.info(f"Using COMPLEX prompt ({len(prompt)} chars)")
            
            # Call LLM - use appropriate API based on model
            gemini_thinking = ""
            
            if self.provider and not self.client and not self.model:
                # Use provider (preferred path when provider is set)
                try:
                    response_text = self.provider.generate(
                        prompt=prompt,
                        temperature=self.temperature,
                        max_tokens=16384
                    )
                    logger.info(f"Generated via provider: {self.provider.provider_name} ({len(response_text)} chars)")
                except Exception as e:
                    logger.error(f"Provider generation failed: {e}")
                    raise
            elif _NEW_API_AVAILABLE and self.use_thinking and self.client:
                # Use new google.genai API for models with thinking capability
                try:
                    # Gemini 3 supports thinking_level, Gemini 2.5 only supports include_thoughts
                    is_gemini_3 = "gemini-3" in self.model_name.lower()
                    
                    if is_gemini_3:
                        thinking_config = genai_types.ThinkingConfig(
                            thinking_level=self.thinking_level,
                            include_thoughts=self.show_thinking
                        )
                    else:
                        # Gemini 2.5-pro: only include_thoughts is supported
                        thinking_config = genai_types.ThinkingConfig(
                            include_thoughts=True
                        )
                    
                    response = self.client.models.generate_content(
                        model=self.model_name,
                        contents=prompt,
                        config=genai_types.GenerateContentConfig(
                            temperature=self.temperature,
                            max_output_tokens=16384,
                            thinking_config=thinking_config
                        )
                    )
                    
                    # Extract native thinking from response parts (following Gemini API docs pattern)
                    response_text = ""
                    try:
                        for part in response.candidates[0].content.parts:
                            if not part.text:
                                continue
                            try:
                                if part.thought:
                                    gemini_thinking += part.text
                                else:
                                    response_text += part.text
                            except AttributeError:
                                # thought attribute doesn't exist, treat as normal text
                                response_text += part.text
                        if gemini_thinking:
                            logger.info(f"✓ Extracted native thinking: {len(gemini_thinking)} chars")
                    except Exception as e:
                        logger.warning(f"Failed to extract thinking from parts: {e}")
                        response_text = response.text
                    
                    if not response_text:
                        response_text = response.text
                        
                except Exception as e:
                    logger.warning(f"New API failed, falling back to legacy: {e}")
                    # Fallback to legacy API
                    import google.generativeai as genai_legacy
                    genai_legacy.configure(api_key=self.api_key)
                    model = genai_legacy.GenerativeModel(self.model_name)
                    response = model.generate_content(
                        prompt,
                        generation_config=genai_legacy.types.GenerationConfig(
                            temperature=self.temperature,
                            max_output_tokens=16384,
                        )
                    )
                    response_text = response.text
            else:
                # Use legacy google.generativeai API
                response = self.model.generate_content(
                    prompt,
                    generation_config=legacy_genai.types.GenerationConfig(
                        temperature=self.temperature,
                        max_output_tokens=16384,
                    )
                )
                response_text = response.text
            
            # Parse response
            response_dict = self._parse_json_response(response_text.strip())
            
            # ALWAYS prioritize native thinking over JSON thinking
            # Native thinking from Gemini 3 is the actual model reasoning
            if gemini_thinking:
                response_dict['thinking'] = gemini_thinking
                logger.info(f"✓ Using native thinking: {len(gemini_thinking)} chars")
            elif not response_dict.get('thinking'):
                response_dict['thinking'] = ""
            
            # Convert to DraftResponse
            draft = self._dict_to_draft_response(response_dict, context)
            
            # If no citations were parsed from JSON, extract from inline [N] references
            if not draft.citations and context.articles:
                draft = self._extract_inline_citations(draft, context)
            
            # Validate citations
            draft = self._validate_citations(draft, context)
            
            duration_ms = int((time.time() - start_time) * 1000)
            
            # Build detailed output with generation info
            full_output = draft.to_dict()
            full_output["reason_for_step"] = (
                f"Reasoning Loop đã thu thập đủ context ({len(context.entities)} entities, "
                f"{len(context.articles)} articles). Bây giờ tổng hợp thông tin và tạo câu trả lời với citations."
            )
            full_output["input_context_summary"] = {
                "entity_count": len(context.entities),
                "article_count": len(context.articles),
                "relationship_count": len(context.relationships),
                "articles_used": [
                    {"article_number": a.article_number, "law_name": a.law_name, "title": a.article_title}
                    for a in context.articles[:10]
                ]
            }
            full_output["generation_details"] = {
                "model_used": self.model_name,
                "prompt_type": "SIMPLE_CITATION_PROMPT",
                "thinking_enabled": bool(gemini_thinking),
                "thinking_length": len(gemini_thinking) if gemini_thinking else 0,
                "citation_count": len(draft.citations),
                "answer_length": len(draft.answer_text)
            }
            full_output["citation_mapping"] = [
                {
                    "citation_id": c.id,
                    "article_number": c.article_number,
                    "law_name": c.law_name,
                    "snippet": c.content_snippet[:100] + "..." if len(c.content_snippet) > 100 else c.content_snippet
                }
                for c in draft.citations
            ]
            full_output["next_action"] = "Chuyển sang Reflect step để kiểm tra hallucination"
            
            # Create reasoning step
            step = ReasoningStep(
                step_name="Response Generation with Citations",
                step_type=StepType.GENERATE,
                input_summary=f"Question: {question[:50]}..., Articles: {len(context.articles)}",
                output_summary=f"Generated answer with {len(draft.citations)} citations",
                full_output=full_output,
                duration_ms=duration_ms
            )
            
            logger.info(f"✓ Response generated with {len(draft.citations)} citations")
            return draft, step
            
        except Exception as e:
            logger.error(f"Response generation failed: {e}")
            return self._fallback_response(question, context), self._fallback_step(str(e))
    
    def generate_stream(
        self,
        question: str,
        context: AccumulatedContext,
        on_thinking: Optional[callable] = None,
        on_text: Optional[callable] = None
    ) -> tuple[DraftResponse, ReasoningStep]:
        """
        Generate response with streaming and thinking display.
        
        Args:
            question: Original user question
            context: Accumulated context with entities, articles, relationships
            on_thinking: Callback for thinking tokens (thinking_text)
            on_text: Callback for response text tokens (text_chunk)
            
        Returns:
            Tuple of (DraftResponse, ReasoningStep)
        """
        start_time = time.time()
        
        if not self.enable_streaming:
            # Fallback to non-streaming
            logger.info("Streaming not available, using standard generation")
            return self.generate(question, context)
        
        # If provider is not Gemini or no client, use provider's streaming
        if not self.client or not _NEW_API_AVAILABLE:
            return self._generate_stream_via_provider(question, context, on_thinking, on_text)
        
        try:
            # Format context for prompt
            articles_context = self._format_articles_with_ids(context.articles)
            web_context = self._format_web_context(context)
            
            # Build prompt - use simple or complex based on setting
            if self.use_simple_prompt:
                prompt = SIMPLE_CITATION_PROMPT.format(
                    question=question,
                    articles_context=articles_context,
                    web_context=web_context
                )
                logger.info(f"Streaming with SIMPLE prompt ({len(prompt)} chars)")
            else:
                entities_context = format_entities_for_prompt(
                    [e.to_dict() for e in context.entities]
                )
                relationships_context = format_relationships_for_prompt(
                    context.relationships
                )
                prompt = CITATION_RESPONSE_PROMPT.format(
                    question=question,
                    articles_context=articles_context,
                    entities_context=entities_context,
                    relationships_context=relationships_context,
                    web_context=web_context
                )
                logger.info(f"Streaming with COMPLEX prompt ({len(prompt)} chars)")
            
            # Stream response
            full_text = ""
            thinking_text = ""
            
            # Gemini 3 supports thinking_level, Gemini 2.5 only supports include_thoughts
            is_gemini_3 = "gemini-3" in self.model_name.lower()
            
            if is_gemini_3:
                thinking_config = genai_types.ThinkingConfig(
                    thinking_level=self.thinking_level,
                    include_thoughts=self.show_thinking
                ) if self.use_thinking else None
            else:
                # Gemini 2.5-pro: only include_thoughts is supported
                thinking_config = genai_types.ThinkingConfig(
                    include_thoughts=True
                ) if self.use_thinking else None
            
            response_stream = self.client.models.generate_content_stream(
                model=self.model_name,
                contents=prompt,
                config=genai_types.GenerateContentConfig(
                    temperature=self.temperature,
                    max_output_tokens=16384,
                    thinking_config=thinking_config
                )
            )
            
            for chunk in response_stream:
                # Follow exact pattern from Gemini API documentation
                try:
                    if chunk.candidates and chunk.candidates[0].content and chunk.candidates[0].content.parts:
                        for part in chunk.candidates[0].content.parts:
                            # Skip empty parts
                            if not part.text:
                                continue
                            
                            # Check if this is thinking content (native thinking)
                            try:
                                if part.thought:
                                    thinking_text += part.text
                                    logger.info(f"🧠 Native thinking chunk: {len(part.text)} chars")
                                    if on_thinking and self.show_thinking:
                                        on_thinking(part.text)
                                else:
                                    full_text += part.text
                                    if on_text:
                                        on_text(part.text)
                            except AttributeError:
                                # If thought attribute doesn't exist, treat as normal text
                                full_text += part.text
                                if on_text:
                                    on_text(part.text)
                except Exception as e:
                    # Fallback: try simple text access
                    try:
                        if chunk.text:
                            full_text += chunk.text
                            if on_text:
                                on_text(chunk.text)
                    except:
                        logger.debug(f"Could not extract text from chunk: {e}")
            
            # Debug: log what the model actually returned
            logger.info(f"📝 Model full_text length: {len(full_text)}, starts with: {full_text[:200]}...")
            
            # Parse response
            response_dict = self._parse_json_response(full_text.strip())
            
            # ALWAYS prioritize native thinking over JSON thinking
            # Native thinking from Gemini 3 is the actual model reasoning
            if thinking_text:
                response_dict['thinking'] = thinking_text
                logger.info(f"✓ Captured native thinking: {len(thinking_text)} chars")
            elif not response_dict.get('thinking'):
                response_dict['thinking'] = ""
            
            # Convert to DraftResponse
            draft = self._dict_to_draft_response(response_dict, context)
            
            # Parse web_citations from LLM response
            draft.web_citations = self._parse_web_citations(response_dict, context)
            
            # If no citations were parsed from JSON, extract from inline [N] references
            if not draft.citations and context.articles:
                draft = self._extract_inline_citations(draft, context)
            
            # Validate citations
            draft = self._validate_citations(draft, context)
            
            duration_ms = int((time.time() - start_time) * 1000)
            
            # Build detailed output with generation info (same as non-streaming)
            full_output = draft.to_dict()
            full_output["reason_for_step"] = (
                f"Reasoning Loop đã thu thập đủ context ({len(context.entities)} entities, "
                f"{len(context.relationships)} relationships, {len(context.articles)} articles). "
                f"Bây giờ tổng hợp thông tin và tạo câu trả lời với citations."
            )
            full_output["input_context_summary"] = {
                "entity_count": len(context.entities),
                "article_count": len(context.articles),
                "relationship_count": len(context.relationships),
            }
            # Include entities detail
            full_output["entities_used"] = [
                {
                    "name": e.name,
                    "entity_type": e.entity_type,
                    "source_ids": e.source_ids[:3] if e.source_ids else []
                }
                for e in context.entities[:30]  # Limit to 30 for UI
            ]
            # Include relationships detail
            full_output["relationships_used"] = [
                {
                    "source": r.get('source_entity', ''),
                    "type": r.get('relation_type', ''),
                    "target": r.get('target_entity', '')
                }
                for r in context.relationships[:30]  # Limit to 30 for UI
            ]
            # Include articles detail
            full_output["articles_used"] = [
                {
                    "article_number": a.article_number,
                    "law_name": a.law_name,
                    "title": a.article_title,
                    "content_preview": a.content[:200] + "..." if len(a.content) > 200 else a.content
                }
                for a in context.articles
            ]
            full_output["generation_details"] = {
                "model_used": self.model_name,
                "prompt_type": "SIMPLE_CITATION_PROMPT (Streaming)",
                "thinking_enabled": bool(thinking_text),
                "thinking_length": len(thinking_text) if thinking_text else 0,
                "citation_count": len(draft.citations),
                "answer_length": len(draft.answer_text)
            }
            full_output["citation_mapping"] = [
                {
                    "citation_id": c.id,
                    "article_number": c.article_number,
                    "law_name": c.law_name,
                    "snippet": c.content_snippet[:100] + "..." if len(c.content_snippet) > 100 else c.content_snippet
                }
                for c in draft.citations
            ]
            full_output["next_action"] = "Chuyển sang Reflect step để kiểm tra hallucination"
            
            # Create reasoning step
            step = ReasoningStep(
                step_name="Response Generation with Citations (Streaming)",
                step_type=StepType.GENERATE,
                input_summary=f"Question: {question[:50]}..., Articles: {len(context.articles)}",
                output_summary=f"Generated answer with {len(draft.citations)} citations",
                full_output=full_output,
                duration_ms=duration_ms
            )
            
            logger.info(f"✓ Response generated (streaming) with {len(draft.citations)} citations")
            return draft, step
            
        except Exception as e:
            logger.error(f"Streaming generation failed: {e}")
            # Fallback to non-streaming
            logger.info("Falling back to non-streaming generation")
            return self.generate(question, context)
    
    def _generate_stream_via_provider(self, question, context, on_thinking=None, on_text=None):
        """Stream generation using the LLM provider abstraction (for Ollama or non-Gemini)"""
        start_time = time.time()
        
        articles_context = self._format_articles_with_ids(context.articles)
        web_context = self._format_web_context(context)
        if self.use_simple_prompt:
            prompt = SIMPLE_CITATION_PROMPT.format(question=question, articles_context=articles_context, web_context=web_context)
        else:
            entities_context = format_entities_for_prompt([e.to_dict() for e in context.entities])
            relationships_context = format_relationships_for_prompt(context.relationships)
            prompt = CITATION_RESPONSE_PROMPT.format(
                question=question, articles_context=articles_context,
                entities_context=entities_context, relationships_context=relationships_context,
                web_context=web_context
            )
        
        logger.info(f"Streaming via provider {self.provider.provider_name} ({len(prompt)} chars)")
        
        full_text, thinking_text = self.provider.generate_stream(
            prompt=prompt,
            temperature=self.temperature,
            max_tokens=16384,
            thinking_level=self.thinking_level,
            show_thinking=self.show_thinking,
            on_thinking=on_thinking,
            on_text=on_text,
        )
        
        response_dict = self._parse_json_response(full_text.strip())
        if thinking_text:
            response_dict['thinking'] = thinking_text
        elif not response_dict.get('thinking'):
            response_dict['thinking'] = ""
        
        draft = self._dict_to_draft_response(response_dict, context)
        draft.web_citations = self._parse_web_citations(response_dict, context)
        if not draft.citations and context.articles:
            draft = self._extract_inline_citations(draft, context)
        draft = self._validate_citations(draft, context)
        
        duration_ms = int((time.time() - start_time) * 1000)
        step = ReasoningStep(
            step_name="Response Generation with Citations (Provider Streaming)",
            step_type=StepType.GENERATE,
            input_summary=f"Question: {question[:50]}..., Articles: {len(context.articles)}",
            output_summary=f"Generated answer with {len(draft.citations)} citations",
            full_output=draft.to_dict(),
            duration_ms=duration_ms
        )
        logger.info(f"✓ Provider streaming response with {len(draft.citations)} citations")
        return draft, step

    def _format_articles_with_ids(self, articles: list) -> str:
        """Format articles with citation IDs for prompt"""
        if not articles:
            return "(Không có điều luật)"
        
        lines = []
        for i, article in enumerate(articles):
            citation_id = f"[{i+1}]"
            
            is_amend = getattr(article, 'is_amendment', False)
            
            header = f"\n### {citation_id} {article.article_number}. {article.article_title}"
            if is_amend:
                header += " ⚠️ VĂN BẢN SỬA ĐỔI (ưu tiên sử dụng thay cho văn bản gốc)"
            lines.append(header)
            lines.append(f"**Văn bản:** {article.law_name}")
            # Show issued_date if available — helps LLM identify newer vs older documents
            issued_date = getattr(article, 'issued_date', '')
            if issued_date:
                lines.append(f"**Ngày ban hành:** {issued_date}")
            if article.chapter_number:
                lines.append(f"**Chương:** {article.chapter_number}")
            lines.append(f"**Nội dung đầy đủ:**")
            
            # Truncate very long articles (e.g., umbrella amendment Điều 1)
            content = article.content
            MAX_ARTICLE_CHARS = 15000
            if len(content) > MAX_ARTICLE_CHARS:
                content = content[:MAX_ARTICLE_CHARS] + f"\n\n... [NỘI DUNG BỊ CẮT BỚT - tổng {len(article.content)} ký tự] ..."
                logger.debug(f"Truncated article {article.article_number} from {len(article.content)} to {MAX_ARTICLE_CHARS} chars")
            
            lines.append(content)
            lines.append("")
        
        return "\n".join(lines)
    
    def _format_web_context(self, context: AccumulatedContext) -> str:
        """Format web search context section for prompt. Returns empty string if no web context."""
        web_text = getattr(context, 'web_search_context', '') or ''
        if not web_text:
            return ""
        
        return f"""
## THÔNG TIN BỔ SUNG TỪ WEB
Dưới đây là kết quả tìm kiếm web bổ sung. Sử dụng [W1], [W2]... để trích dẫn nguồn web.
**LƯU Ý**: Điều luật [1], [2]... là nguồn CHÍNH. Thông tin web chỉ bổ sung thêm.

{web_text}
"""
    
    def _parse_web_citations(self, response_dict: dict, context: AccumulatedContext) -> list:
        """Parse web_citations from LLM JSON response. Falls back to accumulated context citations."""
        from .data_types import WebCitation
        
        web_citations_raw = response_dict.get('web_citations', [])
        web_citations = []
        
        if web_citations_raw:
            # LLM returned web_citations in JSON
            for wc in web_citations_raw:
                web_citations.append(WebCitation(
                    id=wc.get('id', ''),
                    url=wc.get('url', ''),
                    title=wc.get('title', ''),
                    domain='',
                    snippet=wc.get('snippet', ''),
                ))
            logger.info(f"✓ Parsed {len(web_citations)} web citations from LLM JSON")
        elif hasattr(context, 'web_citations') and context.web_citations:
            # Fallback: use web citations from accumulated context (built by ReasoningLoop)
            # Only include ones that are actually referenced in the answer text
            answer_text = response_dict.get('answer_text', '')
            for wc in context.web_citations:
                if wc.id in answer_text:
                    web_citations.append(wc)
            if web_citations:
                logger.info(f"✓ Using {len(web_citations)} web citations from context (referenced in answer)")
            else:
                # Include all if none explicitly referenced
                web_citations = list(context.web_citations)
                if web_citations:
                    logger.info(f"✓ Using all {len(web_citations)} web citations from context")
        
        return web_citations

    def _parse_json_response(self, response_text: str) -> dict:
        """Parse JSON from LLM response with auto-fix for truncated responses"""
        text = response_text
        
        # Log the first 500 chars for debugging
        logger.debug(f"Parsing response (first 500 chars): {text[:500]}")
        
        # Remove markdown code blocks
        if "```json" in text:
            text = text.split("```json")[1].split("```")[0]
        elif "```" in text:
            parts = text.split("```")
            if len(parts) >= 2:
                text = parts[1]
        
        text = text.strip()
        
        # Try direct parse first
        try:
            result = json.loads(text)
            logger.debug(f"Direct JSON parse successful, keys: {result.keys()}")
            return result
        except json.JSONDecodeError as e:
            logger.debug(f"Direct parse failed: {e}")
        
        # Try to find JSON object
        json_match = re.search(r'\{[\s\S]*\}', text)
        if json_match:
            try:
                result = json.loads(json_match.group())
                logger.debug(f"Regex JSON parse successful, keys: {result.keys()}")
                return result
            except json.JSONDecodeError as e:
                logger.debug(f"Regex parse failed: {e}")
        
        # Try to fix truncated JSON
        fixed_text = self._fix_truncated_json(text)
        if fixed_text:
            try:
                result = json.loads(fixed_text)
                logger.debug(f"Fixed JSON parse successful, keys: {result.keys()}")
                return result
            except json.JSONDecodeError as e:
                logger.debug(f"Fixed parse failed: {e}")
        
        # Last resort: try to extract answer_text and citations manually
        answer_match = re.search(r'"answer_text"\s*:\s*"((?:[^"\\]|\\.)*)"\s*,?', text, re.DOTALL)
        if answer_match:
            answer_text = answer_match.group(1)
            # Unescape the string
            answer_text = answer_text.replace('\\n', '\n').replace('\\"', '"').replace('\\\\', '\\')
            
            # Try to extract citations
            citations = []
            citations_match = re.search(r'"citations"\s*:\s*\[([\s\S]*?)\]', text)
            if citations_match:
                try:
                    citations = json.loads(f'[{citations_match.group(1)}]')
                except:
                    pass
            
            logger.info(f"Manual extraction: answer_text length={len(answer_text)}, citations={len(citations)}")
            return {
                "answer_text": answer_text,
                "citations": citations
            }
        
        # If no JSON, treat entire response as answer
        logger.warning(f"Could not parse response JSON, using raw text as answer (length: {len(text)})")
        return {
            "answer_text": text,
            "citations": []
        }
    
    def _fix_truncated_json(self, text: str) -> str:
        """Try to fix truncated JSON by adding missing brackets"""
        if not text.startswith('{'):
            idx = text.find('{')
            if idx == -1:
                return None
            text = text[idx:]
        
        # Count brackets
        open_braces = text.count('{')
        close_braces = text.count('}')
        open_brackets = text.count('[')
        close_brackets = text.count(']')
        
        # Add missing closing brackets/braces
        if open_brackets > close_brackets:
            text += ']' * (open_brackets - close_brackets)
        if open_braces > close_braces:
            text += '}' * (open_braces - close_braces)
        
        # Handle truncated strings
        in_string = False
        escape_next = False
        
        for char in text:
            if escape_next:
                escape_next = False
                continue
            if char == '\\':
                escape_next = True
                continue
            if char == '"':
                in_string = not in_string
        
        # If still in string, close it
        if in_string:
            text = text.rstrip()
            if not text.endswith('"'):
                text += '"'
            # Re-count and close brackets
            open_braces = text.count('{')
            close_braces = text.count('}')
            open_brackets = text.count('[')
            close_brackets = text.count(']')
            if open_brackets > close_brackets:
                text += ']' * (open_brackets - close_brackets)
            if open_braces > close_braces:
                text += '}' * (open_braces - close_braces)
        
        return text
    
    def _dict_to_draft_response(
        self,
        response_dict: dict,
        context: AccumulatedContext
    ) -> DraftResponse:
        """Convert parsed dict to DraftResponse"""
        answer_text = response_dict.get('answer_text', '')
        thinking = response_dict.get('thinking', '')
        citations_list = response_dict.get('citations', [])
        
        # Build article maps for full content lookup
        # 1. Composite key map (article_number|law_name) for exact match
        article_map_composite = {f"{a.article_number}|{a.law_name}": a for a in context.articles}
        # 2. Simple key map (article_number only) as fallback
        article_map_simple = {a.article_number: a for a in context.articles}
        
        citations = []
        for c in citations_list:
            # Try to get full content from context articles
            full_content = ""
            article = None
            art_num = c.get('article_number', '')
            law_name = c.get('law_name', '')
            
            # First try composite key (exact match with law_name)
            composite_key = f"{art_num}|{law_name}"
            if composite_key in article_map_composite:
                article = article_map_composite[composite_key]
                full_content = article.content or ""
            # Fallback to simple key (article_number only)
            elif art_num in article_map_simple:
                article = article_map_simple[art_num]
                full_content = article.content or ""
            
            citation = Citation(
                id=c.get('id', ''),
                article_number=art_num,
                article_title=c.get('article_title', ''),
                law_name=c.get('law_name', ''),
                content_snippet=c.get('content_snippet', '')[:200],
                full_article_id=c.get('full_article_id', ''),
                full_content=full_content
            )
            citations.append(citation)
        
        return DraftResponse(
            answer_text=answer_text,
            citations=citations,
            thinking=thinking
        )
    
    def _extract_inline_citations(
        self,
        draft: DraftResponse,
        context: AccumulatedContext
    ) -> DraftResponse:
        """
        Fallback: extract citations from inline [N] references in answer_text.
        
        When model outputs plain text (not JSON) with [1], [2]... references,
        map those back to the context articles (which were formatted as [1], [2]...).
        """
        import re
        
        # Find all [N] references in the answer text
        refs = set(re.findall(r'\[(\d+)\]', draft.answer_text))
        if not refs:
            logger.info("📋 No inline [N] references found in answer text")
            return draft
        
        logger.info(f"📋 Extracting inline citations from {len(refs)} references: {sorted(refs)}")
        
        citations = []
        for ref_num in sorted(refs, key=int):
            idx = int(ref_num) - 1  # [1] -> index 0
            if 0 <= idx < len(context.articles):
                article = context.articles[idx]
                citation = Citation(
                    id=f"[{ref_num}]",
                    article_number=article.article_number,
                    article_title=article.article_title,
                    law_name=article.law_name,
                    content_snippet=article.content[:200] if article.content else "",
                    full_article_id=article.id,
                    full_content=article.content or ""
                )
                citations.append(citation)
                logger.info(f"  ✓ [{ref_num}] -> {article.article_number} ({article.law_name})")
            else:
                logger.warning(f"  ⚠️ [{ref_num}] -> index {idx} out of range (max {len(context.articles)})")
        
        logger.info(f"📋 Extracted {len(citations)} citations from inline references")
        
        return DraftResponse(
            answer_text=draft.answer_text,
            citations=citations,
            thinking=draft.thinking
        )
    
    def _validate_citations(
        self,
        draft: DraftResponse,
        context: AccumulatedContext
    ) -> DraftResponse:
        """Validate and fix citations against context"""
        valid_citations = []
        
        # Build article maps - use composite key to handle same article_number from different laws
        # 1. Composite key map (article_number|law_name) for exact match
        article_map_composite = {f"{a.article_number}|{a.law_name}": a for a in context.articles}
        # 2. Simple key map (article_number only) as fallback
        article_map_simple = {a.article_number: a for a in context.articles}
        
        # Debug: log article map keys
        logger.info(f"🔍 _validate_citations: article_map keys = {list(article_map_simple.keys())[:10]}...")
        logger.info(f"🔍 _validate_citations: draft has {len(draft.citations)} citations")
        
        for citation in draft.citations:
            logger.info(f"🔍 Processing citation {citation.id}: article_number='{citation.article_number}'")
            
            article = None
            
            # First try composite key (exact match with law_name from LLM response)
            composite_key = f"{citation.article_number}|{citation.law_name}"
            if composite_key in article_map_composite:
                article = article_map_composite[composite_key]
                logger.info(f"✓ Citation {citation.id}: exact match (composite key), full_content length = {len(article.content or '')}")
            # Fallback to simple key (article_number only)
            elif citation.article_number in article_map_simple:
                article = article_map_simple[citation.article_number]
                logger.info(f"✓ Citation {citation.id}: exact match (simple key), full_content length = {len(article.content or '')}")
            else:
                # Try fuzzy match on simple key
                for art_num, art in article_map_simple.items():
                    if citation.article_number in art_num or art_num in citation.article_number:
                        article = art
                        citation.article_number = art_num  # Update to matched key
                        logger.info(f"✓ Citation {citation.id}: fuzzy match with '{art_num}', full_content length = {len(art.content or '')}")
                        break
            
            # Update citation with article info if found
            if article:
                citation.article_title = article.article_title
                citation.law_name = article.law_name
                citation.full_article_id = article.id
                citation.full_content = article.content or ""
                valid_citations.append(citation)
            else:
                logger.warning(f"⚠️ Citation {citation.id}: no match found for '{citation.article_number}'")
                # Still add citation but without full_content
                valid_citations.append(citation)
        
        # Ensure unique citations by both ID and article_number+law_name
        # This prevents duplicate citations for the same article
        seen_ids = set()
        seen_articles = set()  # Track unique article_number + law_name combinations
        unique_citations = []
        
        for i, c in enumerate(valid_citations):
            # Create composite key for article deduplication
            article_key = f"{c.article_number}|{c.law_name}"
            
            # Skip if we already have this citation ID OR this article
            if c.id in seen_ids:
                continue
            
            if article_key in seen_articles:
                # Same article already cited, skip this duplicate
                logger.info(f"⚠️ Skipping duplicate citation {c.id}: same article as existing ({c.article_number})")
                continue
            
            seen_ids.add(c.id)
            seen_articles.add(article_key)
            unique_citations.append(c)
        
        # Renumber citations if we removed duplicates
        if len(unique_citations) != len(valid_citations):
            logger.info(f"✓ Deduplicated citations: {len(valid_citations)} → {len(unique_citations)}")
        
        return DraftResponse(
            answer_text=draft.answer_text,
            citations=unique_citations,
            thinking=draft.thinking
        )
    
    def _fallback_response(
        self,
        question: str,
        context: AccumulatedContext
    ) -> DraftResponse:
        """Generate fallback response"""
        if not context.articles:
            answer = "Xin lỗi, tôi không tìm thấy đủ thông tin trong cơ sở dữ liệu pháp luật để trả lời câu hỏi này."
            return DraftResponse(answer_text=answer, citations=[])
        
        # Build simple answer from articles
        answer_parts = [f"Dựa trên các điều luật tìm được:"]
        citations = []
        
        for i, article in enumerate(context.articles):
            citation_id = f"[{i+1}]"
            answer_parts.append(f"\n- Theo {article.article_number} {citation_id}: {article.article_title}")
            
            citations.append(Citation(
                id=citation_id,
                article_number=article.article_number,
                article_title=article.article_title,
                law_name=article.law_name,
                content_snippet=article.content[:150] if article.content else "",
                full_article_id=article.id,
                full_content=article.content or ""
            ))
        
        return DraftResponse(
            answer_text="\n".join(answer_parts),
            citations=citations
        )
    
    def _fallback_step(self, error: str) -> ReasoningStep:
        """Create fallback reasoning step"""
        return ReasoningStep(
            step_name="Response Generation (Fallback)",
            step_type=StepType.GENERATE,
            input_summary="Generation failed",
            output_summary=f"Used fallback due to error: {error[:50]}",
            full_output={"error": error, "fallback": True},
            duration_ms=0
        )
