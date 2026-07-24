"""
Reasoning Loop
==============
Iterative retrieve-evaluate-decide cycle.
"""

import json
import logging
import re
import time
from typing import Optional, List, Dict, Any
from dataclasses import dataclass, field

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
    AccumulatedContext,
    ContextEvaluation,
    RetrievedEntityWithProvenance,
    RetrievedArticleWithContext,
    EntityArticleMapping,
    ReasoningStep,
    StepType,
    WebCitation,
)
from .context_evaluator import ContextEvaluator
from .prompts import KEYWORD_REFINEMENT_PROMPT
from .llm_provider import LLMProvider, GeminiProvider

logger = logging.getLogger(__name__)


@dataclass
class IterationResult:
    """Result of one iteration in the reasoning loop"""
    iteration: int
    context: AccumulatedContext
    evaluation: ContextEvaluation
    should_continue: bool
    refined_keywords: Optional[Dict[str, List[str]]] = None


class ReasoningLoop:
    """
    Implements iterative retrieve-evaluate-decide cycle.
    
    Flow:
    1. Retrieve context based on current plan/keywords
    2. Evaluate if context is sufficient
    3. Decide: proceed or continue with refined keywords
    4. Repeat until sufficient or max iterations
    """
    
    def __init__(
        self,
        context_retriever,  # ContextRetriever from existing query module
        evaluator: ContextEvaluator,
        model_name: str = "gemini-3-pro-preview",
        max_iterations: int = 2,
        confidence_threshold: float = 0.7,
        api_key: Optional[str] = None,
        provider: Optional[LLMProvider] = None,
        tavily_service=None,  # Optional TavilySearchService for web search augmentation
    ):
        self.retriever = context_retriever
        self.evaluator = evaluator
        self.max_iterations = max_iterations
        self.confidence_threshold = confidence_threshold
        self.model_name = model_name
        self.tavily_service = tavily_service  # None = no web search
        
        # Use provider for keyword refinement LLM calls
        if provider:
            self.provider = provider
        else:
            self.provider = GeminiProvider(model=model_name, api_key=api_key)
        
        # Keep legacy attributes for backward compat (unused when provider is set)
        self.use_new_api = False
        self.client = None
        self.model = None
        self.temperature = 0.2
        
        # Cache for retrieval results (keyword_hash -> context)
        self._retrieval_cache = {}
        
        logger.info(f"ReasoningLoop initialized (max_iterations={max_iterations}, provider={self.provider.provider_name}: {self.provider.model_name})")

    def _detect_explicit_article_refs(self, question: str) -> List[Dict[str, str]]:
        """
        P1 FIX: Detect explicit article references in the query for early direct fetch.
        
        Patterns detected:
        - "Điều 134" / "điều 134"
        - "Điều 134 Bộ luật Hình sự"
        - "Điều 117 BLDS 2015"
        - "theo Điều 125 của Bộ luật Dân sự"
        
        Returns:
            List of {article_number, law_name} dicts
        """
        detected = []
        
        # Pattern: Điều + number, optionally followed by law name
        # Examples: "Điều 134", "Điều 117 Bộ luật Dân sự 2015", "điều 125 BLDS"
        pattern = r'[Đđ]iều\s+(\d+)(?:\s+(?:của\s+)?([^,.\n?]+?))?(?=[,.\n?]|$|\s+(?:quy định|thì|và|hoặc|hay|nếu|khi|nếu|cho|là|để|về))'
        
        matches = re.findall(pattern, question, re.IGNORECASE)
        
        # Law name keyword mapping (normalize common abbreviations)
        law_keywords = {
            'hình sự': 'Bộ luật Hình sự 2015',
            'BLHS': 'Bộ luật Hình sự 2015',
            'dân sự': 'Bộ luật Dân sự 2015',
            'BLDS': 'Bộ luật Dân sự 2015',
            'lao động': 'Bộ luật Lao động 2019',
            'BLLĐ': 'Bộ luật Lao động 2019',
            'hôn nhân': 'Luật Hôn nhân và Gia đình 2014',
            'doanh nghiệp': 'Luật Doanh nghiệp 2020',
        }
        
        for article_num, law_hint in matches:
            law_name = ""
            
            # Try to match law name from hint
            if law_hint:
                law_hint_lower = law_hint.lower().strip()
                for keyword, full_name in law_keywords.items():
                    if keyword.lower() in law_hint_lower:
                        law_name = full_name
                        break
                
                # If still no match, use raw hint if it looks like a law name
                if not law_name and len(law_hint) > 5:
                    law_name = law_hint.strip()
            
            # Also try to detect law from context in the question
            if not law_name:
                question_lower = question.lower()
                for keyword, full_name in law_keywords.items():
                    if keyword.lower() in question_lower:
                        law_name = full_name
                        break
            
            detected.append({
                "article_number": article_num,
                "law_name": law_name,
                "reason": "Explicit article reference detected in query"
            })
        
        # Deduplicate by article_number + law_name
        seen = set()
        unique_detected = []
        for item in detected:
            key = f"{item['article_number']}_{item['law_name']}"
            if key not in seen:
                seen.add(key)
                unique_detected.append(item)
        
        if unique_detected:
            logger.info(f"P1: Detected {len(unique_detected)} explicit article refs in query: {unique_detected}")
        
        return unique_detected


    
    def run(
        self,
        question: str,
        plan: QueryPlan,
        on_step: Optional[callable] = None
    ) -> tuple[AccumulatedContext, List[ReasoningStep]]:
        """
        Run the reasoning loop.
        
        Args:
            question: Original user question
            plan: Query plan from planner
            on_step: Optional callback for real-time step updates
            
        Returns:
            Tuple of (AccumulatedContext, List[ReasoningStep])
        """
        # Clear cache for new query
        self._retrieval_cache = {}
        self._fetched_cache = set()  # Reset dedup cache for new query
        self._current_question = question  # Store for law-name search in _fetch_direct_articles
        
        steps = []
        accumulated = AccumulatedContext()
        current_keywords = plan.initial_keywords.copy()
        
        def emit_step(step):
            """Helper to emit step and add to list"""
            steps.append(step)
            if on_step:
                try:
                    on_step(step.to_dict())
                except Exception as e:
                    logger.warning(f"Step callback error: {e}")
        
        # P1 FIX: Early direct article fetch for explicit references in query
        explicit_refs = self._detect_explicit_article_refs(question)
        if explicit_refs:
            logger.info(f"P1: Performing early direct article fetch for {len(explicit_refs)} detected refs")
            
            # Emit steps for each article being fetched
            for i, req in enumerate(explicit_refs):
                early_step = ReasoningStep(
                    step_name=f"Early Article Fetch {i+1}/{len(explicit_refs)}",
                    step_type=StepType.RETRIEVE,
                    input_summary=f"Điều {req.get('article_number', '?')} - {req.get('law_name', 'detecting...')}",
                    output_summary="P1: Early fetch for explicit article ref in query",
                    full_output={
                        "article_number": req.get('article_number'),
                        "law_name": req.get('law_name'),
                        "reason": req.get('reason'),
                        "status": "early_fetch"
                    },
                    duration_ms=0
                )
                emit_step(early_step)
            
            # Fetch the articles
            early_direct_step, early_articles = self._fetch_direct_articles(explicit_refs, 0)
            emit_step(early_direct_step)
            
            # Add to accumulated context early
            if early_articles:
                for article in early_articles:
                    accumulated.articles.append(article)
                logger.info(f"P1: Pre-loaded {len(early_articles)} articles from explicit refs")
        
        for iteration in range(1, self.max_iterations + 1):
            logger.info(f"=== Reasoning Loop Iteration {iteration}/{self.max_iterations} ===")
            
            # Step 1: Retrieve
            retrieve_step, new_context = self._retrieve(
                question, current_keywords, plan.retrieval_strategy.value, iteration
            )
            emit_step(retrieve_step)
            
            # Merge into accumulated context
            accumulated.merge(new_context)
            
            # Record iteration history
            accumulated.iteration_history.append({
                "iteration": iteration,
                "keywords_used": current_keywords,
                "entities_found": len(new_context.entities),
                "articles_found": len(new_context.articles)
            })
            
            # Step 1.5: Web Search (only on iteration 1, only if tavily_service is provided)
            if iteration == 1 and self.tavily_service:
                web_step = self._execute_web_search(question, accumulated)
                emit_step(web_step)
            
            # Step 2: Evaluate (includes per-article relevance scoring)
            evaluation, eval_step = self.evaluator.evaluate(
                question, accumulated, iteration
            )
            emit_step(eval_step)
            
            # Step 2.1: Apply LLM relevance scores — filter out irrelevant articles
            if evaluation.article_relevance_scores:
                relevance_threshold = 0.3
                before_count = len(accumulated.articles)
                filtered_articles = []
                removed_articles = []
                
                for i, article in enumerate(accumulated.articles):
                    # Always keep amendment articles (they provide updated law text)
                    if getattr(article, 'is_amendment', False):
                        filtered_articles.append(article)
                        continue
                    
                    # Find matching score (index is 1-based in LLM output)
                    score_entry = next(
                        (s for s in evaluation.article_relevance_scores if s.get('index') == i + 1),
                        None
                    )
                    if score_entry:
                        llm_relevance = float(score_entry.get('relevance', 1.0))
                        article.relevance_score = llm_relevance  # Override heuristic score with LLM score
                        if llm_relevance >= relevance_threshold:
                            filtered_articles.append(article)
                        else:
                            removed_articles.append({
                                "article": article.article_number,
                                "law": article.law_name,
                                "relevance": llm_relevance,
                                "reason": score_entry.get('reason', '')
                            })
                    else:
                        # No score for this article — keep it (safe default)
                        filtered_articles.append(article)
                
                accumulated.articles = filtered_articles
                
                if removed_articles:
                    logger.info(f"🗑️ Filtered {len(removed_articles)} irrelevant articles (relevance < {relevance_threshold}):")
                    for r in removed_articles:
                        logger.info(f"   ✗ {r['article']} - {r['law']} (relevance={r['relevance']:.2f}: {r['reason']})")
                    
                    # Emit filtering step
                    filter_step = ReasoningStep(
                        step_name=f"Article Relevance Filter (Iteration {iteration})",
                        step_type=StepType.EVALUATE,
                        input_summary=f"{before_count} articles → {len(filtered_articles)} kept",
                        output_summary=f"Removed {len(removed_articles)} irrelevant articles (relevance < {relevance_threshold})",
                        full_output={
                            "reason_for_step": "LLM đánh giá relevance từng điều luật — loại bỏ các điều không liên quan đến câu hỏi",
                            "threshold": relevance_threshold,
                            "before_count": before_count,
                            "after_count": len(filtered_articles),
                            "removed_articles": removed_articles,
                            "kept_articles": [
                                {"article": a.article_number, "law": a.law_name, "relevance": a.relevance_score}
                                for a in filtered_articles
                            ]
                        },
                        duration_ms=0
                    )
                    emit_step(filter_step)
                else:
                    logger.info(f"✓ All {before_count} articles passed relevance filter")
            
            # Step 2.5: Handle direct article requests from evaluator
            if evaluation.direct_article_requests:
                # Emit individual steps for each article being fetched
                for i, req in enumerate(evaluation.direct_article_requests):
                    art_num_display = req.get('article_number') or '?'
                    fetch_step = ReasoningStep(
                        step_name=f"Fetching Article {i+1}/{len(evaluation.direct_article_requests)}",
                        step_type=StepType.RETRIEVE,
                        input_summary=f"Điều {art_num_display} - {req.get('law_name', '')}",
                        output_summary=req.get('reason', 'Direct article request'),
                        full_output={
                            "article_number": req.get('article_number'),
                            "law_name": req.get('law_name'),
                            "reason": req.get('reason'),
                            "status": "fetching"
                        },
                        duration_ms=0
                    )
                    emit_step(fetch_step)
                
                direct_step, direct_articles = self._fetch_direct_articles(
                    evaluation.direct_article_requests, iteration
                )
                emit_step(direct_step)
                
                # Merge direct articles into accumulated context
                if direct_articles:
                    for article in direct_articles:
                        # Check if not already in accumulated
                        existing_ids = {a.id for a in accumulated.articles}
                        if article.id not in existing_ids:
                            accumulated.articles.append(article)
                    logger.info(f"✓ Added {len(direct_articles)} direct articles from evaluator suggestions")
            
            # Step 3: Decide
            if evaluation.is_sufficient:
                logger.info(f"✓ Context sufficient at iteration {iteration} (confidence={evaluation.confidence_score:.2f})")
                # Build detailed decision reasoning
                decision_reasoning = (
                    f"Evaluate step đánh giá confidence = {evaluation.confidence_score:.2f} >= threshold {self.confidence_threshold}. "
                    f"Context hiện tại có {len(accumulated.entities)} entities, {len(accumulated.articles)} articles đủ để trả lời câu hỏi. "
                    f"Quyết định: CHUYỂN SANG GENERATE RESPONSE."
                )
                
                # Emit decision step
                decision_step = ReasoningStep(
                    step_name=f"Decision (Iteration {iteration})",
                    step_type=StepType.DECIDE,
                    input_summary=f"Confidence: {evaluation.confidence_score:.2f}",
                    output_summary="Context sufficient - proceeding to response generation",
                    full_output={
                        "reason_for_step": f"Evaluate step trả về confidence={evaluation.confidence_score:.2f}, cần quyết định tiếp tục hay dừng.",
                        "decision": "sufficient",
                        "decision_reasoning": decision_reasoning,
                        "confidence": evaluation.confidence_score,
                        "confidence_threshold": self.confidence_threshold,
                        "total_entities": len(accumulated.entities),
                        "total_articles": len(accumulated.articles),
                        "total_relationships": len(accumulated.relationships),
                        "next_action": "generate_response",
                        "why_stop": f"confidence ({evaluation.confidence_score:.2f}) >= threshold ({self.confidence_threshold})"
                    },
                    duration_ms=0
                )
                emit_step(decision_step)
                break
            
            if iteration >= self.max_iterations:
                logger.warning(f"⚠ Max iterations reached, proceeding with available context")
                # Build detailed decision reasoning
                decision_reasoning = (
                    f"Đã chạy {iteration}/{self.max_iterations} iterations. "
                    f"Confidence hiện tại = {evaluation.confidence_score:.2f} (vẫn < threshold {self.confidence_threshold}), "
                    f"nhưng đã đạt max iterations. "
                    f"Quyết định: DÙNG CONTEXT HIỆN TẠI ({len(accumulated.entities)} entities, {len(accumulated.articles)} articles) để generate response."
                )
                
                # Emit decision step
                decision_step = ReasoningStep(
                    step_name=f"Decision (Max Iterations)",
                    step_type=StepType.DECIDE,
                    input_summary=f"Iterations: {iteration}/{self.max_iterations}",
                    output_summary="Max iterations reached - proceeding with available context",
                    full_output={
                        "reason_for_step": f"Evaluate step trả về confidence={evaluation.confidence_score:.2f}, cần quyết định tiếp tục hay dừng.",
                        "decision": "max_iterations",
                        "decision_reasoning": decision_reasoning,
                        "confidence": evaluation.confidence_score,
                        "confidence_threshold": self.confidence_threshold,
                        "total_entities": len(accumulated.entities),
                        "total_articles": len(accumulated.articles),
                        "total_relationships": len(accumulated.relationships),
                        "next_action": "generate_response",
                        "why_stop": f"iterations ({iteration}) >= max ({self.max_iterations})",
                        "iterations_used": iteration,
                        "max_iterations": self.max_iterations
                    },
                    duration_ms=0
                )
                emit_step(decision_step)
                break
            
            # Step 4: Refine keywords for next iteration using LLM
            start_refine = time.time()
            old_keywords = current_keywords.copy()
            current_keywords = self._refine_keywords_with_llm(
                question, current_keywords, evaluation.missing_info, evaluation.suggestions
            )
            refine_duration = int((time.time() - start_refine) * 1000)
            
            # Calculate what was added
            new_high = [k for k in current_keywords.get('high_level', []) if k not in old_keywords.get('high_level', [])]
            new_low = [k for k in current_keywords.get('low_level', []) if k not in old_keywords.get('low_level', [])]
            
            # Build reason for this step
            reason_for_step = (
                f"Evaluate step cho confidence = {evaluation.confidence_score:.2f} < threshold {self.confidence_threshold}. "
                f"Thông tin còn thiếu: {evaluation.missing_info[:2] if evaluation.missing_info else 'N/A'}. "
                f"Cần refine keywords để tìm thêm thông tin trong iteration tiếp theo."
            )
            
            refine_step = ReasoningStep(
                step_name=f"Keyword Refinement (Iteration {iteration})",
                step_type=StepType.REFINE,
                input_summary=f"Missing: {evaluation.missing_info[:2]}",
                output_summary=f"Added: {len(new_high)} high-level, {len(new_low)} low-level keywords",
                full_output={
                    "reason_for_step": reason_for_step,
                    "input_from_evaluate": {
                        "confidence_score": evaluation.confidence_score,
                        "missing_info": evaluation.missing_info,
                        "suggestions": evaluation.suggestions
                    },
                    "old_keywords": old_keywords,
                    "refined_keywords": current_keywords,
                    "added_high_level": new_high,
                    "added_low_level": new_low,
                    "next_action": f"Chạy Retrieve lại với keywords mới (iteration {iteration + 1})",
                    "refinement_logic": "LLM phân tích missing_info và suggestions để tạo keywords mới giúp tìm thông tin còn thiếu"
                },
                duration_ms=refine_duration
            )
            emit_step(refine_step)
        
        logger.info(f"✓ Reasoning loop complete: {len(accumulated.entities)} entities, {len(accumulated.articles)} articles"
                     f"{', web_context=' + str(len(accumulated.web_search_context)) + ' chars' if accumulated.web_search_context else ''}")
        return accumulated, steps
    
    def _execute_web_search(self, question: str, accumulated: AccumulatedContext) -> ReasoningStep:
        """
        Execute Tavily web search and merge results into accumulated context.
        Called once at iteration 1 when tavily_service is available.
        
        Args:
            question: Original user question
            accumulated: AccumulatedContext to populate with web results
            
        Returns:
            ReasoningStep for the web search
        """
        from urllib.parse import urlparse
        
        start_time = time.time()
        
        try:
            logger.info("🌐 Executing web search (Tavily) as context augmentation...")
            
            # Search
            search_response = self.tavily_service.search(query=question)
            
            # Select top results
            top_results = self.tavily_service.select_top_results(search_response, top_n=3)
            
            # Format for LLM context
            web_context = self.tavily_service.format_results_for_llm(top_results, max_content_length=3000)
            
            # Build WebCitation objects
            web_citations = []
            for i, r in enumerate(top_results, 1):
                try:
                    parsed = urlparse(r.url)
                    domain = parsed.netloc
                except Exception:
                    domain = r.url[:50]
                
                web_citations.append(WebCitation(
                    id=f"[W{i}]",
                    url=r.url,
                    title=r.title,
                    domain=domain,
                    snippet=r.content[:200] if r.content else "",
                    favicon=r.favicon,
                ))
            
            # Store in accumulated context
            accumulated.web_search_context = web_context
            accumulated.web_citations = web_citations
            accumulated.web_search_results_raw = [r.to_dict() for r in search_response.results]
            
            duration_ms = int((time.time() - start_time) * 1000)
            
            step = ReasoningStep(
                step_name="Web Search (Tavily)",
                step_type=StepType.WEB_SEARCH,
                input_summary=f"Query: {question[:80]}",
                output_summary=f"Tìm thấy {len(search_response.results)} kết quả, chọn {len(top_results)} nguồn tốt nhất",
                full_output={
                    "total_results": len(search_response.results),
                    "selected_count": len(top_results),
                    "response_time": search_response.response_time,
                    "credits_used": search_response.credits_used,
                    "selected_sources": [
                        {"title": r.title, "url": r.url, "score": r.score}
                        for r in top_results
                    ],
                },
                duration_ms=duration_ms,
            )
            
            logger.info(f"✅ Web search complete: {len(top_results)} sources selected in {duration_ms}ms")
            return step
            
        except Exception as e:
            duration_ms = int((time.time() - start_time) * 1000)
            logger.warning(f"⚠️ Web search failed (non-blocking): {e}")
            
            return ReasoningStep(
                step_name="Web Search (Tavily)",
                step_type=StepType.WEB_SEARCH,
                input_summary=f"Query: {question[:80]}",
                output_summary=f"Lỗi: {str(e)} — tiếp tục với graph context",
                full_output={"error": str(e)},
                duration_ms=duration_ms,
            )
    
    def _fetch_direct_articles(
        self,
        article_requests: List[Dict[str, str]],
        iteration: int
    ) -> tuple[ReasoningStep, List[RetrievedArticleWithContext]]:
        """
        Fetch specific articles directly by number and law name.
        
        Args:
            article_requests: List of {"article_number": "36", "law_name": "Bộ luật Lao động 2019", "reason": "..."}
            iteration: Current iteration
            
        Returns:
            Tuple of (ReasoningStep, List[RetrievedArticleWithContext])
        """
        start_time = time.time()
        fetched_articles = []
        fetch_details = []
        
        # P0 FIX: Validate and cap direct_article_requests to prevent LLM dumps
        HARD_CAP = 15
        if len(article_requests) > HARD_CAP:
            logger.warning(
                f"⚠️ LLM dump detected: {len(article_requests)} direct_article_requests "
                f"(hard cap={HARD_CAP}). This usually means LLM enumerated an entire law. "
                f"Truncating to {HARD_CAP} most relevant requests."
            )
            article_requests = article_requests[:HARD_CAP]
        
        # Dedup: track already-fetched (article_num, law_name) to avoid repeated searches
        if not hasattr(self, '_fetched_cache'):
            self._fetched_cache = set()
        
        for req in article_requests:
            article_num = req.get('article_number') or ''
            law_name = req.get('law_name', '')
            reason = req.get('reason', '')
            
            if not article_num and law_name:
                # LLM doesn't know specific article number but knows the law
                # Search for relevant articles from that law by keyword matching
                logger.info(f"  → article_number is empty for '{law_name}', searching by law name + question keywords")
                try:
                    found_articles = self.retriever.search_articles_by_law_name(
                        law_name=law_name,
                        question=self._current_question if hasattr(self, '_current_question') else '',
                        max_articles=5
                    )
                    for art_data in found_articles:
                        article = RetrievedArticleWithContext(
                            id=f"LAWSEARCH_{art_data['article_number']}_{law_name.replace(' ', '_')}",
                            article_number=f"Điều {art_data['article_number']}",
                            article_title=art_data.get('article_title', ''),
                            content=art_data['content'],
                            law_name=art_data.get('law_name', law_name),
                            chapter_number=art_data.get('chapter_number', ''),
                            related_entities=[],
                            relevance_score=art_data.get('score', 5),
                            issued_date=self.retriever._lookup_issued_date(art_data.get('law_name', law_name)) if hasattr(self.retriever, '_lookup_issued_date') else ''
                        )
                        existing_ids = {a.id for a in fetched_articles}
                        if article.id not in existing_ids:
                            fetched_articles.append(article)
                            fetch_details.append({
                                "article_number": f"Điều {art_data['article_number']}",
                                "law_name": art_data.get('law_name', law_name),
                                "article_title": art_data.get('article_title', ''),
                                "status": "found",
                                "reason": reason,
                                "method": "law_name_keyword_search"
                            })
                    if found_articles:
                        logger.info(f"    ✓ Found {len(found_articles)} articles from '{law_name}' by keyword search")
                    else:
                        fetch_details.append({
                            "article_number": "N/A",
                            "law_name": law_name,
                            "status": "not_found",
                            "reason": reason,
                            "method": "law_name_keyword_search"
                        })
                        logger.warning(f"    ✗ No relevant articles found from '{law_name}'")
                except Exception as e:
                    logger.error(f"    ✗ Error searching by law name '{law_name}': {e}")
                    fetch_details.append({
                        "article_number": "N/A",
                        "law_name": law_name,
                        "status": "error",
                        "error": str(e),
                        "method": "law_name_keyword_search"
                    })
                continue
            elif not article_num:
                continue
            
            # Skip if already fetched in a previous iteration
            dedup_key = (article_num.strip(), law_name.strip().lower())
            if dedup_key in self._fetched_cache:
                logger.info(f"  ⏭️ Skip (already fetched): Điều {article_num} from {law_name}")
                continue
            self._fetched_cache.add(dedup_key)
            
            logger.info(f"  → Fetching Điều {article_num} from {law_name}")
            
            try:
                # Use existing method to load article content
                article_content = self.retriever._load_article_content_from_json(
                    article_num=article_num,
                    law_name_hint=law_name,
                    article_title_hint=None
                )
                
                if article_content and article_content.get('content'):
                    article = RetrievedArticleWithContext(
                        id=f"DIRECT_{article_num}_{law_name.replace(' ', '_')}",
                        article_number=f"Điều {article_num}",
                        article_title=article_content.get('article_title', ''),
                        content=article_content['content'],
                        law_name=article_content.get('law_name', law_name),
                        chapter_number=article_content.get('chapter_number', ''),
                        related_entities=[],
                        relevance_score=10,  # High score for direct requests
                        issued_date=self.retriever._lookup_issued_date(article_content.get('law_name', law_name)) if hasattr(self.retriever, '_lookup_issued_date') else ''
                    )
                    fetched_articles.append(article)
                    fetch_details.append({
                        "article_number": f"Điều {article_num}",
                        "law_name": article_content.get('law_name', law_name),
                        "article_title": article_content.get('article_title', ''),
                        "status": "found",
                        "reason": reason
                    })
                    logger.info(f"    ✓ Found: {article_content.get('article_title', '')}")
                else:
                    fetch_details.append({
                        "article_number": f"Điều {article_num}",
                        "law_name": law_name,
                        "status": "not_found",
                        "reason": reason
                    })
                    logger.warning(f"    ✗ Not found: Điều {article_num} from {law_name}")
                    
            except Exception as e:
                logger.error(f"    ✗ Error fetching Điều {article_num}: {e}")
                fetch_details.append({
                    "article_number": f"Điều {article_num}",
                    "law_name": law_name,
                    "status": "error",
                    "error": str(e)
                })
        
        duration_ms = int((time.time() - start_time) * 1000)
        
        # Build reason for this step
        requested_articles = [f"Điều {req.get('article_number', '?')}" for req in article_requests]
        reason_for_step = (
            f"Evaluate step xác định cần tìm trực tiếp các điều luật cụ thể: {', '.join(requested_articles)}. "
            f"Thay vì search semantic, load trực tiếp từ JSON files với độ chính xác 100%."
        )
        
        # Build articles detail for trace
        articles_fetched_detail = []
        for art in fetched_articles:
            articles_fetched_detail.append({
                "article_number": art.article_number,
                "article_title": art.article_title,
                "law_name": art.law_name,
                "content_preview": art.content[:300] + "..." if len(art.content) > 300 else art.content,
                "full_content": art.content
            })
        
        step = ReasoningStep(
            step_name=f"Direct Article Fetch (Iteration {iteration})",
            step_type=StepType.RETRIEVE,
            input_summary=f"Requested: {len(article_requests)} articles",
            output_summary=f"Found: {len(fetched_articles)} articles",
            full_output={
                "reason_for_step": reason_for_step,
                "requests": article_requests,
                "results": fetch_details,
                "articles_fetched": articles_fetched_detail,
                "found_count": len(fetched_articles),
                "not_found_count": len([r for r in fetch_details if r.get('status') != 'found']),
                "fetch_method": "Direct JSON lookup by article number (không dùng LLM)",
                "why_direct_fetch": "Evaluate step gợi ý cần điều luật cụ thể - load trực tiếp chính xác hơn semantic search"
            },
            duration_ms=duration_ms
        )
        
        return step, fetched_articles
    
    def _retrieve(
        self,
        question: str,
        keywords: Dict[str, List[str]],
        strategy: str,
        iteration: int
    ) -> tuple[ReasoningStep, AccumulatedContext]:
        """
        Perform retrieval step with caching.
        
        Args:
            question: User question
            keywords: Current keywords
            strategy: Retrieval strategy
            iteration: Current iteration
            
        Returns:
            Tuple of (ReasoningStep, AccumulatedContext)
        """
        start_time = time.time()
        
        high_level = keywords.get('high_level', [])
        low_level = keywords.get('low_level', [])
        all_keywords = high_level + low_level
        
        # Create cache key from keywords + strategy
        cache_key = f"{strategy}:{','.join(sorted(all_keywords))}"
        
        # Check cache first
        if cache_key in self._retrieval_cache:
            cached_context = self._retrieval_cache[cache_key]
            logger.info(f"  ✓ Using cached results for keywords (skip LLM)")
            duration_ms = int((time.time() - start_time) * 1000)
            
            step = ReasoningStep(
                step_name=f"Context Retrieval (Iteration {iteration}) - CACHED",
                step_type=StepType.RETRIEVE,
                input_summary=f"Keywords: {all_keywords}, Strategy: {strategy}",
                output_summary=f"Cached: {len(cached_context.entities)} entities, {len(cached_context.articles)} articles",
                full_output={
                    "keywords": keywords,
                    "strategy": strategy,
                    "from_cache": True,
                    "entity_count": len(cached_context.entities),
                    "article_count": len(cached_context.articles)
                },
                duration_ms=duration_ms
            )
            return step, cached_context
        
        try:
            # Use existing context retriever
            logger.info(f"🎯 Reasoning loop using strategy: '{strategy}'")
            if strategy == "entity_focused":
                retrieved = self.retriever.retrieve_local(low_level or all_keywords)
            elif strategy == "relationship_focused":
                retrieved = self.retriever.retrieve_global(high_level or all_keywords)
            elif strategy == "article_direct":
                # article_direct: use hybrid with all_keywords to maximize law-name shortcut coverage
                logger.info("article_direct strategy: using retrieve_hybrid with all_keywords for law shortcut")
                retrieved = self.retriever.retrieve_hybrid(all_keywords, all_keywords)
            else:  # hybrid (default)
                retrieved = self.retriever.retrieve_hybrid(high_level, low_level)
            
            # Convert to AccumulatedContext with provenance
            context = self._convert_to_accumulated(retrieved)
            
            # Build entity-article mapping
            context.entity_article_map = self._build_entity_article_map(context)
            
            # Save to cache for future iterations
            self._retrieval_cache[cache_key] = context
            
            duration_ms = int((time.time() - start_time) * 1000)
            
            # Build detailed output with full article content for trace
            articles_detail = []
            for art in context.articles:
                articles_detail.append({
                    "article_number": art.article_number,
                    "article_title": art.article_title,
                    "law_name": art.law_name,
                    "full_content": art.content,  # Full content for verification
                    "content_length": len(art.content),
                    "relevance_score": art.relevance_score
                })
            
            entities_detail = []
            for ent in context.entities:
                entities_detail.append({
                    "name": ent.name,
                    "entity_type": ent.entity_type,
                    "source_ids": ent.source_ids[:3] if ent.source_ids else []
                })
            
            # Build relationships detail for trace (use field names matching frontend)
            relationships_detail = []
            for rel in context.relationships:
                relationships_detail.append({
                    "source": rel.get('source_entity', ''),
                    "target": rel.get('target_entity', ''),
                    "type": rel.get('relation_type', ''),
                    "description": rel.get('description', '')[:200] if rel.get('description') else '',
                    "source_ids": rel.get('source_ids', [])
                })
            
            # Build entity-article mapping detail for trace (use field names matching frontend)
            entity_article_mapping_detail = []
            for entity_name, mapping in context.entity_article_map.items():
                entity_article_mapping_detail.append({
                    "entity": entity_name,
                    "entity_type": mapping.entity_type,
                    "articles": [
                        f"{a['article_number']} ({a['law_name']})"
                        for a in mapping.articles
                    ]
                })
            
            # Build reason for this step
            reason_for_step = f"Dựa vào keywords từ bước Planning: [{', '.join(all_keywords[:5])}...], thực hiện tìm kiếm entities và điều luật liên quan trong Neo4j Knowledge Graph."
            if iteration > 1:
                reason_for_step = f"Iteration {iteration}: Sử dụng keywords đã refined từ bước trước để tìm thêm thông tin còn thiếu."
            
            step = ReasoningStep(
                step_name=f"Context Retrieval (Iteration {iteration})",
                step_type=StepType.RETRIEVE,
                input_summary=f"Keywords: {all_keywords}, Strategy: {strategy}",
                output_summary=f"Found: {len(context.entities)} entities, {len(context.relationships)} relationships, {len(context.articles)} articles",
                full_output={
                    "reason_for_step": reason_for_step,
                    "keywords": keywords,
                    "strategy": strategy,
                    "entity_count": len(context.entities),
                    "article_count": len(context.articles),
                    "relationship_count": len(context.relationships),
                    "articles_retrieved": articles_detail,  # Full article details
                    "entities_retrieved": entities_detail,  # Entity details
                    "relationships_retrieved": relationships_detail,  # Relationship details
                    "entity_article_mapping": entity_article_mapping_detail,  # Entity → Article mapping
                    "retrieval_flow": {
                        "entities_found": len(context.entities),
                        "relationships_found": len(context.relationships),
                        "articles_found": len(context.articles),
                        "steps": [
                            "Pre-filter entities bằng keyword matching",
                            "LLM chọn entities liên quan nhất",
                            "Query Neo4j lấy relationships", 
                            "Extract source_ids tìm điều luật",
                            "Load full content điều luật"
                        ]
                    }
                },
                duration_ms=duration_ms
            )
            
            return step, context
            
        except Exception as e:
            logger.error(f"Retrieval failed: {e}")
            step = ReasoningStep(
                step_name=f"Context Retrieval (Iteration {iteration}) - Failed",
                step_type=StepType.RETRIEVE,
                input_summary=f"Keywords: {all_keywords}",
                output_summary=f"Error: {str(e)[:50]}",
                full_output={"error": str(e)},
                duration_ms=int((time.time() - start_time) * 1000)
            )
            return step, AccumulatedContext()
    
    def _convert_to_accumulated(self, retrieved) -> AccumulatedContext:
        """Convert RetrievedContext to AccumulatedContext with provenance"""
        context = AccumulatedContext()
        
        # Convert entities
        for entity in retrieved.entities:
            context.entities.append(RetrievedEntityWithProvenance(
                id=entity.id,
                name=entity.name,
                entity_type=entity.entity_type,
                description=entity.description,
                source_ids=entity.source_ids,
                source_articles=[],  # Will be populated in mapping step
                similarity=entity.similarity
            ))
        
        # Convert articles
        for article in retrieved.articles:
            context.articles.append(RetrievedArticleWithContext(
                id=article.id,
                article_number=article.article_number,
                article_title=article.article_title,
                content=article.content,
                law_name=article.law_name,
                chapter_number=article.chapter_number,
                related_entities=[],  # Will be populated in mapping step
                relevance_score=article.relevance_score,
                issued_date=getattr(article, 'issued_date', ''),
                is_amendment=getattr(article, 'is_amendment', False)
            ))
        
        # Convert relationships
        for rel in retrieved.relationships:
            context.relationships.append({
                "source_entity": rel.source_entity,
                "target_entity": rel.target_entity,
                "relation_type": rel.relation_type,
                "description": rel.description,
                "source_ids": rel.source_ids
            })
        
        return context
    
    def _build_entity_article_map(
        self,
        context: AccumulatedContext
    ) -> Dict[str, EntityArticleMapping]:
        """Build mapping from entities to their source articles"""
        entity_article_map = {}
        
        # Create article lookup by number
        article_lookup = {}
        for article in context.articles:
            article_lookup[article.article_number] = article
        
        for entity in context.entities:
            articles = []
            related_article_numbers = []
            
            # Parse source_ids to find articles
            for source_id in entity.source_ids:
                # Extract article number from source_id
                import re
                match = re.match(r'(Điều \d+)', source_id)
                if match:
                    article_num = match.group(1)
                    related_article_numbers.append(article_num)
                    
                    if article_num in article_lookup:
                        article = article_lookup[article_num]
                        articles.append({
                            "article_id": article.id,
                            "article_number": article.article_number,
                            "law_name": article.law_name,
                            "relevance_score": 1.0
                        })
                        
                        # Add entity to article's related_entities
                        if entity.name not in article.related_entities:
                            article.related_entities.append(entity.name)
            
            # Update entity's source_articles
            entity.source_articles = articles
            
            # Create mapping
            entity_article_map[entity.name] = EntityArticleMapping(
                entity_name=entity.name,
                entity_type=entity.entity_type,
                articles=articles
            )
        
        return entity_article_map
    
    def _refine_keywords_with_llm(
        self,
        question: str,
        current_keywords: Dict[str, List[str]],
        missing_info: List[str],
        suggestions: List[str]
    ) -> Dict[str, List[str]]:
        """
        Refine keywords using LLM for better quality.
        
        Args:
            question: Original question
            current_keywords: Current keyword sets
            missing_info: What's missing
            suggestions: Suggestions from evaluator
            
        Returns:
            Refined keywords
        """
        try:
            # Build prompt
            prompt = KEYWORD_REFINEMENT_PROMPT.format(
                question=question,
                current_high_level=", ".join(current_keywords.get('high_level', [])),
                current_low_level=", ".join(current_keywords.get('low_level', [])),
                missing_info="\n".join(f"- {info}" for info in missing_info) if missing_info else "(Không có)",
                suggestions="\n".join(f"- {s}" for s in suggestions) if suggestions else "(Không có)"
            )
            
            # Call LLM via provider
            if self.use_new_api and self.client:
                response = self.client.models.generate_content(
                    model=self.model_name,
                    contents=prompt,
                    config=genai_types.GenerateContentConfig(
                        temperature=self.temperature,
                        max_output_tokens=2048,
                    )
                )
                response_text = response.text.strip()
            else:
                response_text = self.provider.generate(
                    prompt=prompt,
                    temperature=self.temperature,
                    max_tokens=2048,
                )
            
            # Parse response
            result = self._parse_json_response(response_text)
            
            # Merge with existing keywords
            new_high_level = list(set(
                current_keywords.get('high_level', []) + 
                result.get('additional_high_level', [])
            ))
            new_low_level = list(set(
                current_keywords.get('low_level', []) + 
                result.get('additional_low_level', [])
            ))
            
            logger.info(f"✓ LLM refined keywords: +{len(result.get('additional_high_level', []))} high, +{len(result.get('additional_low_level', []))} low")
            
            return {
                "high_level": new_high_level[:10],  # Max 10
                "low_level": new_low_level[:15]     # Max 15
            }
            
        except Exception as e:
            logger.error(f"LLM keyword refinement FAILED (no fallback in dev mode): {e}", exc_info=True)
            raise RuntimeError(f"LLM keyword refinement failed: {e}") from e
    
    def _refine_keywords_fallback(
        self,
        current_keywords: Dict[str, List[str]],
        missing_info: List[str],
        suggestions: List[str]
    ) -> Dict[str, List[str]]:
        """
        Fallback keyword refinement (simple extraction).
        """
        additional_keywords = []
        
        for info in missing_info + suggestions:
            words = info.replace(',', ' ').replace('.', ' ').split()
            keywords = [w for w in words if len(w) > 2 and w.lower() not in [
                'cần', 'thêm', 'tìm', 'về', 'cho', 'các', 'những'
            ]]
            additional_keywords.extend(keywords[:3])
        
        new_low_level = list(set(
            current_keywords.get('low_level', []) + additional_keywords
        ))[:15]
        
        return {
            "high_level": current_keywords.get('high_level', []),
            "low_level": new_low_level
        }
    
    def _parse_json_response(self, response_text: str) -> dict:
        """Parse JSON from LLM response"""
        text = response_text
        
        # Remove markdown code blocks
        if "```json" in text:
            text = text.split("```json")[1].split("```")[0]
        elif "```" in text:
            text = text.split("```")[1].split("```")[0]
        
        text = text.strip()
        
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            # Try to find JSON object
            json_match = re.search(r'\{[\s\S]*\}', text)
            if json_match:
                try:
                    return json.loads(json_match.group())
                except json.JSONDecodeError:
                    pass
            
            return {"additional_high_level": [], "additional_low_level": []}

