# Agentic Query System Design Document

## Version: 1.0.0
## Date: February 8, 2026
## Author: AI Assistant

---

## 1. Tổng Quan

### 1.1 Mục Tiêu
Xây dựng hệ thống query thông minh theo mô hình **Agentic AI** với các đặc điểm:
- **Reasoning Loop**: Lặp đi lặp lại để đảm bảo đủ context
- **Self-Reflection**: Tự đánh giá và cải thiện câu trả lời
- **Citation**: Trích dẫn điều luật cho mỗi claim
- **Trace Logging**: Lưu toàn bộ quá trình reasoning

### 1.2 So Sánh với Hệ Thống Cũ

| Aspect | Hệ thống cũ | Agentic mới |
|--------|-------------|-------------|
| Flow | Single-shot (1 lần retrieve) | Multi-step với reasoning loop |
| Evaluation | Không có | LLM đánh giá context đủ chưa |
| Self-check | Không có | Self-reflection trước khi trả lời |
| Citation | Không rõ ràng | Inline citation + reference list |
| Trace | Chỉ log kết quả | Lưu toàn bộ reasoning process |

---

## 2. Kiến Trúc Hệ Thống

### 2.1 Flow Diagram

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                              USER QUESTION                                  │
└───────────────────────────────┬─────────────────────────────────────────────┘
                                │
                                ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│  STEP 1: QUERY ANALYSIS & PLANNING                                         │
│  ─────────────────────────────────────────────────────────────────────────  │
│  Component: QueryPlanner                                                    │
│                                                                             │
│  Input: User question                                                       │
│  Process:                                                                   │
│    1. Phân tích intent (factual/procedural/comparative/multi-part)         │
│    2. Phân tích độ phức tạp (simple/moderate/complex)                      │
│    3. Decompose thành sub-questions nếu cần                                │
│    4. Xác định retrieval strategy (entities/relationships/both)            │
│                                                                             │
│  Output: QueryPlan {                                                        │
│    intent, complexity, sub_questions[], retrieval_strategy,                │
│    initial_keywords {high_level[], low_level[]}                            │
│  }                                                                          │
└───────────────────────────────┬─────────────────────────────────────────────┘
                                │
                                ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│  STEP 2: REASONING LOOP (max_iterations = 3)                               │
│  ─────────────────────────────────────────────────────────────────────────  │
│  Component: ReasoningLoop                                                   │
│                                                                             │
│  ┌────────────────────────────────────────────────────────────────────┐    │
│  │  ITERATION i:                                                       │    │
│  │                                                                     │    │
│  │  2a. RETRIEVE (ContextRetriever)                                    │    │
│  │      - Neo4j: entities, relationships via EXTRACTED_FROM            │    │
│  │      - Get articles with source_ids mapping                         │    │
│  │      - Track provenance: entity → article                           │    │
│  │                                                                     │    │
│  │  2b. EVALUATE (ContextEvaluator)                                    │    │
│  │      - Có đủ entities liên quan?                                    │    │
│  │      - Có đủ điều luật để trả lời?                                  │    │
│  │      - Missing info là gì?                                          │    │
│  │      - Output: confidence_score (0-1), missing_info[]               │    │
│  │                                                                     │    │
│  │  2c. DECIDE                                                         │    │
│  │      - confidence >= 0.8 → PROCEED to Step 3                        │    │
│  │      - confidence < 0.8 AND iterations < max → CONTINUE LOOP        │    │
│  │      - iterations >= max → PROCEED with warning                     │    │
│  │                                                                     │    │
│  │  2d. REFINE (if continuing)                                         │    │
│  │      - Thêm keywords dựa trên missing_info                          │    │
│  │      - Expand entity search                                         │    │
│  └────────────────────────────────────────────────────────────────────┘    │
│                                                                             │
│  Output: AccumulatedContext {                                               │
│    entities[], relationships[], articles[],                                │
│    entity_article_mapping: {entity_name → [article_ids]}                   │
│  }                                                                          │
└───────────────────────────────┬─────────────────────────────────────────────┘
                                │
                                ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│  STEP 3: RESPONSE GENERATION WITH CITATION                                 │
