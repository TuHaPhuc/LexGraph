# Agentic Query Pipeline - Tài liệu Chi Tiết

## Mục lục
1. [Tổng quan](#1-tổng-quan)
2. [Kiến trúc Hệ thống](#2-kiến-trúc-hệ-thống)
3. [Non-Legal Question Routing](#3-non-legal-question-routing) ⭐ **NEW**
4. [Các Components](#4-các-components)
5. [Flow Chi Tiết](#5-flow-chi-tiết)
6. [Retrieval Strategies](#6-retrieval-strategies)
7. [Data Types](#7-data-types)
8. [Ví dụ Từng Trường Hợp](#8-ví-dụ-từng-trường-hợp)
9. [Tối ưu Hiệu suất](#9-tối-ưu-hiệu-suất)
10. [CLI Usage](#10-cli-usage)

---

## 1. Tổng quan

### 1.1 Agentic Query System là gì?

Agentic Query System là hệ thống truy vấn thông minh với khả năng **tự lập luận (reasoning)** để trả lời câu hỏi pháp luật Việt Nam. Khác với hệ thống RAG truyền thống (retrieve once → generate), Agentic System có:

- **Reasoning Loop**: Lặp đi lặp lại quá trình retrieve → evaluate → refine
- **Self-Reflection**: Tự kiểm tra và verify câu trả lời
- **Citation System**: Trích dẫn chính xác điều luật nguồn
- **Thinking Process**: Hiển thị quá trình suy nghĩ của model

### 1.2 So sánh với RAG truyền thống

| Đặc điểm | RAG Truyền thống | Agentic Query |
|----------|------------------|---------------|
| Retrieve | 1 lần | Nhiều lần (iterative) |
| Evaluate | Không | Có (confidence score) |
| Self-correct | Không | Có (refine keywords) |
| Citations | Thủ công | Tự động với [1], [2], ... |
| Verify | Không | Self-reflection |
| Thinking | Ẩn | Hiển thị |

### 1.3 Model được sử dụng

- **LLM (Planner/Evaluator/Reflector/Entity Selector)**: `gemini-2.5-flash-lite`
- **LLM (Generator)**: `gemini-3-pro-preview`
- **Graph Database**: Neo4j AuraDB
- **Vector Database**: ChromaDB (optional, currently disabled)

---

## 2. Kiến trúc Hệ thống

### 2.1 Pipeline Overview

```
┌────────────────────────────────────────────────────────────────────────┐
│                         AGENTIC QUERY PIPELINE                          │
└────────────────────────────────────────────────────────────────────────┘

[User Question]
      │
      ▼
┌─────────────────────────────────────────────────────────────────────────┐
│  0. PLANNING + ROUTING (1 LLM call)                                     │
│                                                                         │
│  QueryPlanner phân tích:                                                │
│  - is_legal_question: true/false                                        │
│  - Nếu non-legal → trả lời trực tiếp (non_legal_response)              │
│  - Nếu legal → extract keywords, chọn strategy                          │
└────────────────────────────────┬────────────────────────────────────────┘
                                 │
                    ┌────────────┴────────────┐
                    │                         │
              is_legal?                  is_legal?
                = NO                       = YES
                    │                         │
                    ▼                         ▼
     ┌──────────────────────┐    ┌─────────────────────────────┐
     │ RETURN non_legal_    │    │  Continue to RAG Pipeline   │
     │ response directly    │    │                             │
     │ (greeting, chitchat, │    │  ┌─────────────────┐        │
     │  general knowledge)  │    │  │  1. REASONING   │        │
     └──────────────────────┘    │  │     LOOP        │        │
                                 │  └────────┬────────┘        │
                                 │           │                 │
                                 │           ▼                 │
                                 │  ┌─────────────────┐        │
                                 │  │  2. GENERATE    │        │
                                 │  └────────┬────────┘        │
                                 │           │                 │
                                 │           ▼                 │
                                 │  ┌─────────────────┐        │
                                 │  │  3. REFLECT     │        │
                                 │  └─────────────────┘        │
                                 └─────────────────────────────┘
```

### 2.2 RAG Pipeline Detail (cho Legal Questions)

```
┌─────────────────┐
│  1. PLANNING    │◄── QueryPlanner
│   (Gemini LLM)  │    - Phân tích intent
│                 │    - Đánh giá complexity  
│                 │    - Extract keywords
│                 │    - Chọn strategy
└────────┬────────┘
         │
         ▼
┌─────────────────────────────────────────────────────────────┐
│                    2. REASONING LOOP                         │
│  ┌─────────────────────────────────────────────────────────┐ │
│  │  Iteration 1..N (max_iterations=2)                      │ │
│  │                                                         │ │
│  │  ┌──────────┐   ┌──────────┐   ┌──────────┐            │ │
│  │  │ RETRIEVE │──▶│ EVALUATE │──▶│  DECIDE  │            │ │
│  │  │          │   │          │   │          │            │ │
│  │  │ Neo4j +  │   │ LLM đánh │   │ Đủ? →    │            │ │
│  │  │ ChromaDB │   │ giá ctx  │   │ Proceed  │            │ │
│  │  └──────────┘   └──────────┘   │          │            │ │
│  │        ▲                       │ Thiếu? → │            │ │
│  │        │                       │ Refine   │            │ │
│  │        └───────────────────────┴──────────┘            │ │
│  │                                                         │ │
│  │  + Direct Fetch: Lấy điều luật cụ thể từ suggestions   │ │
│  │  + Skip Retrieval: Bỏ qua nếu Direct Fetch đủ         │ │
│  └─────────────────────────────────────────────────────────┘ │
└────────────────────────┬────────────────────────────────────┘
                         │
                         ▼
┌─────────────────┐
│  3. GENERATE    │◄── CitationResponseGenerator
│   (Gemini LLM)  │    - Thinking process
│                 │    - Answer với citations
│                 │    - Format [1], [2], ...
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│  4. REFLECT     │◄── SelfReflector
│   (Gemini LLM)  │    - Verify citations
│                 │    - Check logic
│                 │    - Fix issues
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│  5. RESULT      │◄── AgenticQueryResult
│                 │    - Answer + citations
│                 │    - Thinking
│                 │    - Confidence score
│                 │    - Trace log
└─────────────────┘
```

### 2.2 Component Interaction

```
AgenticQueryEngine
├── QueryPlanner          # Phân tích câu hỏi
├── ReasoningLoop         # Vòng lặp retrieve-evaluate
│   ├── ContextRetriever  # Truy vấn Neo4j/ChromaDB
│   └── ContextEvaluator  # Đánh giá context
├── CitationGenerator     # Tạo câu trả lời với citations
└── SelfReflector         # Tự kiểm tra và verify
```

---

## 3. Non-Legal Question Routing ⭐ NEW

### 3.1 Tổng quan

Hệ thống tự động nhận diện và xử lý câu hỏi **phi pháp luật** (non-legal) trong **1 LLM call duy nhất**.

Các loại câu hỏi phi pháp luật:
- **greeting**: "Xin chào", "Hello"
- **general_knowledge**: "Thủ đô Việt Nam ở đâu?", "1 + 1 = ?"
- **chitchat**: "Bạn khỏe không?"
- **coding**: "Viết code Python tính tổng"
- **personal**: "Tên bạn là gì?"
- **other**: Các câu hỏi khác không liên quan pháp luật

### 3.2 Flow Routing

```
[User Question]
       │
       ▼
┌────────────────────────────────────────┐
│  QueryPlanner.plan()                   │
│  (1 LLM call - gemini-3-flash-preview) │
│                                        │
│  Step 1: Phân loại is_legal_question   │
│  Step 2: Nếu non-legal → Trả lời ngay  │
└────────────────────────────────────────┘
       │
       ├── is_legal = false
       │       │
       │       ▼
       │   ┌─────────────────────────────┐
       │   │ Return non_legal_response   │
       │   │ directly (no RAG needed)    │
       │   └─────────────────────────────┘
       │
       └── is_legal = true
               │
               ▼
       ┌─────────────────────────────┐
       │ Continue RAG Pipeline       │
       │ (Reasoning Loop → Generate) │
       └─────────────────────────────┘
```

### 3.3 Implementation Details

**QueryPlan** có thêm field:
- `is_legal_question: bool` - True nếu là câu hỏi pháp luật
- `non_legal_category: Optional[str]` - Loại câu hỏi phi pháp luật
- `non_legal_response: Optional[str]` - Câu trả lời trực tiếp (nếu non-legal)

**LLM Prompt được tối ưu**:
```json
// Non-legal question response
{
  "is_legal_question": false,
  "non_legal_category": "greeting",
  "non_legal_response": "Chào bạn! Tôi là trợ lý pháp luật Việt Nam..."
}

// Legal question - continue pipeline
{
  "is_legal_question": true,
  "intent": "factual",
  "complexity": "moderate",
  ...
}
```

### 3.4 Ví dụ

| Câu hỏi | is_legal | Category | Response |
|---------|----------|----------|----------|
| "Xin chào" | false | greeting | "Chào bạn! Tôi là trợ lý pháp luật..." |
| "Thủ đô Việt Nam?" | false | general_knowledge | "Hà Nội là thủ đô..." |
| "2 + 2 = ?" | false | general_knowledge | "2 + 2 = 4" |
| "Quy định nghỉ thai sản?" | true | - | → RAG Pipeline |
| "Tuổi nghỉ hưu?" | true | - | → RAG Pipeline |

### 3.5 Lợi ích

- ⚡ **1 LLM call** thay vì 2 (classify + respond riêng)
- 🚀 **Latency thấp** cho non-legal questions (~1s)
- 💰 **Tiết kiệm tokens** không chạy RAG cho câu hỏi không cần thiết
- 🎯 **UX tốt** - người dùng nhận phản hồi nhanh

---

## 4. Các Components

### 4.1 QueryPlanner

**File**: `query/agentic/planner.py`

**Nhiệm vụ**: Phân tích câu hỏi, **routing**, và lập kế hoạch truy vấn.

**Input**: Câu hỏi của user

**Output**: `QueryPlan` gồm:
- `is_legal_question`: True/False (routing decision)
- `non_legal_category`: Loại câu hỏi non-legal (nếu có)
- `non_legal_response`: Câu trả lời trực tiếp (nếu non-legal)
- `intent`: Ý định câu hỏi (factual, procedural, comparative, ...)
- `complexity`: Độ phức tạp (simple, moderate, complex)
- `retrieval_strategy`: Chiến lược truy vấn
- `initial_keywords`: Keywords để search

**Các Intent Types**:

| Intent | Mô tả | Ví dụ |
|--------|-------|-------|
| `factual` | Hỏi sự kiện, con số | "Tuổi nghỉ hưu là bao nhiêu?" |
| `procedural` | Hỏi quy trình, thủ tục | "Thủ tục đăng ký kết hôn?" |
| `comparative` | So sánh | "So sánh hợp đồng xác định và không xác định thời hạn?" |
| `definitional` | Định nghĩa | "Thế nào là hợp đồng lao động?" |
| `conditional` | Điều kiện | "Khi nào được đơn phương chấm dứt HĐLĐ?" |
| `multi_part` | Nhiều phần | "Quyền và nghĩa vụ của người lao động?" |

**Complexity Levels**:

| Level | Đặc điểm | Articles cần |
|-------|----------|--------------|
| `simple` | 1 khái niệm | 1-2 điều |
| `moderate` | 2-3 khái niệm | 2-4 điều |
| `complex` | Nhiều khái niệm, cần reasoning | 4+ điều |

---

### 4.2 ReasoningLoop

**File**: `query/agentic/reasoning_loop.py`

**Nhiệm vụ**: Vòng lặp retrieve → evaluate → decide → refine.

**Parameters**:
- `max_iterations`: Số lần lặp tối đa (default: 2)
- `confidence_threshold`: Ngưỡng để dừng (default: 0.7)

**Flow chi tiết**:

```python
for iteration in range(1, max_iterations + 1):
    # 1. Retrieve (trừ khi skip)
    if not skip_retrieval:
        context = retrieve(keywords, strategy)
        accumulated.merge(context)
    
    # 2. Evaluate
    evaluation = evaluator.evaluate(question, accumulated)
    
    # 2.5. Direct Fetch (nếu evaluator suggest) — MAX 10 requests
    if evaluation.direct_article_requests:
        # ⭐ HARD_CAP = 15 safety net (3-layer defense)
        articles = fetch_direct_articles(requests[:15])
        accumulated.add(articles)
        if len(articles) >= 3:
            skip_next_retrieval = True
    
    # 3. Decide
    if evaluation.is_sufficient:
        break
    
    # 4. Refine keywords for next iteration
    keywords = refine_keywords(evaluation.missing_info)
```

**Optimizations**:
- **Skip Retrieval**: Bỏ qua retrieval nếu Direct Fetch ≥3 articles
- **Caching**: Cache kết quả retrieval theo keyword hash

---

### 4.3 ContextRetriever ⭐ UPDATED (March 2026)

**File**: `query/context_retriever.py`

**Nhiệm vụ**: Truy vấn context từ Neo4j.

**4 Retrieval Modes**:

1. **LOCAL (entity_focused)**
   ```
   Keywords → Law-Name Shortcut? → Score-based Pre-filter → LLM Entity Selection (Law Grouping) → Relationships → Articles
   ```

2. **GLOBAL (relationship_focused)**
   ```
   Keywords → Law-Name Shortcut? → Score-based Pre-filter → LLM Entity Selection (Law Grouping) → Relationships → Articles
   ```

3. **HYBRID** (default)
   ```
   Kết hợp cả LOCAL và GLOBAL, deduplicate results
   ```

4. **ARTICLE_DIRECT** ⭐ NEW handler
   ```
   All Keywords → retrieve_hybrid(all_keywords, all_keywords)
   ```

**⭐ Law-Name Shortcut (March 2026)**:
- Check keywords against `_law_name_to_json_paths` mapping
- Nếu keyword khớp tên luật → `search_articles_by_law_name()` trực tiếp
- Bypass entity selection hoàn toàn cho phần law-name
- Score normalization: `min(raw_score / 20.0, 0.95)`
- Merge kết quả shortcut + entity-based results

**⭐ Score-based Pre-filter (March 2026)**:
- Thay boolean match bằng score-based: name=+3, source_ids=+2, desc=+1
- Sort entities theo tổng score giảm dần
- Entities khớp tên được ưu tiên lên đầu danh sách cho LLM

**⭐ Law Grouping (March 2026)**:
- Entities grouped by source law: `### Từ văn bản: X`
- Giúp LLM phân biệt entities cùng tên từ các luật khác nhau
- LLM chọn 15 entities liên quan nhất

---

### 4.4 ContextEvaluator ⭐ UPDATED (March 2026)

**File**: `query/agentic/context_evaluator.py`

**Nhiệm vụ**: Đánh giá context có đủ để trả lời chưa.

**⭐ Thay đổi (March 2026)**:
- `MAX_DIRECT_REQUESTS = 10`: Hard cap cho `direct_article_requests` (ngăn LLM dump 241 điều luật)
- Prompt thêm: `"direct_article_requests TỐI ĐA 10 điều luật"` + anti-dump instruction
- Graceful fallback: `_fallback_evaluation()` thay vì `raise RuntimeError` khi LLM fail

**Output**: `ContextEvaluation` gồm:
- `confidence_score`: 0.0 - 1.0
- `is_sufficient`: True nếu score ≥ threshold
- `entity_coverage`: Đủ entities chưa
- `article_coverage`: Đủ điều luật chưa
- `missing_info`: Thông tin còn thiếu
- `suggestions`: Gợi ý keywords mới
- `direct_article_requests`: Yêu cầu lấy điều luật cụ thể **(tối đa 10)**

**Ví dụ output**:
```json
{
  "confidence_score": 0.4,
  "is_sufficient": false,
  "entity_coverage": 0.5,
  "article_coverage": 0.3,
  "missing_info": ["thiếu điều luật về thời gian thử việc cụ thể"],
  "suggestions": ["thử việc", "thời gian thử việc tối đa"],
  "direct_article_requests": [
    {"article_number": "25", "law_name": "Bộ luật Lao động 2019", "reason": "Quy định về thời gian thử việc"}
  ]
}
```

---

### 4.5 CitationResponseGenerator

**File**: `query/agentic/citation_generator.py`

**Nhiệm vụ**: Tạo câu trả lời với citations và thinking.

**Features**:
- **Thinking Process**: Model viết quá trình suy nghĩ trước khi trả lời
- **Inline Citations**: `[1]`, `[2]`, ... trong câu trả lời
- **Citation Details**: Điều số, tiêu đề, tên luật

**Output**: `DraftResponse` gồm:
- `thinking`: Quá trình suy nghĩ
- `answer_text`: Câu trả lời với citations
- `citations`: List các citation chi tiết

**Thinking Output Example**:
```
1. **Phân tích câu hỏi**: Câu hỏi yêu cầu xác định thời gian thử việc tối đa.

2. **Xác định điều luật liên quan**: 
   - Điều 25 Bộ luật Lao động 2019 quy định về thời gian thử việc
   - Điều 24 quy định các trường hợp không áp dụng thử việc

3. **Lập luận pháp lý**: Theo Điều 25, thời gian thử việc phụ thuộc vào...

4. **Kiểm tra logic**: Câu trả lời đã bao quát các trường hợp...

5. **Ngoại lệ**: Hợp đồng dưới 1 tháng không áp dụng thử việc.
```

---

### 4.6 SelfReflector

**File**: `query/agentic/self_reflector.py`

**Nhiệm vụ**: Kiểm tra và verify câu trả lời.

**Checks**:
1. **Citation Accuracy**: Citations có đúng với điều luật không?
2. **Claim Support**: Mỗi claim có được support bởi evidence?
3. **Logical Consistency**: Có mâu thuẫn logic không?
4. **Completeness**: Có thiếu thông tin quan trọng không?

**Output**: `VerificationResult` gồm:
- `passed`: True/False
- `issues`: Danh sách vấn đề phát hiện
- `refined_answer`: Câu trả lời đã sửa (nếu cần)

---

## 5. Flow Chi Tiết

### 5.1 Query Processing Flow

```
User: "Thời gian thử việc tối đa là bao lâu?"
                    │
                    ▼
        ┌───────────────────────┐
        │   STEP 1: PLANNING    │
        └───────────────────────┘
                    │
        QueryPlanner.plan()
        - Intent: factual
        - Complexity: simple
        - Keywords: {
            high_level: ["lao động", "thử việc"],
            low_level: ["thời gian thử việc", "thử việc tối đa"]
          }
        - Strategy: entity_focused
                    │
                    ▼
        ┌───────────────────────┐
        │ STEP 2: REASONING     │
        │      LOOP             │
        └───────────────────────┘
                    │
        ╔═══════════════════════╗
        ║   Iteration 1/2       ║
        ╚═══════════════════════╝
                    │
        ├── RETRIEVE
        │   Pre-filter: 200 entities from 31,029
        │   LLM Selection: 15 entities
        │   Articles: 4 found
        │
        ├── EVALUATE
        │   Confidence: 0.40 (< 0.7 threshold)
        │   Missing: "thiếu điều luật cụ thể về thời gian"
        │   Direct Requests: [Điều 25, Điều 24, Điều 26, Điều 27]
        │
        ├── DIRECT FETCH
        │   ✓ Điều 25 - Thời gian thử việc
        │   ✓ Điều 24 - Thử việc
        │   ✓ Điều 26 - Tiền lương thử việc
        │   ✓ Điều 27 - Kết thúc thời gian thử việc
        │   → 4 articles, skip next retrieval
        │
        ├── REFINE KEYWORDS
        │   +0 high, +0 low (đã đủ)
        │
        ╔═══════════════════════╗
        ║   Iteration 2/2       ║
        ╚═══════════════════════╝
        │
        ├── SKIP RETRIEVAL (Direct Fetch sufficient)
        │
        ├── EVALUATE
        │   Confidence: 0.47
        │   Direct Requests: [Điều 25, Điều 24]
        │
        ├── DIRECT FETCH
        │   ✓ 2 more articles
        │
        └── MAX ITERATIONS → proceed
                    │
                    ▼
        ┌───────────────────────┐
        │  STEP 3: GENERATE     │
        └───────────────────────┘
                    │
        CitationGenerator.generate()
        - Thinking: 1372 chars
        - Answer: với [5], [6] citations
        - Citations: 2
                    │
                    ▼
        ┌───────────────────────┐
        │  STEP 4: REFLECT      │
        └───────────────────────┘
                    │
        SelfReflector.reflect()
        - Passed: True
        - Issues: 0
                    │
                    ▼
        ┌───────────────────────┐
        │  FINAL RESULT         │
        └───────────────────────┘
        
        🧠 Thinking: "1. Phân tích câu hỏi..."
        
        💡 Answer: "Thời gian thử việc tối đa được quy định 
           cụ thể tại Bộ luật Lao động 2019..."
        
        📚 Citations:
           [5] Điều 25 - Bộ luật Lao động 2019
           [6] Điều 24 - Bộ luật Lao động 2019
        
        📊 Confidence: 47%
        ⏱️ Time: 86.9s
```

---

## 6. Retrieval Strategies

### 6.1 LOCAL Strategy (entity_focused)

**Khi nào dùng**: 
- Câu hỏi về entity cụ thể
- Hỏi về người, tổ chức, văn bản cụ thể

**Flow**:
```
Keywords
    │
    ▼
Pre-filter Entities (top 200)
    │
    ▼
LLM Selection (top 15)
    │
    ▼
Get Related Entities (1-hop)
    │
    ▼
Get Articles từ Entities
```

**Ví dụ**:
```
Q: "Quyền của người lao động là gì?"

Keywords: ["người lao động", "quyền"]
     │
     ▼
Entities: [người lao động, quyền, nghĩa vụ, ...]
     │
     ▼
Articles: [Điều 5, Điều 6, ...]
```

### 6.2 GLOBAL Strategy (relationship_focused)

**Khi nào dùng**:
- Câu hỏi về mối quan hệ, quy trình
- Hỏi "A và B có quan hệ gì?"

**Flow**:
```
Keywords
    │
    ▼
Vector Search Relationships
    │
    ▼
Get Connected Entities
    │
    ▼
Get Articles từ Relationships
```

**Ví dụ**:
```
Q: "Mối quan hệ giữa NSDLĐ và NLĐ trong thử việc?"

Relationships: [
  NSDLĐ --[KÝ_KẾT]--> HĐ thử việc
  NLĐ --[LÀ_BÊN_TRONG]--> HĐ thử việc
  HĐ thử việc --[TUÂN_THỦ]--> Điều 25
]
```

### 6.3 HYBRID Strategy (default)

**Khi nào dùng**:
- Câu hỏi phức tạp cần cả entity và relationship
- Không chắc strategy nào tốt hơn

**Flow**:
```
              ┌─── LOCAL ───┐
Keywords ─────┤              ├───▶ Merge & Dedupe ───▶ Articles
              └─── GLOBAL ──┘
```

---

## 7. Data Types

### 7.1 Core Data Classes

```python
# Query Planning
@dataclass
class QueryPlan:
    original_query: str
    intent: QueryIntent          # factual, procedural, ...
    complexity: QueryComplexity  # simple, moderate, complex
    sub_questions: List[str]
    retrieval_strategy: RetrievalStrategy
    initial_keywords: Dict[str, List[str]]
    reasoning: str

# Context
@dataclass
class AccumulatedContext:
    entities: List[RetrievedEntityWithProvenance]
    relationships: List[Dict[str, Any]]
    articles: List[RetrievedArticleWithContext]
    entity_article_map: Dict[str, EntityArticleMapping]
    iteration_history: List[Dict[str, Any]]

# Evaluation
@dataclass
class ContextEvaluation:
    confidence_score: float      # 0.0 - 1.0
    is_sufficient: bool
    entity_coverage: float
    article_coverage: float
    relationship_coverage: float
    missing_info: List[str]
    suggestions: List[str]
    direct_article_requests: List[Dict[str, str]]

# Response
@dataclass
class DraftResponse:
    answer_text: str
    citations: List[Citation]
    thinking: str = ""

@dataclass
class Citation:
    id: str                  # [1], [2], ...
    article_number: str      # Điều 25
    article_title: str       # Thời gian thử việc
    law_name: str           # Bộ luật Lao động 2019
    content_snippet: str
    full_article_id: str

# Final Result
@dataclass
class AgenticQueryResult:
    question: str
    answer: str
    citations: List[Citation]
    thinking: str
    confidence: float
    reasoning_steps: List[ReasoningStep]
    context_summary: Dict[str, Any]
    verification: VerificationResult
    metadata: Dict[str, Any]
```

### 7.2 Enums

```python
class QueryIntent(str, Enum):
    FACTUAL = "factual"
    PROCEDURAL = "procedural"
    COMPARATIVE = "comparative"
    MULTI_PART = "multi_part"
    DEFINITIONAL = "definitional"
    CONDITIONAL = "conditional"

class QueryComplexity(str, Enum):
    SIMPLE = "simple"
    MODERATE = "moderate"
    COMPLEX = "complex"

class RetrievalStrategy(str, Enum):
    ENTITY_FOCUSED = "entity_focused"      # LOCAL
    RELATIONSHIP_FOCUSED = "relationship_focused"  # GLOBAL
    HYBRID = "hybrid"
    ARTICLE_DIRECT = "article_direct"

class StepType(str, Enum):
    PLANNING = "planning"
    RETRIEVE = "retrieve"
    EVALUATE = "evaluate"
    GENERATE = "generate"
    REFLECT = "reflect"
    REFINE = "refine"
```

---

## 8. Ví dụ Từng Trường Hợp

### 8.1 Câu hỏi Factual (Đơn giản)

**Input**:
```
"Tuổi nghỉ hưu của nam giới là bao nhiêu?"
```

**Planning**:
```json
{
  "intent": "factual",
  "complexity": "simple",
  "retrieval_strategy": "entity_focused",
  "keywords": {
    "high_level": ["nghỉ hưu", "tuổi nghỉ hưu"],
    "low_level": ["nam giới", "tuổi nghỉ hưu nam"]
  }
}
```

**Processing**:
- Iteration 1: Tìm được Điều 169 BLLĐ 2019
- Evaluate: Confidence 0.85 ✓
- Generate với citation [1]

**Output**:
```
💡 Answer: Theo quy định tại Điều 169 Bộ luật Lao động 2019 [1], 
tuổi nghỉ hưu của người lao động trong điều kiện lao động bình 
thường được điều chỉnh theo lộ trình cho đến khi đủ 62 tuổi đối 
với lao động nam vào năm 2028...

📚 Citations:
[1] Điều 169 - Tuổi nghỉ hưu - Bộ luật Lao động 2019
```

---

### 8.2 Câu hỏi Procedural (Quy trình)

**Input**:
```
"Thủ tục đăng ký kết hôn gồm những bước nào?"
```

**Planning**:
```json
{
  "intent": "procedural",
  "complexity": "moderate",
  "retrieval_strategy": "hybrid",
  "keywords": {
    "high_level": ["kết hôn", "hôn nhân gia đình"],
    "low_level": ["đăng ký kết hôn", "thủ tục kết hôn", "giấy tờ kết hôn"]
  }
}
```

**Processing**:
- Iteration 1: Tìm entities về đăng ký kết hôn
- Evaluate: Missing "điều kiện kết hôn"
- Direct Fetch: Điều 8, 9, 10 Luật HNGĐ 2014
- Iteration 2: Sufficient

**Output**:
```
💡 Answer: Thủ tục đăng ký kết hôn theo Luật Hôn nhân và Gia đình 2014 
gồm các bước sau:

1. **Chuẩn bị hồ sơ** [1]:
   - Tờ khai đăng ký kết hôn
   - Giấy xác nhận tình trạng hôn nhân...

2. **Nộp hồ sơ** [2]: Nộp tại UBND cấp xã nơi cư trú...

3. **Xét duyệt** [3]: Trong 5 ngày làm việc...

📚 Citations:
[1] Điều 9 - Luật Hôn nhân và Gia đình 2014
[2] Điều 10 - Luật Hôn nhân và Gia đình 2014
[3] Điều 11 - Luật Hôn nhân và Gia đình 2014
```

---

### 8.3 Câu hỏi Comparative (So sánh)

**Input**:
```
"So sánh hợp đồng lao động xác định thời hạn và không xác định thời hạn?"
```

**Planning**:
```json
{
  "intent": "comparative",
  "complexity": "moderate",
  "retrieval_strategy": "hybrid",
  "keywords": {
    "high_level": ["hợp đồng lao động", "loại hợp đồng"],
    "low_level": ["hợp đồng xác định thời hạn", "hợp đồng không xác định thời hạn"]
  }
}
```

**Processing**:
- Cần tìm nhiều điều để so sánh đặc điểm của 2 loại
- Direct Fetch: Điều 20, 21, 22 BLLĐ 2019

**Output**:
```
💡 Answer: So sánh hai loại hợp đồng lao động theo Bộ luật Lao động 2019:

| Tiêu chí | HĐLĐ Xác định thời hạn [1] | HĐLĐ Không xác định [1] |
|----------|---------------------------|------------------------|
| Thời hạn | Từ 12-36 tháng | Không giới hạn |
| Gia hạn | Tối đa 2 lần [2] | Không cần |
| Chấm dứt | Hết hạn tự động | Theo thỏa thuận [3] |

📚 Citations:
[1] Điều 20 - Loại hợp đồng lao động - BLLĐ 2019
[2] Điều 22 - Phụ lục hợp đồng - BLLĐ 2019
[3] Điều 34 - Chấm dứt HĐLĐ - BLLĐ 2019
```

---

### 8.4 Câu hỏi Conditional (Điều kiện)

**Input**:
```
"Khi nào người lao động được đơn phương chấm dứt hợp đồng lao động không cần báo trước?"
```

**Planning**:
```json
{
  "intent": "conditional",
  "complexity": "moderate",
  "retrieval_strategy": "entity_focused",
  "keywords": {
    "high_level": ["chấm dứt hợp đồng", "quyền đơn phương"],
    "low_level": ["đơn phương chấm dứt", "không cần báo trước", "nghỉ việc"]
  }
}
```

**Output**:
```
🧠 Thinking:
1. Phân tích: Câu hỏi về điều kiện để NLĐ nghỉ việc ngay lập tức
2. Điều luật liên quan: Điều 35 BLLĐ 2019 - Quyền đơn phương chấm dứt HĐLĐ
3. Lập luận: Khoản 2 Điều 35 liệt kê các trường hợp cụ thể...

💡 Answer: Theo Điều 35 Bộ luật Lao động 2019 [1], người lao động 
được quyền đơn phương chấm dứt hợp đồng lao động không cần báo trước 
trong các trường hợp sau:

1. Không được bố trí đúng công việc, địa điểm làm việc theo HĐLĐ [1]
2. Không được trả đủ lương hoặc trả không đúng thời hạn [1]
3. Bị ngược đãi, đánh đập, có lời nói, hành vi nhục mạ [1]
4. Bị quấy rối tình dục tại nơi làm việc [1]
5. Lao động nữ mang thai phải nghỉ việc theo chỉ định [1]
6. Đủ tuổi nghỉ hưu [1]
7. Người sử dụng lao động cung cấp thông tin không trung thực [1]

📚 Citations:
[1] Điều 35 - Quyền đơn phương chấm dứt HĐLĐ của NLĐ - BLLĐ 2019
```

---

### 8.5 Câu hỏi Multi-part (Nhiều phần)

**Input**:
```
"Quyền và nghĩa vụ của người lao động theo pháp luật lao động?"
```

**Planning**:
```json
{
  "intent": "multi_part",
  "complexity": "complex",
  "sub_questions": [
    "Quyền của người lao động là gì?",
    "Nghĩa vụ của người lao động là gì?"
  ],
  "retrieval_strategy": "hybrid",
  "keywords": {
    "high_level": ["người lao động", "quyền nghĩa vụ"],
    "low_level": ["quyền người lao động", "nghĩa vụ người lao động"]
  }
}
```

**Processing**:
- Cần tìm cả Điều 5 (quyền) và Điều 6 (nghĩa vụ) BLLĐ 2019
- 2 iterations để cover đầy đủ

**Output**:
```
💡 Answer: Theo Bộ luật Lao động 2019, quyền và nghĩa vụ của người 
lao động được quy định như sau:

## I. QUYỀN CỦA NGƯỜI LAO ĐỘNG [1]

1. Làm việc, tự do lựa chọn việc làm, nơi làm việc, nghề nghiệp
2. Hưởng lương phù hợp với trình độ, kỹ năng nghề
3. Được bảo hộ lao động, làm việc trong điều kiện an toàn
4. Nghỉ ngơi, nghỉ phép hằng năm
5. Thành lập, gia nhập, hoạt động trong tổ chức đại diện NLĐ
...

## II. NGHĨA VỤ CỦA NGƯỜI LAO ĐỘNG [2]

1. Thực hiện hợp đồng lao động, thỏa ước lao động tập thể
2. Chấp hành kỷ luật lao động, nội quy lao động
3. Tuân thủ sự quản lý, điều hành của NSDLĐ
4. Thực hiện quy định về an toàn, vệ sinh lao động
...

📚 Citations:
[1] Điều 5 - Quyền của người lao động - BLLĐ 2019
[2] Điều 6 - Nghĩa vụ của người lao động - BLLĐ 2019
```

---

### 8.6 Câu hỏi Definitional (Định nghĩa)

**Input**:
```
"Thế nào là hợp đồng lao động?"
```

**Planning**:
```json
{
  "intent": "definitional",
  "complexity": "simple",
  "retrieval_strategy": "entity_focused",
  "keywords": {
    "high_level": ["hợp đồng lao động"],
    "low_level": ["định nghĩa hợp đồng lao động", "khái niệm hợp đồng lao động"]
  }
}
```

**Output**:
```
💡 Answer: Theo Điều 13 Bộ luật Lao động 2019 [1]:

**Hợp đồng lao động** là sự thỏa thuận giữa người lao động và 
người sử dụng lao động về:
- Việc làm có trả công
- Tiền lương
- Điều kiện lao động
- Quyền và nghĩa vụ của mỗi bên trong quan hệ lao động

📚 Citations:
[1] Điều 13 - Hợp đồng lao động - Bộ luật Lao động 2019
```

---

## 9. Tối ưu Hiệu suất

### 9.1 Các Optimizations đã Implement

| Optimization | Mô tả | Tiết kiệm |
|--------------|-------|-----------|
| **max_iterations: 3→2** | Giảm số vòng lặp | ~30% time |
| **confidence_threshold: 0.8→0.7** | Dễ đạt ngưỡng hơn | ~20% time |
| **LLM Selection Cache** | Cache kết quả selection | ~50% nếu cache hit |
| **Skip Retrieval** | Bỏ qua nếu Direct Fetch ≥3 | ~40% time |
| **Pre-filter 200** | Giảm input cho LLM | ~60% token |

### 9.2 Performance Metrics

**Trước optimization**:
- Total time: ~186s
- LLM Selection: ~150s (80%)
- Generate: ~20s
- Reflect: ~10s

**Sau optimization**:
- Total time: ~87s
- LLM Selection: ~22s (với cache/skip)
- Generate: ~8s
- Reflect: ~8s

### 9.3 Config Settings

**File**: `config/settings.yaml`

```yaml
agentic_query:
  max_iterations: 2
  confidence_threshold: 0.7
  model: "gemini-2.5-flash-lite"
  generator_model: "gemini-3-pro-preview"
  temperature:
    planning: 0.3
    evaluation: 0.1
    generation: 0.3
    reflection: 0.2
  
retrieval:
  top_k: 10
  top_k_articles: 5
  max_hops: 1
  pre_filter_count: 200
  llm_select_count: 15
  max_direct_requests: 10    # ⭐ Hard cap for direct_article_requests
  direct_fetch_hard_cap: 15  # ⭐ Safety net in reasoning_loop
```

---

## 10. CLI Usage

### 10.1 Basic Query

```bash
python query_agentic_cli.py "Thời gian thử việc tối đa là bao lâu?"
```

### 10.2 With Strategy Override

```bash
# LOCAL strategy (entity_focused)
python query_agentic_cli.py --strategy local "Quyền của người lao động?"

# GLOBAL strategy (relationship_focused)
python query_agentic_cli.py --strategy global "Mối quan hệ giữa NSDLĐ và NLĐ?"

# HYBRID strategy (default)
python query_agentic_cli.py --strategy hybrid "So sánh hai loại hợp đồng?"
```

### 10.3 Verbose Mode

```bash
# Show full thinking content
python query_agentic_cli.py --verbose "Câu hỏi của bạn"
```

### 10.4 Output Format

```
============================================================
🤖 AGENTIC QUERY RESULT
============================================================

❓ Câu hỏi: ...

🧠 Model Thinking:
----------------------------------------
1. Phân tích câu hỏi: ...
2. Xác định điều luật: ...
3. Lập luận pháp lý: ...
----------------------------------------

💡 Câu trả lời:
...

📊 Confidence: 47.00%

📚 Trích dẫn:
----------------------------------------
  [1] Điều X - Tên văn bản
  [2] Điều Y - Tên văn bản
----------------------------------------

📈 Metadata:
   • Model: gemini-2.5-flash
   • Max Iterations: 2
   • Iterations Used: 1
   • Confidence Threshold: 0.7
   • Entities: 15
   • Articles: 8
   • Time: 86.9s
   • Verification: ✓
   • Thinking: 1372 chars
   • Trace: outputs/traces/trace_YYYYMMDD_HHMMSS.json

============================================================
```

### 10.5 Trace Files

Mỗi query tạo một trace file JSON:

**Path**: `outputs/traces/trace_YYYYMMDD_HHMMSS.json`

**Content**:
```json
{
  "query_id": "20260208_202239",
  "question": "Thời gian thử việc tối đa là bao lâu?",
  "timestamp": "2026-02-08T20:22:39",
  "steps": [
    {
      "step_name": "Query Analysis & Planning",
      "step_type": "planning",
      "input_summary": "...",
      "output_summary": "...",
      "full_output": {...},
      "duration_ms": 3200
    },
    ...
  ],
  "result": {
    "answer": "...",
    "citations": [...],
    "thinking": "...",
    "confidence": 0.47
  },
  "total_duration_ms": 86915
}
```

---

## Appendix A: File Structure

```
query/agentic/
├── __init__.py           # Module exports
├── data_types.py         # All dataclasses
├── prompts.py            # LLM prompts
├── planner.py            # QueryPlanner
├── reasoning_loop.py     # ReasoningLoop
├── context_evaluator.py  # ContextEvaluator
├── citation_generator.py # CitationResponseGenerator
├── self_reflector.py     # SelfReflector
└── engine.py             # AgenticQueryEngine (main)
```

## Appendix B: Environment Variables

```bash
GEMINI_API_KEY=your_api_key
NEO4J_URI=neo4j+s://xxx.databases.neo4j.io
NEO4J_USER=neo4j
NEO4J_PASSWORD=your_password
```

---

*Document Version: 1.0*
*Last Updated: 2026-02-08*
*Author: Legal-Graph Development Team*
