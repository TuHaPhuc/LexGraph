"""
Agentic Query System - Data Types
=================================
All dataclasses for the agentic query pipeline.
"""

from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional
from datetime import datetime
from enum import Enum


class QueryIntent(str, Enum):
    """Intent của câu hỏi"""
    FACTUAL = "factual"           # Hỏi về sự kiện, con số cụ thể
    PROCEDURAL = "procedural"     # Hỏi về quy trình, thủ tục
    COMPARATIVE = "comparative"   # So sánh giữa các đối tượng
    MULTI_PART = "multi_part"     # Câu hỏi nhiều phần
    DEFINITIONAL = "definitional" # Hỏi định nghĩa
    CONDITIONAL = "conditional"   # Hỏi điều kiện (nếu...thì)


class QueryComplexity(str, Enum):
    """Độ phức tạp của câu hỏi"""
    SIMPLE = "simple"       # 1 entity, 1 điều luật
    MODERATE = "moderate"   # 2-3 entities, 2-3 điều luật
    COMPLEX = "complex"     # Nhiều entities, cần reasoning


class RetrievalStrategy(str, Enum):
    """Chiến lược retrieval"""
    ENTITY_FOCUSED = "entity_focused"           # Tập trung vào entities
    RELATIONSHIP_FOCUSED = "relationship_focused"  # Tập trung vào relationships
    HYBRID = "hybrid"                           # Kết hợp cả hai
    ARTICLE_DIRECT = "article_direct"           # Tìm trực tiếp điều luật


class StepType(str, Enum):
    """Loại bước trong reasoning"""
    PLANNING = "planning"
    RETRIEVE = "retrieve"
    EVALUATE = "evaluate"
    GENERATE = "generate"
    REFLECT = "reflect"
    REFINE = "refine"
    DECIDE = "decide"  # Decision step in reasoning loop
    ROUTE = "route"  # Route to non-legal handler
    WEB_SEARCH = "web_search"  # Web search via Tavily
    WEB_EXTRACT = "web_extract"  # Extracting/selecting top web results


class NonLegalCategory(str, Enum):
    """Phân loại câu hỏi không liên quan pháp luật"""
    GREETING = "greeting"              # Chào hỏi: "Hello", "Xin chào"
    GENERAL_KNOWLEDGE = "general_knowledge"  # Kiến thức chung: "Thủ đô Việt Nam là gì?"
    MATH = "math"                      # Toán học: "1+1=?", "Tính..."
    CHITCHAT = "chitchat"              # Tán gẫu, trò chuyện thông thường
    PERSONAL = "personal"              # Câu hỏi cá nhân: "Bạn là ai?"
    CODING = "coding"                  # Lập trình, code
    OTHER = "other"                    # Khác


# ==================== Query Planning ====================

@dataclass
class QueryPlan:
    """Kết quả phân tích và planning cho query"""
    original_query: str
    intent: QueryIntent
    complexity: QueryComplexity
    sub_questions: List[str] = field(default_factory=list)
    retrieval_strategy: RetrievalStrategy = RetrievalStrategy.HYBRID
    initial_keywords: Dict[str, List[str]] = field(default_factory=lambda: {
        "high_level": [],
        "low_level": []
    })
    reasoning: str = ""
    # New fields for routing non-legal questions
    is_legal_question: bool = True  # True = pháp luật, False = không liên quan
    non_legal_category: Optional[str] = None  # greeting, general_knowledge, math, chitchat, etc.
    non_legal_response: Optional[str] = None  # Direct response for non-legal questions (1 LLM call)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "original_query": self.original_query,
            "intent": self.intent.value,
            "complexity": self.complexity.value,
            "sub_questions": self.sub_questions,
            "retrieval_strategy": self.retrieval_strategy.value,
            "initial_keywords": self.initial_keywords,
            "reasoning": self.reasoning,
            "is_legal_question": self.is_legal_question,
            "non_legal_category": self.non_legal_category,
            "non_legal_response": self.non_legal_response
        }


# ==================== Context & Retrieval ====================