│  ─────────────────────────────────────────────────────────────────────────  │
│  Component: CitationResponseGenerator                                       │
│                                                                             │
│  Input: question, accumulated_context                                       │
│  Process:                                                                   │
│    1. Format context với provenance info                                   │
│    2. Generate draft answer với inline citations [1], [2]...               │
│    3. Extract và validate citations                                        │
│                                                                             │
│  Output: DraftResponse {                                                    │
│    answer_text (với [1], [2]...),                                          │
│    citations: [{id, article, law_name, content_snippet}]                   │
│  }                                                                          │
└───────────────────────────────┬─────────────────────────────────────────────┘
                                │
                                ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│  STEP 4: SELF-REFLECTION & VERIFICATION                                    │
│  ─────────────────────────────────────────────────────────────────────────  │
│  Component: SelfReflector                                                   │
│                                                                             │
│  Input: question, draft_response, accumulated_context                       │
│  Process:                                                                   │
│    1. Kiểm tra: Câu trả lời có dựa trên evidence?                          │
│    2. Kiểm tra: Citations có chính xác?                                    │
│    3. Kiểm tra: Có contradictions không?                                   │
│    4. Kiểm tra: Có thiếu thông tin quan trọng?                             │
│                                                                             │
│  Decision:                                                                  │
│    - Pass → Finalize answer                                                │
│    - Fail (minor) → Refine answer                                          │
│    - Fail (major) → Loop back to Step 2                                    │
│                                                                             │
│  Output: VerificationResult {                                               │
│    passed: bool, issues: [], refined_answer: str | null                    │
│  }                                                                          │
└───────────────────────────────┬─────────────────────────────────────────────┘
                                │
                                ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│  FINAL OUTPUT: AgenticQueryResult                                          │
│  ─────────────────────────────────────────────────────────────────────────  │
│  {                                                                          │
│    "query": "original question",                                           │
│    "answer": "Final answer with inline [1] citations",                     │
│    "citations": [                                                          │
│      {"id": "[1]", "article": "Điều 35", "law": "BLLĐ 2019", ...}         │
│    ],                                                                       │
│    "confidence": 0.85,                                                      │
│    "reasoning_trace": [                                                     │
│      {"step": "planning", "output": {...}, "timestamp": "..."},            │
│      {"step": "retrieve_1", "output": {...}, "timestamp": "..."},          │
│      {"step": "evaluate_1", "output": {...}, "timestamp": "..."},          │
│      ...                                                                    │
│    ],                                                                       │
│    "metadata": {                                                            │
│      "iterations": 2,                                                       │
│      "total_entities": 15,                                                  │
│      "total_articles": 5,                                                   │
│      "processing_time_ms": 3500                                            │
│    }                                                                        │
│  }                                                                          │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 3. Data Structures

### 3.1 Core Data Classes

```python
@dataclass
class QueryPlan:
    """Kết quả phân tích và planning cho query"""
    original_query: str
    intent: str  # factual | procedural | comparative | multi_part
    complexity: str  # simple | moderate | complex
    sub_questions: List[str]
    retrieval_strategy: str  # entity_focused | relationship_focused | hybrid
    initial_keywords: Dict[str, List[str]]  # {high_level: [], low_level: []}
    reasoning: str  # Giải thích tại sao chọn strategy này

@dataclass
class EntityArticleMapping:
    """Mapping từ entity đến điều luật nguồn"""
    entity_name: str
    entity_type: str
    articles: List[Dict]  # [{article_id, article_number, law_name, relevance}]

@dataclass
class AccumulatedContext:
    """Context tích lũy qua các iteration"""
    entities: List[RetrievedEntity]
    relationships: List[RetrievedRelationship]
    articles: List[RetrievedArticle]
    entity_article_map: Dict[str, EntityArticleMapping]
    iteration_history: List[Dict]  # Lịch sử mỗi iteration

@dataclass
class Citation:
    """Một citation trong response"""
    id: str  # "[1]", "[2]", ...
    article_number: str  # "Điều 35"
    article_title: str
    law_name: str
    content_snippet: str  # Đoạn trích dẫn liên quan
    full_article_id: str  # ID để tra cứu

@dataclass
class ReasoningStep:
    """Một bước trong reasoning trace"""
    step_name: str
    step_type: str  # planning | retrieve | evaluate | generate | reflect
    input_summary: str
    output_summary: str
    full_output: Dict[str, Any]
    timestamp: str
    duration_ms: int

@dataclass
class AgenticQueryResult:
    """Kết quả cuối cùng của agentic query"""
    query: str
    answer: str
    citations: List[Citation]
    confidence: float
    reasoning_trace: List[ReasoningStep]
    metadata: Dict[str, Any]
```

