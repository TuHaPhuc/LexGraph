"""
Agentic Query System
====================
Package exports for the agentic query pipeline.
"""

from .data_types import (
    # Enums
    QueryIntent,
    QueryComplexity,
    RetrievalStrategy,
    StepType,
    NonLegalCategory,
    
    # Planning
    QueryPlan,
    
    # Context & Retrieval
    RetrievedEntityWithProvenance,
    RetrievedArticleWithContext,
    EntityArticleMapping,
    AccumulatedContext,
    
    # Evaluation
    ContextEvaluation,
    
    # Citation
    Citation,
    DraftResponse,
    
    # Reflection
    ReflectionIssue,
    VerificationResult,
    
    # Trace
    ReasoningStep,
    
    # Final Result
    AgenticQueryResult,
)

from .prompts import (
    QUERY_ANALYSIS_PROMPT,
    CONTEXT_EVALUATION_PROMPT,
    CITATION_RESPONSE_PROMPT,
    SELF_REFLECTION_PROMPT,
    ENTITY_SELECTION_PROMPT,
    KEYWORD_REFINEMENT_PROMPT,
    format_entities_for_prompt,
    format_articles_for_prompt,
    format_relationships_for_prompt,
    format_citations_for_prompt,
)

from .planner import QueryPlanner
from .context_evaluator import ContextEvaluator
from .citation_generator import CitationResponseGenerator
from .self_reflector import SelfReflector
from .reasoning_loop import ReasoningLoop
from .engine import AgenticQueryEngine

__all__ = [
    # Enums
    'QueryIntent',
    'QueryComplexity',
    'RetrievalStrategy',
    'StepType',
    'NonLegalCategory',
    
    # Planning
    'QueryPlan',
    
    # Context & Retrieval
    'RetrievedEntityWithProvenance',
    'RetrievedArticleWithContext',
    'EntityArticleMapping',
    'AccumulatedContext',
    
    # Evaluation
    'ContextEvaluation',
    
    # Citation
    'Citation',
    'DraftResponse',
    
    # Reflection
    'ReflectionIssue',
    'VerificationResult',
    
    # Trace
    'ReasoningStep',
    
    # Final Result
    'AgenticQueryResult',
    
    # Components
    'QueryPlanner',
    'ContextEvaluator',
    'CitationResponseGenerator',
    'SelfReflector',
    'ReasoningLoop',
    'AgenticQueryEngine',
    
    # Prompts
    'QUERY_ANALYSIS_PROMPT',
    'CONTEXT_EVALUATION_PROMPT',
    'CITATION_RESPONSE_PROMPT',
    'SELF_REFLECTION_PROMPT',
    'ENTITY_SELECTION_PROMPT',
    'KEYWORD_REFINEMENT_PROMPT',
    'format_entities_for_prompt',
    'format_articles_for_prompt',
    'format_relationships_for_prompt',
    'format_citations_for_prompt',
]