@dataclass
class RetrievedEntityWithProvenance:
    """Entity với provenance tracking đến điều luật"""
    id: str
    name: str
    entity_type: str
    description: str = ""
    source_ids: List[str] = field(default_factory=list)
    source_articles: List[Dict[str, Any]] = field(default_factory=list)  # [{article_number, law_name, relevance}]
    similarity: float = 0.0
    
    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "entity_type": self.entity_type,
            "description": self.description,
            "source_ids": self.source_ids,
            "source_articles": self.source_articles,
            "similarity": self.similarity
        }


@dataclass
class RetrievedArticleWithContext:
    """Article với context về entities liên quan"""
    id: str
    article_number: str
    article_title: str
    content: str
    law_name: str
    chapter_number: str = ""
    chapter_name: str = ""
    related_entities: List[str] = field(default_factory=list)  # Entities được extract từ điều này
    relevance_score: float = 0.0
    relevance_reason: str = ""  # Tại sao điều này relevant
    issued_date: str = ""  # Ngày ban hành văn bản (YYYY-MM-DD)
    is_amendment: bool = False  # True if this article is from an amendment law
    
    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "article_number": self.article_number,
            "article_title": self.article_title,
            "content": self.content,
            "law_name": self.law_name,
            "chapter_number": self.chapter_number,
            "chapter_name": self.chapter_name,
            "related_entities": self.related_entities,
            "relevance_score": self.relevance_score,
            "relevance_reason": self.relevance_reason,
            "issued_date": self.issued_date,
            "is_amendment": self.is_amendment
        }


@dataclass
class EntityArticleMapping:
    """Mapping từ entity đến điều luật nguồn"""
    entity_name: str
    entity_type: str
    articles: List[Dict[str, Any]] = field(default_factory=list)
    # Each article: {article_id, article_number, law_name, relevance_score}
    
    def to_dict(self) -> dict:
        return {
            "entity_name": self.entity_name,
            "entity_type": self.entity_type,
            "articles": self.articles
        }


@dataclass
class AccumulatedContext:
    """Context tích lũy qua các iteration của reasoning loop"""
    entities: List[RetrievedEntityWithProvenance] = field(default_factory=list)
    relationships: List[Dict[str, Any]] = field(default_factory=list)
    articles: List[RetrievedArticleWithContext] = field(default_factory=list)
    entity_article_map: Dict[str, EntityArticleMapping] = field(default_factory=dict)
    iteration_history: List[Dict[str, Any]] = field(default_factory=list)
    # Web search context (populated when web search is enabled)
    web_search_context: str = ""  # Formatted text for LLM prompt
    web_citations: List['WebCitation'] = field(default_factory=list)  # Citation metadata for frontend
    web_search_results_raw: List[Dict[str, Any]] = field(default_factory=list)  # Raw Tavily results for storage
    
    def is_empty(self) -> bool:
        return not self.entities and not self.relationships and not self.articles
    
    def merge(self, other: 'AccumulatedContext') -> None:
        """Merge context từ iteration khác (deduplicate)"""
        # Merge entities
        existing_entity_ids = {e.id for e in self.entities}
        for entity in other.entities:
            if entity.id not in existing_entity_ids:
                self.entities.append(entity)
                existing_entity_ids.add(entity.id)
        
        # Merge relationships
        existing_rels = {
            f"{r['source_entity']}-{r['relation_type']}-{r['target_entity']}"
            for r in self.relationships
        }
        for rel in other.relationships:
            rel_key = f"{rel['source_entity']}-{rel['relation_type']}-{rel['target_entity']}"
            if rel_key not in existing_rels:
                self.relationships.append(rel)
                existing_rels.add(rel_key)
        
        # Merge articles
        existing_article_ids = {a.id for a in self.articles}
        for article in other.articles:
            if article.id not in existing_article_ids:
                self.articles.append(article)
                existing_article_ids.add(article.id)
        
        # Merge entity_article_map
        for entity_name, mapping in other.entity_article_map.items():
            if entity_name not in self.entity_article_map:
                self.entity_article_map[entity_name] = mapping
    
    def to_dict(self) -> dict:
        return {
            "entities": [e.to_dict() for e in self.entities],
            "relationships": self.relationships,
            "articles": [a.to_dict() for a in self.articles],
            "entity_article_map": {
                k: v.to_dict() for k, v in self.entity_article_map.items()
            },
            "iteration_history": self.iteration_history,
            "web_search_context": self.web_search_context,
            "web_citations": [c.to_dict() for c in self.web_citations],
        }