---

## 4. Component Details

### 4.1 QueryPlanner

**File**: `query/planner.py`

**Responsibilities**:
- Phân tích intent của câu hỏi
- Đánh giá độ phức tạp
- Decompose complex questions
- Chọn retrieval strategy

**Prompt Template**:
```
Bạn là Query Analyzer cho hệ thống pháp luật Việt Nam.

Phân tích câu hỏi sau và trả về JSON:
{question}

Trả về:
{
  "intent": "factual|procedural|comparative|multi_part",
  "complexity": "simple|moderate|complex",
  "sub_questions": ["..."],  // Nếu complex
  "retrieval_strategy": "entity_focused|relationship_focused|hybrid",
  "keywords": {
    "high_level": ["khái niệm trừu tượng"],
    "low_level": ["thực thể cụ thể"]
  },
  "reasoning": "Giải thích ngắn gọn"
}
```

### 4.2 ContextEvaluator

**File**: `query/context_evaluator.py`

**Responsibilities**:
- Đánh giá context đã đủ để trả lời chưa
- Xác định missing information
- Tính confidence score

**Evaluation Criteria**:
1. **Entity Coverage**: Có đủ entities liên quan đến câu hỏi?
2. **Article Coverage**: Có điều luật nào trực tiếp trả lời câu hỏi?
3. **Relationship Coverage**: Có mối quan hệ nào giải thích được logic?
4. **Completeness**: Có thiếu thông tin quan trọng nào không?

### 4.3 CitationResponseGenerator

**File**: `query/citation_generator.py`

**Responsibilities**:
- Generate response với inline citations
- Format citations theo chuẩn pháp lý
- Validate citations against context

**Citation Format**:
```
Theo quy định tại Điều 35 Bộ luật Lao động 2019 [1], người lao động 
có quyền đơn phương chấm dứt hợp đồng lao động khi...

---
**Tài liệu tham khảo:**
[1] Điều 35. Quyền đơn phương chấm dứt hợp đồng lao động của người 
    lao động - Bộ luật Lao động 2019
[2] Điều 39. Đơn phương chấm dứt hợp đồng lao động trái pháp luật 
    - Bộ luật Lao động 2019
```

### 4.4 SelfReflector

**File**: `query/self_reflector.py`

**Responsibilities**:
- Verify answer against evidence
- Check citation accuracy
- Detect contradictions
- Suggest improvements

**Verification Checklist**:
- [ ] Mỗi claim có evidence trong context
- [ ] Citations đúng điều luật
- [ ] Không có mâu thuẫn logic
- [ ] Trả lời đúng câu hỏi được đặt ra

---

## 5. Entity → Article Mapping Strategy

### 5.1 Hybrid Approach (Recommended)

```python
def get_articles_for_entities(entities: List[str]) -> Dict[str, List[Article]]:
    """
    Lấy điều luật cho mỗi entity với provenance tracking.
    
    Strategy:
    1. Ưu tiên EXTRACTED_FROM relationship (nếu có)
    2. Fallback về source_ids property
    3. Track mapping để dùng cho citation
    """
    mapping = {}
    
    for entity in entities:
        # Method 1: Via EXTRACTED_FROM relationship
        articles_via_rel = neo4j_query("""
            MATCH (e:Entity_legal_vn {name: $name})-[:EXTRACTED_FROM]->(d:DIEU_KHOAN)
            RETURN d.article_id, d.name, d.law_name, d.content
        """, name=entity.name)
        
        # Method 2: Via source_ids property
        if not articles_via_rel:
            source_ids = entity.source_ids
            articles_via_prop = load_articles_from_json(source_ids)
        
        # Combine and dedupe
        mapping[entity.name] = combine_articles(articles_via_rel, articles_via_prop)
    
    return mapping
```

### 5.2 Relevance Scoring

