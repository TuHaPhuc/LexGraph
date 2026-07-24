"""
Agentic Query Engine
====================
Main orchestrator for the agentic query pipeline.
"""

import os
import json
import logging
import time
from pathlib import Path
from datetime import datetime
from typing import Optional, Dict, Any

import yaml
from dotenv import load_dotenv

from .data_types import (
    AgenticQueryResult,
    QueryPlan,
    AccumulatedContext,
    Citation,
    ReasoningStep,
    StepType,
)
from .planner import QueryPlanner
from .context_evaluator import ContextEvaluator
from .citation_generator import CitationResponseGenerator
from .self_reflector import SelfReflector
from .reasoning_loop import ReasoningLoop
from .llm_provider import LLMProvider, GeminiProvider, OllamaProvider, create_provider

# Import existing components
import sys
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from storage.neo4j_storage import Neo4jStorage, Neo4jConfig
from query.context_retriever import ContextRetriever

# PDF prefetch for faster citation viewing
try:
    from app.pdf_prefetch_service import get_prefetch_service
    PDF_PREFETCH_AVAILABLE = True
except ImportError:
    PDF_PREFETCH_AVAILABLE = False
    get_prefetch_service = None

load_dotenv()
logger = logging.getLogger(__name__)


class AgenticQueryEngine:
    """
    Main orchestrator for the agentic query pipeline.
    
    Flow:
    1. Query Analysis & Planning (QueryPlanner)
    2. Reasoning Loop (ReasoningLoop)
       - Retrieve context
       - Evaluate sufficiency
       - Refine if needed
    3. Response Generation with Citations (CitationResponseGenerator)
    4. Self-Reflection & Verification (SelfReflector)
    5. Return final result with trace
    """
    
    def __init__(
        self,
        # LLM settings - support mixed models
        model_name: str = "gemini-3-pro-preview",  # Default/fallback model
        planner_model: Optional[str] = None,  # Model for QueryPlanner
        evaluator_model: Optional[str] = None,  # Model for ContextEvaluator
        generator_model: Optional[str] = None,  # Model for CitationResponseGenerator
        reflector_model: Optional[str] = None,  # Model for SelfReflector
        entity_selector_model: Optional[str] = None,  # Model for entity selection
        api_key: Optional[str] = None,
        
        # Provider configs (override model_name when set)
        # Each is a dict: {"provider": "gemini"|"ollama", "model": "..."}
        planner_provider_config: Optional[Dict] = None,
        evaluator_provider_config: Optional[Dict] = None,
        generator_provider_config: Optional[Dict] = None,
        reflector_provider_config: Optional[Dict] = None,
        entity_selector_provider_config: Optional[Dict] = None,
        
        # Neo4j settings
        neo4j_uri: Optional[str] = None,
        neo4j_user: Optional[str] = None,
        neo4j_password: Optional[str] = None,
        neo4j_workspace: str = "legal_vn",
        
        # Agentic settings
        max_iterations: int = 2,
        confidence_threshold: float = 0.7,
        skip_self_reflection: bool = False,
        
        # Streaming/Thinking settings
        enable_streaming: bool = True,
        show_thinking: bool = True,
        thinking_level: str = "high",
        
        # Retrieval settings
        top_k: int = 10,
        top_k_articles: int = 10,
        
        # Trace settings
        save_trace: bool = True,
        trace_dir: str = "outputs/traces",
        
        # Web search augmentation
        tavily_service = None,  # Optional TavilySearchService for web search
    ):
        """
        Initialize AgenticQueryEngine with flexible LLM provider support.
        
        Supports both Gemini API and Ollama local models via provider configs.
        If provider_config is given for a step, it overrides the model_name for that step.
        """
        # Use mixed models or fallback to default
        self.model_name = model_name
        self.planner_model = planner_model or model_name
        self.evaluator_model = evaluator_model or model_name
        self.generator_model = generator_model or model_name
        self.reflector_model = reflector_model or model_name
        self.entity_selector_model = entity_selector_model or "gemini-2.5-flash-lite"
        
        self.api_key = api_key or os.getenv("GEMINI_API_KEY")
        self.max_iterations = max_iterations
        self.confidence_threshold = confidence_threshold
        self.skip_self_reflection = skip_self_reflection
        self.enable_streaming = enable_streaming
        self.show_thinking = show_thinking
        self.thinking_level = thinking_level
        self.save_trace = save_trace
        self.trace_dir = trace_dir
        
        # Create LLM providers for each step
        self._planner_provider = create_provider(
            planner_provider_config or {"provider": "gemini", "model": self.planner_model},
            api_key=self.api_key
        )
        self._evaluator_provider = create_provider(
            evaluator_provider_config or {"provider": "gemini", "model": self.evaluator_model},
            api_key=self.api_key
        )
        self._generator_provider = create_provider(
            generator_provider_config or {"provider": "gemini", "model": self.generator_model},
            api_key=self.api_key
        )
        self._reflector_provider = create_provider(
            reflector_provider_config or {"provider": "gemini", "model": self.reflector_model},
            api_key=self.api_key
        )
        self._entity_selector_provider = create_provider(
            entity_selector_provider_config or {"provider": "gemini", "model": self.entity_selector_model},
            api_key=self.api_key
        )
        
        # Initialize Neo4j
        neo4j_config = Neo4jConfig(
            uri=neo4j_uri or os.getenv("NEO4J_URI", ""),
            user=neo4j_user or os.getenv("NEO4J_USER", "neo4j"),
            password=neo4j_password or os.getenv("NEO4J_PASSWORD", ""),
            workspace=neo4j_workspace
        )
        self.neo4j = Neo4jStorage(neo4j_config)
        
        # Initialize Context Retriever with provider
        self.context_retriever = ContextRetriever(
            neo4j_storage=self.neo4j,
            top_k=top_k,
            top_k_articles=top_k_articles,
            entity_selector_model=self.entity_selector_model,
            entity_selector_provider=self._entity_selector_provider,
        )
        
        # Initialize Agentic Components with providers
        self.planner = QueryPlanner(
            model_name=self.planner_model,
            temperature=0.3,
            api_key=self.api_key,
            provider=self._planner_provider,
        )
        
        self.evaluator = ContextEvaluator(
            model_name=self.evaluator_model,
            temperature=0.1,
            confidence_threshold=confidence_threshold,
            api_key=self.api_key,
            provider=self._evaluator_provider,
        )
        
        self.generator = CitationResponseGenerator(
            model_name=self.generator_model,
            temperature=0.3,
            api_key=self.api_key,
            thinking_level=self.thinking_level,
            enable_streaming=self.enable_streaming,
            show_thinking=self.show_thinking,
            use_simple_prompt=False,
            provider=self._generator_provider,
        )
        
        self.reflector = SelfReflector(
            model_name=self.reflector_model,
            temperature=0.2,
            api_key=self.api_key,
            provider=self._reflector_provider,
        )
        
        self.reasoning_loop = ReasoningLoop(
            context_retriever=self.context_retriever,
            evaluator=self.evaluator,
            model_name=self.evaluator_model,
            max_iterations=max_iterations,
            confidence_threshold=confidence_threshold,
            api_key=self.api_key,
            provider=self._evaluator_provider,
            tavily_service=tavily_service,
        )
        
        # Ensure trace directory exists
        if save_trace:
            Path(trace_dir).mkdir(parents=True, exist_ok=True)
        
        logger.info(f"AgenticQueryEngine initialized with providers:")
        logger.info(f"  - Planner: {self._planner_provider.provider_name}/{self._planner_provider.model_name}")
        logger.info(f"  - Evaluator: {self._evaluator_provider.provider_name}/{self._evaluator_provider.model_name}")
        logger.info(f"  - Generator: {self._generator_provider.provider_name}/{self._generator_provider.model_name} (streaming={enable_streaming}, thinking={thinking_level})")
        logger.info(f"  - Reflector: {self._reflector_provider.provider_name}/{self._reflector_provider.model_name}")
        logger.info(f"  - Entity Selector: {self._entity_selector_provider.provider_name}/{self._entity_selector_provider.model_name}")
    
    @classmethod
    def from_config(
        cls, 
        config_path: str = "config/settings.yaml",
        model_overrides: Optional[Dict[str, Dict]] = None,
        show_thinking_override: Optional[bool] = None,
        tavily_service = None
    ) -> 'AgenticQueryEngine':
        """
        Create engine from config file, with optional admin overrides.
        
        Args:
            config_path: Path to settings.yaml
            model_overrides: Dict mapping step names to provider configs,
                e.g. {"planner": {"provider": "ollama", "model": "qwen3:8b"}}
            show_thinking_override: Override show_thinking from admin settings
            
        Returns:
            Configured AgenticQueryEngine
        """
        with open(config_path, 'r', encoding='utf-8') as f:
            config = yaml.safe_load(f)
        
        # Expand env vars
        def expand_env(obj):
            if isinstance(obj, str) and obj.startswith("${") and obj.endswith("}"):
                var_name = obj[2:-1]
                return os.getenv(var_name, "")
            elif isinstance(obj, dict):
                return {k: expand_env(v) for k, v in obj.items()}
            elif isinstance(obj, list):
                return [expand_env(item) for item in obj]
            return obj
        
        config = expand_env(config)
        
        # Get agentic config
        agentic_config = config.get('agentic', {})
        models_config = agentic_config.get('models', {})
        thinking_config = agentic_config.get('thinking', {})
        streaming_config = agentic_config.get('streaming', {})
        
        # Default model (fallback)
        default_model = models_config.get('generator', agentic_config.get('model', 'gemini-3-pro-preview'))
        
        # Build provider configs from admin overrides
        overrides = model_overrides or {}
        provider_configs = {}
        for step_name in ['planner', 'evaluator', 'generator', 'reflector', 'entity_selector']:
            if step_name in overrides and overrides[step_name]:
                provider_configs[f'{step_name}_provider_config'] = overrides[step_name]
        
        # Override show_thinking if admin set it
        show_thinking = thinking_config.get('show_thinking', True)
        if show_thinking_override is not None:
            show_thinking = show_thinking_override
        
        return cls(
            model_name=default_model,
            planner_model=models_config.get('planner'),
            evaluator_model=models_config.get('evaluator'),
            generator_model=models_config.get('generator'),
            reflector_model=models_config.get('reflector'),
            entity_selector_model=models_config.get('entity_selector', 'gemini-2.5-flash'),
            api_key=config.get('gemini', {}).get('api_key'),
            neo4j_uri=config.get('neo4j', {}).get('uri'),
            neo4j_user=config.get('neo4j', {}).get('user'),
            neo4j_password=config.get('neo4j', {}).get('password'),
            neo4j_workspace=config.get('neo4j', {}).get('workspace', 'legal_vn'),
            max_iterations=agentic_config.get('max_iterations', 2),
            confidence_threshold=agentic_config.get('confidence_threshold', 0.7),
            enable_streaming=streaming_config.get('enabled', True),
            show_thinking=show_thinking,
            thinking_level=thinking_config.get('level', 'high'),
            top_k=config.get('retrieval', {}).get('top_k', 10),
            top_k_articles=config.get('retrieval', {}).get('top_k_articles', 5),
            save_trace=agentic_config.get('trace', {}).get('save_to_file', True),
            trace_dir=agentic_config.get('trace', {}).get('output_dir', 'outputs/traces'),
            skip_self_reflection=agentic_config.get('skip_self_reflection', False),
            tavily_service=tavily_service,
            **provider_configs
        )
    
    def query(
        self,
        question: str,
        return_trace: bool = True,
        save_trace: Optional[bool] = None,
        law_name: Optional[str] = None,
        on_thinking: Optional[callable] = None,  # Callback for thinking tokens
        on_text: Optional[callable] = None,  # Callback for response text
        force_strategy: Optional[str] = None  # Override retrieval strategy
    ) -> AgenticQueryResult:
        """
        Execute agentic query pipeline.
        
        Args:
            question: User's legal question
            return_trace: Include full reasoning trace in result
            save_trace: Override save_trace setting
            law_name: Optional law name filter (e.g., "Bộ luật Lao động 2019")
            on_thinking: Callback for streaming thinking tokens
            on_text: Callback for streaming response text
            force_strategy: Override retrieval strategy (entity_focused|hybrid|relationship_focused)
            
        Returns:
            AgenticQueryResult with answer, citations, and trace
        """
        start_time = time.time()
        all_steps = []
        
        # Set law_name filter on context retriever if provided
        if law_name:
            self.context_retriever.law_name_filter = law_name
            logger.info(f"Law filter: {law_name}")
        else:
            self.context_retriever.law_name_filter = None
        
        logger.info(f"=== Starting Agentic Query ===")
        logger.info(f"Question: {question}")
        
        try:
            # Step 1: Query Analysis & Planning
            logger.info("Step 1: Query Analysis & Planning")
            plan, plan_step = self.planner.plan(question)
            all_steps.append(plan_step)
            
            # ============ ROUTING: Check if non-legal question ============
            if not plan.is_legal_question:
                logger.info(f"🔀 Non-legal question detected: category={plan.non_legal_category}")
                logger.info(f"   Using direct response from planner (1 LLM call)")
                
                # Get response from plan (already generated by planner)
                answer = plan.non_legal_response or "Xin lỗi, tôi không thể xử lý câu hỏi này."
                
                # Stream response if callback provided
                if on_text and answer:
                    on_text(answer)
                
                total_time_ms = int((time.time() - start_time) * 1000)
                
                # Build result directly without additional LLM call
                result = AgenticQueryResult(
                    query=question,
                    answer=answer,
                    citations=[],  # No citations for non-legal questions
                    confidence=1.0,
                    reasoning_trace=all_steps,
                    iterations_used=0,
                    thinking="",
                    metadata={
                        "model": self.planner_model,
                        "is_legal_question": False,
                        "non_legal_category": plan.non_legal_category,
                        "processing_time_ms": total_time_ms,
                        "total_time": total_time_ms / 1000,
                        "routed": True,
                        "timestamp": datetime.now().isoformat()
                    }
                )
                
                # Save trace if enabled
                should_save = save_trace if save_trace is not None else self.save_trace
                if should_save:
                    trace_path = self._save_trace(result)
                    result.trace_file = trace_path
                
                logger.info(f"=== Non-Legal Query Complete ({total_time_ms}ms) ===")
                return result
            # ============ END ROUTING ============
            
            # Override strategy if specified
            if force_strategy:
                from .data_types import RetrievalStrategy
                strategy_map = {
                    'entity_focused': RetrievalStrategy.ENTITY_FOCUSED,
                    'local': RetrievalStrategy.ENTITY_FOCUSED,
                    'relationship_focused': RetrievalStrategy.RELATIONSHIP_FOCUSED,
                    'global': RetrievalStrategy.RELATIONSHIP_FOCUSED,
                    'hybrid': RetrievalStrategy.HYBRID,
                    'article_direct': RetrievalStrategy.ARTICLE_DIRECT
                }
                if force_strategy.lower() in strategy_map:
                    plan.retrieval_strategy = strategy_map[force_strategy.lower()]
                    logger.info(f"Strategy override: {force_strategy} -> {plan.retrieval_strategy.value}")
            
            # Step 2: Reasoning Loop
            logger.info("Step 2: Reasoning Loop")
            context, loop_steps = self.reasoning_loop.run(question, plan)
            all_steps.extend(loop_steps)
            
            # Trigger background PDF prefetch for faster citation viewing
            self._trigger_pdf_prefetch(context)
            
            # Step 3: Response Generation with Citations
            logger.info("Step 3: Response Generation")
            if on_thinking or on_text:
                # Use streaming generation with callbacks
                draft, gen_step = self.generator.generate_stream(
                    question, context,
                    on_thinking=on_thinking,
                    on_text=on_text
                )
            else:
                # Standard generation
                draft, gen_step = self.generator.generate(question, context)
            all_steps.append(gen_step)
            
            # Step 4: Self-Reflection & Verification (optional)
            verification = None
            if not self.skip_self_reflection:
                logger.info("Step 4: Self-Reflection")
                verification, reflect_step = self.reflector.reflect(question, draft, context)
                all_steps.append(reflect_step)
            else:
                logger.info("Step 4: Self-Reflection SKIPPED (skip_self_reflection=True)")
            
            # Determine final answer
            if verification and verification.refined_answer:
                final_answer = verification.refined_answer
            else:
                final_answer = draft.answer_text
            
            # Calculate confidence
            last_eval = None
            for step in reversed(all_steps):
                if step.step_type == StepType.EVALUATE:
                    last_eval = step.full_output
                    break
            
            confidence = last_eval.get('confidence_score', 0.7) if last_eval else 0.7
            if verification and not verification.passed:
                confidence *= 0.8  # Reduce if reflection failed
            
            # Build result
            total_time_ms = int((time.time() - start_time) * 1000)
            total_time_sec = total_time_ms / 1000
            iterations_used = len([s for s in all_steps if s.step_type == StepType.RETRIEVE and "Direct" not in s.step_name])
            
            result = AgenticQueryResult(
                query=question,
                answer=final_answer,
                citations=draft.citations,
                confidence=confidence,
                reasoning_trace=all_steps if return_trace else [],
                iterations_used=iterations_used,
                thinking=draft.thinking,
                web_citations=draft.web_citations or context.web_citations,
                web_search_results_raw=context.web_search_results_raw,
                metadata={
                    "model": self.model_name,
                    "max_iterations": self.max_iterations,
                    "confidence_threshold": self.confidence_threshold,
                    "iterations_used": iterations_used,
                    "total_entities": len(context.entities),
                    "total_articles": len(context.articles),
                    "total_relationships": len(context.relationships),
                    "processing_time_ms": total_time_ms,
                    "total_time": total_time_sec,  # seconds
                    "verification_passed": verification.passed if verification else True,  # Default to True if skipped
                    "has_web_search": bool(context.web_citations),
                    "timestamp": datetime.now().isoformat()
                }
            )
            
            # Save trace if enabled
            should_save = save_trace if save_trace is not None else self.save_trace
            if should_save:
                trace_path = self._save_trace(result)
                result.trace_file = trace_path
            
            logger.info(f"=== Query Complete ({total_time_ms}ms) ===")
            logger.info(f"Confidence: {confidence:.2f}, Citations: {len(draft.citations)}")
            
            return result
            
        except Exception as e:
            logger.error(f"Query failed: {e}")
            import traceback
            traceback.print_exc()
            
            # Return error result
            return AgenticQueryResult(
                query=question,
                answer=f"Xin lỗi, đã xảy ra lỗi khi xử lý câu hỏi: {str(e)}",
                citations=[],
                confidence=0.0,
                reasoning_trace=all_steps,
                metadata={
                    "error": str(e),
                    "timestamp": datetime.now().isoformat()
                }
            )
    
    def query_with_callback(
        self,
        question: str,
        on_step: Optional[callable] = None,
        on_thinking: Optional[callable] = None,  # Callback for streaming thinking tokens
        on_text: Optional[callable] = None,  # Callback for streaming response text
        on_pdf_prefetch: Optional[callable] = None,  # Callback for PDF prefetch status
        retrieval_strategy: str = "hybrid",
        conversation_history: Optional[list] = None,
        return_trace: bool = True,
        save_trace: Optional[bool] = None,
        law_name: Optional[str] = None
    ) -> AgenticQueryResult:
        """
        Execute agentic query pipeline with real-time step callbacks.
        
        Args:
            question: User's legal question
            on_step: Callback function(step_dict) called after each step
            on_thinking: Callback function(thinking_text) for streaming thinking tokens
            on_text: Callback function(text_chunk) for streaming response text
            on_pdf_prefetch: Callback function(status_dict) for PDF prefetch status updates
            retrieval_strategy: Retrieval strategy (hybrid, semantic, keyword)
            conversation_history: List of previous messages for context
            return_trace: Include full reasoning trace in result
            save_trace: Override save_trace setting
            law_name: Optional law name filter
            
        Returns:
            AgenticQueryResult with answer, citations, and trace
        """
        start_time = time.time()
        all_steps = []
        
        # Set law_name filter on context retriever if provided
        if law_name:
            self.context_retriever.law_name_filter = law_name
            logger.info(f"Law filter: {law_name}")
        else:
            self.context_retriever.law_name_filter = None
        
        # Set retrieval strategy
        if hasattr(self.context_retriever, 'retrieval_strategy'):
            self.context_retriever.retrieval_strategy = retrieval_strategy
        
        # Build history context if provided
        history_context = ""
        if conversation_history:
            history_context = self._build_history_context(conversation_history)
            if history_context:
                logger.info(f"Using conversation history with {len(conversation_history)} messages")
        
        # Enrich question with history context if available
        enriched_question = question
        if history_context:
            enriched_question = self._enrich_question_with_history(question, history_context)
            logger.info(f"Enriched question: {enriched_question}")
        
        logger.info(f"=== Starting Agentic Query ===")
        logger.info(f"Question: {enriched_question}")
        
        def emit_step(step):
            """Helper to emit step via callback"""
            all_steps.append(step)
            if on_step:
                try:
                    on_step(step.to_dict())
                except Exception as e:
                    logger.warning(f"Step callback error: {e}")
        
        try:
            # Step 1: Query Analysis & Planning
            logger.info("Step 1: Query Analysis & Planning")
            plan, plan_step = self.planner.plan(enriched_question)
            emit_step(plan_step)
            
            # ============ ROUTING: Check if non-legal question ============
            if not plan.is_legal_question:
                logger.info(f"🔀 Non-legal question detected: category={plan.non_legal_category}")
                logger.info(f"   Using direct response from planner (1 LLM call)")
                
                # Get response from plan (already generated by planner)
                answer = plan.non_legal_response or "Xin lỗi, tôi không thể xử lý câu hỏi này."
                
                # Stream response if callback provided
                if on_text and answer:
                    on_text(answer)
                
                total_time_ms = int((time.time() - start_time) * 1000)
                
                # Build result directly without additional LLM call
                result = AgenticQueryResult(
                    query=question,
                    answer=answer,
                    citations=[],  # No citations for non-legal questions
                    confidence=1.0,
                    reasoning_trace=all_steps,
                    iterations_used=0,
                    thinking="",
                    metadata={
                        "model": self.planner_model,
                        "is_legal_question": False,
                        "non_legal_category": plan.non_legal_category,
                        "processing_time_ms": total_time_ms,
                        "total_time": total_time_ms / 1000,
                        "routed": True,
                        "enriched_question": enriched_question if enriched_question != question else None,
                        "timestamp": datetime.now().isoformat()
                    }
                )
                
                # Save trace if enabled
                should_save = save_trace if save_trace is not None else self.save_trace
                if should_save:
                    trace_path = self._save_trace(result)
                    result.trace_file = trace_path
                
                logger.info(f"=== Non-Legal Query Complete ({total_time_ms}ms) ===")
                return result
            # ============ END ROUTING ============
            
            # Override strategy if specified (map frontend values to RetrievalStrategy)
            logger.info(f"🎯 Engine received strategy: '{retrieval_strategy}'")
            if retrieval_strategy:
                from .data_types import RetrievalStrategy
                strategy_map = {
                    'entity_focused': RetrievalStrategy.ENTITY_FOCUSED,
                    'local': RetrievalStrategy.ENTITY_FOCUSED,
                    'relationship_focused': RetrievalStrategy.RELATIONSHIP_FOCUSED,
                    'global': RetrievalStrategy.RELATIONSHIP_FOCUSED,
                    'hybrid': RetrievalStrategy.HYBRID,
                    'article_direct': RetrievalStrategy.ARTICLE_DIRECT
                }
                if retrieval_strategy.lower() in strategy_map:
                    plan.retrieval_strategy = strategy_map[retrieval_strategy.lower()]
                    logger.info(f"🎯 Strategy override: {retrieval_strategy} -> {plan.retrieval_strategy.value}")
            
            # Step 2: Reasoning Loop (with callbacks for real-time updates)
            logger.info("Step 2: Reasoning Loop")
            context, loop_steps = self.reasoning_loop.run(
                enriched_question, 
                plan,
                on_step=on_step  # Pass callback for real-time step updates
            )
            # Note: loop_steps already emitted via callback, but we still add to all_steps for trace
            for step in loop_steps:
                if step not in all_steps:
                    all_steps.append(step)
            
            # Trigger background PDF prefetch for faster citation viewing (ALL articles)
            self._trigger_pdf_prefetch(context, max_articles=None, on_status=on_pdf_prefetch)
            
            # Step 3: Response Generation with Citations
            logger.info("Step 3: Response Generation")
            
            # Use streaming generation if callbacks provided for realtime thinking display
            if on_thinking or on_text:
                draft, gen_step = self.generator.generate_stream(
                    enriched_question, context,
                    on_thinking=on_thinking,
                    on_text=on_text
                )
            else:
                draft, gen_step = self.generator.generate(enriched_question, context)
            emit_step(gen_step)
            
            # Step 4: Self-Reflection & Verification (optional)
            verification = None
            if not self.skip_self_reflection:
                logger.info("Step 4: Self-Reflection")
                verification, reflect_step = self.reflector.reflect(enriched_question, draft, context)
                emit_step(reflect_step)
            else:
                logger.info("Step 4: Self-Reflection SKIPPED (skip_self_reflection=True)")
            
            # Determine final answer
            if verification and verification.refined_answer:
                final_answer = verification.refined_answer
            else:
                final_answer = draft.answer_text
            
            # Calculate confidence
            last_eval = None
            for step in reversed(all_steps):
                if step.step_type == StepType.EVALUATE:
                    last_eval = step.full_output
                    break
            
            confidence = last_eval.get('confidence_score', 0.7) if last_eval else 0.7
            if verification and not verification.passed:
                confidence *= 0.8
            
            # Build result
            total_time_ms = int((time.time() - start_time) * 1000)
            total_time_sec = total_time_ms / 1000
            iterations_used = len([s for s in all_steps if s.step_type == StepType.RETRIEVE and "Direct" not in s.step_name])
            
            result = AgenticQueryResult(
                query=question,
                answer=final_answer,
                citations=draft.citations,
                confidence=confidence,
                reasoning_trace=all_steps if return_trace else [],
                iterations_used=iterations_used,
                thinking=draft.thinking,
                web_citations=draft.web_citations or context.web_citations,
                web_search_results_raw=context.web_search_results_raw,
                metadata={
                    "model": self.model_name,
                    "max_iterations": self.max_iterations,
                    "confidence_threshold": self.confidence_threshold,
                    "iterations_used": iterations_used,
                    "total_entities": len(context.entities),
                    "total_articles": len(context.articles),
                    "total_relationships": len(context.relationships),
                    "processing_time_ms": total_time_ms,
                    "total_time": total_time_sec,
                    "verification_passed": verification.passed if verification else True,  # Default to True if skipped
                    "has_web_search": bool(context.web_citations),
                    "timestamp": datetime.now().isoformat(),
                    "enriched_question": enriched_question if enriched_question != question else None
                }
            )
            
            # Save trace if enabled
            should_save = save_trace if save_trace is not None else self.save_trace
            if should_save:
                trace_path = self._save_trace(result)
                result.trace_file = trace_path
            
            logger.info(f"=== Query Complete ({total_time_ms}ms) ===")
            logger.info(f"Confidence: {confidence:.2f}, Citations: {len(draft.citations)}")
            
            return result
            
        except Exception as e:
            logger.error(f"Query failed: {e}")
            import traceback
            traceback.print_exc()
            
            return AgenticQueryResult(
                query=question,
                answer=f"Xin lỗi, đã xảy ra lỗi khi xử lý câu hỏi: {str(e)}",
                citations=[],
                confidence=0.0,
                reasoning_trace=all_steps,
                metadata={
                    "error": str(e),
                    "timestamp": datetime.now().isoformat()
                }
            )
    
    def _trigger_pdf_prefetch(self, context: AccumulatedContext, max_articles: Optional[int] = None, on_status: Optional[callable] = None):
        """
        Trigger background PDF prefetch for articles in context.
        This runs in background threads and doesn't block the response.
        
        Args:
            context: Accumulated context with articles
            max_articles: Maximum number of articles to prefetch (None = all)
            on_status: Optional callback for prefetch status updates
        """
        if not PDF_PREFETCH_AVAILABLE:
            return
        
        try:
            # Prepare article list for prefetch (all articles if max_articles is None)
            articles_to_process = context.articles if max_articles is None else context.articles[:max_articles]
            
            articles_to_prefetch = []
            for article in articles_to_process:
                articles_to_prefetch.append({
                    'article_number': article.article_number,
                    'law_name': article.law_name
                })
            
            if articles_to_prefetch:
                prefetch_service = get_prefetch_service()
                prefetch_service.prefetch_articles(
                    articles_to_prefetch, 
                    max_articles=len(articles_to_prefetch) if max_articles is None else max_articles,
                    on_status=on_status
                )
                logger.info(f"📄 Triggered PDF prefetch for {len(articles_to_prefetch)} articles")
        except Exception as e:
            # Don't let prefetch errors affect the main flow
            logger.warning(f"PDF prefetch trigger failed (non-blocking): {e}")
    
    def _build_history_context(self, history: list) -> str:
        """Build context string from conversation history"""
        if not history:
            return ""
        
        context_parts = []
        for msg in history[-6:]:  # Last 6 messages max
            role = msg.get('role', 'user')
            content = msg.get('content', '')
            if content:
                prefix = "Người dùng" if role == 'user' else "Trợ lý"
                context_parts.append(f"{prefix}: {content[:500]}")
        
        return "\n".join(context_parts)
    
    def _enrich_question_with_history(self, question: str, history_context: str) -> str:
        """Use LLM to enrich follow-up question with context from history"""
        try:
            import google.generativeai as genai
            genai.configure(api_key=self.api_key)
            
            model = genai.GenerativeModel(self.model_name)
            
            prompt = f"""Dựa vào lịch sử hội thoại dưới đây, hãy viết lại câu hỏi hiện tại thành một câu hỏi đầy đủ, độc lập, không cần ngữ cảnh.

Lịch sử hội thoại:
{history_context}

Câu hỏi hiện tại: {question}

Yêu cầu:
- Nếu câu hỏi hiện tại đề cập đến "nó", "điều đó", "vấn đề này", v.v., hãy thay thế bằng nội dung cụ thể từ lịch sử
- Nếu câu hỏi đã đầy đủ, giữ nguyên
- Chỉ trả về câu hỏi đã viết lại, không giải thích

Câu hỏi đầy đủ:"""
            
            response = model.generate_content(prompt)
            enriched = response.text.strip()
            
            # Validate the enriched question
            if enriched and len(enriched) > 5 and len(enriched) < len(question) * 5:
                return enriched
            return question
            
        except Exception as e:
            logger.warning(f"Failed to enrich question: {e}")
            return question
    
    def _save_trace(self, result: AgenticQueryResult) -> str:
        """Save reasoning trace to file"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"trace_{timestamp}.json"
        filepath = Path(self.trace_dir) / filename
        
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(result.to_dict(), f, ensure_ascii=False, indent=2)
        
        logger.info(f"Trace saved to: {filepath}")
        return str(filepath)
    
    def close(self):
        """Close connections"""
        if self.neo4j:
            self.neo4j.close()
        logger.info("AgenticQueryEngine closed")
    
    def __enter__(self):
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