# ==================== Evaluation ====================

@dataclass
class ContextEvaluation:
    """Kết quả đánh giá context"""
    confidence_score: float  # 0.0 - 1.0
    is_sufficient: bool
    missing_info: List[str] = field(default_factory=list)
    suggestions: List[str] = field(default_factory=list)  # Gợi ý để retrieve thêm
    direct_article_requests: List[Dict[str, str]] = field(default_factory=list)  # Điều luật cần tìm trực tiếp
    evaluation_reasoning: str = ""
    
    # Per-article relevance scores from LLM
    # Each item: {"index": 1, "relevance": 0.9, "is_relevant": true, "reason": "..."}
    article_relevance_scores: List[Dict] = field(default_factory=list)
    
    # Breakdown scores
    entity_coverage: float = 0.0
    article_coverage: float = 0.0
    relationship_coverage: float = 0.0
    
    def to_dict(self) -> dict:
        return {
            "confidence_score": self.confidence_score,
            "is_sufficient": self.is_sufficient,
            "missing_info": self.missing_info,
            "suggestions": self.suggestions,
            "direct_article_requests": self.direct_article_requests,
            "evaluation_reasoning": self.evaluation_reasoning,
            "article_relevance_scores": self.article_relevance_scores,
            "entity_coverage": self.entity_coverage,
            "article_coverage": self.article_coverage,
            "relationship_coverage": self.relationship_coverage
        }


# ==================== Citation ====================

@dataclass
class Citation:
    """Một citation trong response"""
    id: str  # "[1]", "[2]", ...
    article_number: str  # "Điều 35"
    article_title: str
    law_name: str
    content_snippet: str  # Đoạn trích dẫn liên quan (max 200 chars)
    full_article_id: str  # ID để tra cứu full content
    full_content: str = ""  # Nội dung đầy đủ của điều luật
    
    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "article_number": self.article_number,
            "article_title": self.article_title,
            "law_name": self.law_name,
            "content_snippet": self.content_snippet,
            "full_article_id": self.full_article_id,
            "full_content": self.full_content
        }
    
    def format_reference(self) -> str:
        """Format citation cho reference list"""
        return f"{self.id} {self.article_number}. {self.article_title} - {self.law_name}"


@dataclass
class DraftResponse:
    """Draft response với citations"""
    answer_text: str  # Câu trả lời với inline [1], [2]...
    citations: List[Citation] = field(default_factory=list)
    thinking: str = ""  # Quá trình suy luận của LLM
    web_citations: List['WebCitation'] = field(default_factory=list)  # Web citations [W1], [W2]...
    
    def to_dict(self) -> dict:
        return {
            "answer_text": self.answer_text,
            "citations": [c.to_dict() for c in self.citations],
            "thinking": self.thinking,
            "web_citations": [c.to_dict() for c in self.web_citations],
        }
    
    def format_full_answer(self) -> str:
        """Format câu trả lời đầy đủ với reference list"""
        if not self.citations:
            return self.answer_text
        
        references = "\n\n---\n**Tài liệu tham khảo:**\n"
        for citation in self.citations:
            references += f"\n{citation.format_reference()}"
        
        return self.answer_text + references


# ==================== Self-Reflection ====================

@dataclass
class ReflectionIssue:
    """Một vấn đề phát hiện trong reflection"""
    issue_type: str  # "unsupported_claim", "incorrect_citation", "contradiction", "incomplete"
    description: str
    severity: str  # "minor", "major", "critical"
    suggestion: str
    
    def to_dict(self) -> dict:
        return {
            "issue_type": self.issue_type,
            "description": self.description,
            "severity": self.severity,
            "suggestion": self.suggestion
        }