```python
def score_article_relevance(article, query, entity):
    """
    Score điều luật theo relevance với query.
    
    Factors:
    - Keyword match trong article content
    - Entity mention frequency
    - Semantic similarity (optional, via embeddings)
    """
    score = 0.0
    
    # Factor 1: Keyword match
    query_keywords = extract_keywords(query)
    keyword_matches = count_matches(article.content, query_keywords)
    score += 0.4 * (keyword_matches / len(query_keywords))
    
    # Factor 2: Entity mention
    entity_mentions = article.content.lower().count(entity.name.lower())
    score += 0.3 * min(entity_mentions / 3, 1.0)
    
    # Factor 3: Title relevance
    if any(kw in article.title.lower() for kw in query_keywords):
        score += 0.3
    
    return score
```

---

## 6. File Structure

```
query/
├── __init__.py                    # Exports
├── query_engine.py                # Legacy (giữ backward compatible)
├── agentic/                       # NEW: Agentic components
│   ├── __init__.py
│   ├── engine.py                  # AgenticQueryEngine
│   ├── planner.py                 # QueryPlanner
│   ├── reasoning_loop.py          # ReasoningLoop
│   ├── context_evaluator.py       # ContextEvaluator
│   ├── citation_generator.py      # CitationResponseGenerator
│   ├── self_reflector.py          # SelfReflector
│   ├── data_types.py              # All dataclasses
│   └── prompts.py                 # Agentic-specific prompts
├── context_retriever.py           # Enhanced with provenance
├── keyword_extractor.py           # Existing
├── response_generator.py          # Existing
├── prompts.py                     # Existing
└── result_logger.py               # Enhanced for trace
```

---

## 7. Configuration

### 7.1 settings.yaml additions

```yaml
agentic:
  enabled: true
  max_iterations: 3
  confidence_threshold: 0.8
  
  planning:
    model: "gemini-2.5-flash"
    temperature: 0.3
    
  evaluation:
    model: "gemini-2.5-flash"
    temperature: 0.1
    
  generation:
    model: "gemini-2.5-flash"
    temperature: 0.3
    
  reflection:
    model: "gemini-2.5-flash"
    temperature: 0.2
    
  trace:
    save_to_file: true
    output_dir: "outputs/traces"
    include_full_context: false  # Set true for debugging
```

---

## 8. Usage Example

```python
from query.agentic import AgenticQueryEngine

# Initialize
engine = AgenticQueryEngine.from_config("config/settings.yaml")

# Query with full trace
result = engine.query(
    "Người lao động có quyền nghỉ việc không cần lý do không?",
    return_trace=True
)

# Access results
print(result.answer)
print(result.citations)
print(result.confidence)

# View reasoning trace
for step in result.reasoning_trace:
    print(f"{step.step_name}: {step.output_summary}")

# Save trace to file
engine.save_trace(result, "outputs/traces/query_001.json")
```

---

## 9. Implementation Priority

| Priority | Component | Estimated Time |
|----------|-----------|----------------|
| 1 | data_types.py | 30 min |
| 2 | prompts.py (agentic) | 45 min |
| 3 | planner.py | 1 hour |
| 4 | context_evaluator.py | 1 hour |
| 5 | citation_generator.py | 1.5 hours |
| 6 | self_reflector.py | 1 hour |
| 7 | reasoning_loop.py | 1.5 hours |
| 8 | engine.py | 1 hour |
| 9 | CLI & testing | 1 hour |

**Total**: ~9 hours

---

## 10. Testing Plan

### Test Cases

1. **Simple factual**: "Tuổi nghỉ hưu của nam là bao nhiêu?"
2. **Procedural**: "Thủ tục đăng ký kết hôn gồm những bước nào?"
3. **Comparative**: "So sánh quyền của người lao động và người sử dụng lao động"
4. **Multi-part**: "Người lao động có những quyền gì và nghĩa vụ gì?"
5. **Complex**: "Trong trường hợp nào người lao động được đơn phương chấm dứt hợp đồng mà không cần báo trước?"

### Evaluation Metrics

- **Answer Quality**: Manual evaluation (1-5 scale)
- **Citation Accuracy**: % citations đúng điều luật
- **Latency**: Time to first response
- **Iteration Count**: Average iterations needed