@dataclass
class VerificationResult:
    """Kết quả verification từ self-reflection"""
    passed: bool
    issues: List[ReflectionIssue] = field(default_factory=list)
    refined_answer: Optional[str] = None
    reflection_reasoning: str = ""
    needs_more_context: bool = False
    additional_queries: List[str] = field(default_factory=list)  # Nếu cần query thêm
    
    def to_dict(self) -> dict:
        return {
            "passed": self.passed,
            "issues": [i.to_dict() for i in self.issues],
            "refined_answer": self.refined_answer,
            "reflection_reasoning": self.reflection_reasoning,
            "needs_more_context": self.needs_more_context,
            "additional_queries": self.additional_queries
        }


# ==================== Reasoning Trace ====================

@dataclass
class ReasoningStep:
    """Một bước trong reasoning trace"""
    step_name: str
    step_type: StepType
    input_summary: str
    output_summary: str
    full_output: Dict[str, Any] = field(default_factory=dict)
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    duration_ms: int = 0
    
    def to_dict(self) -> dict:
        return {
            "step_name": self.step_name,
            "step_type": self.step_type.value,
            "input_summary": self.input_summary,
            "output_summary": self.output_summary,
            "full_output": self.full_output,
            "timestamp": self.timestamp,
            "duration_ms": self.duration_ms
        }


# ==================== Final Result ====================

@dataclass
class AgenticQueryResult:
    """Kết quả cuối cùng của agentic query"""
    query: str
    answer: str
    citations: List[Citation] = field(default_factory=list)
    confidence: float = 0.0
    reasoning_trace: List[ReasoningStep] = field(default_factory=list)
    iterations_used: int = 0
    trace_file: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)
    thinking: str = ""  # Quá trình suy luận của LLM
    web_citations: List['WebCitation'] = field(default_factory=list)  # Web citations from Tavily
    web_search_results_raw: List[Dict[str, Any]] = field(default_factory=list)  # Raw Tavily results for DB storage
    
    def to_dict(self) -> dict:
        return {
            "query": self.query,
            "answer": self.answer,
            "citations": [c.to_dict() for c in self.citations],
            "confidence": self.confidence,
            "reasoning_trace": [s.to_dict() for s in self.reasoning_trace],
            "iterations_used": self.iterations_used,
            "trace_file": self.trace_file,
            "metadata": self.metadata,
            "thinking": self.thinking,
            "web_citations": [c.to_dict() for c in self.web_citations],
        }
    
    def format_answer_with_citations(self) -> str:
        """Format câu trả lời đầy đủ"""
        if not self.citations:
            return self.answer
        
        result = self.answer
        result += "\n\n---\n**📚 Tài liệu tham khảo:**\n"
        for citation in self.citations:
            result += f"\n{citation.format_reference()}"
        
        return result
    
    def get_trace_summary(self) -> str:
        """Tóm tắt reasoning trace"""
        summary = "**🔍 Quá trình reasoning:**\n"
        for i, step in enumerate(self.reasoning_trace, 1):
            summary += f"\n{i}. **{step.step_name}** ({step.duration_ms}ms)"
            summary += f"\n   └─ {step.output_summary}"
        return summary


# ==================== Web Search Types ====================

@dataclass
class WebCitation:
    """Một citation từ kết quả web search"""
    id: str  # "[1]", "[2]", ...
    url: str
    title: str
    domain: str
    snippet: str  # Đoạn trích dẫn ngắn
    favicon: str = ""
    
    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "url": self.url,
            "title": self.title,
            "domain": self.domain,
            "snippet": self.snippet,
            "favicon": self.favicon,
            "source_type": "web",
        }
    
    def format_reference(self) -> str:
        """Format citation cho reference list"""
        return f"{self.id} {self.title} ({self.domain})"


@dataclass
class WebSearchResult:
    """Kết quả cuối cùng của web search query"""
    query: str
    answer: str
    citations: List[WebCitation] = field(default_factory=list)
    reasoning_trace: List[ReasoningStep] = field(default_factory=list)
    thinking: str = ""
    search_results_raw: List[Dict[str, Any]] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> dict:
        return {
            "query": self.query,
            "answer": self.answer,
            "citations": [c.to_dict() for c in self.citations],
            "reasoning_trace": [s.to_dict() for s in self.reasoning_trace],
            "thinking": self.thinking,
            "search_results_raw": self.search_results_raw,
            "metadata": self.metadata,
        }
