# 📚 AGENTIC QUERY WORKFLOW - CHI TIẾT TỪNG BƯỚC

> **Document này mô tả chi tiết workflow của hệ thống Agentic Query cho Legal Knowledge Graph**

---

## 📑 MỤC LỤC

1. [Tổng quan Pipeline](#1-tổng-quan-pipeline)
2. [🔗 Data Flow - Liên kết giữa các bước](#2--data-flow---liên-kết-giữa-các-bước)
3. [STEP 0: Non-Legal Routing](#3-step-0-non-legal-routing)
4. [STEP 1: Query Planning](#4-step-1-query-planning)
5. [STEP 2: Reasoning Loop](#5-step-2-reasoning-loop)
   - [🔁 Chi tiết từng Iteration - Giải thích bằng lời](#-chi-tiết-từng-iteration---giải-thích-bằng-lời)
     - [① Retrieve - Bước Tìm Kiếm](#-retrieve---bước-tìm-kiếm)
     - [② Evaluate - Bước Đánh Giá](#-evaluate---bước-đánh-giá)
     - [③ Decision - Bước Quyết Định](#-decision---bước-quyết-định)
     - [④ Direct Fetch - Lấy Điều Luật Trực Tiếp](#-direct-fetch---lấy-điều-luật-trực-tiếp)
     - [⑤ Refine - Tinh Chỉnh Keywords](#-refine---tinh-chỉnh-keywords)
   - [📊 Ví dụ hoàn chỉnh 2 Iterations](#-ví-dụ-hoàn-chỉnh-2-iterations)
   - [❓ Các câu hỏi thường gặp](#-các-câu-hỏi-thường-gặp)
   - [📚 Giải thích các khái niệm quan trọng](#-giải-thích-các-khái-niệm-quan-trọng)
     - [0️⃣ is_sufficient](#0️⃣-is_sufficient-đã-đủ-thông-tin-chưa) ⭐ NEW
     - [1️⃣ missing_info](#1️⃣-missing_info-thông-tin-còn-thiếu)
     - [2️⃣ suggestions](#2️⃣-suggestions-gợi-ý-tìm-kiếm)
     - [3️⃣ direct_article_requests](#3️⃣-direct_article_requests-yêu-cầu-lấy-điều-luật-trực-tiếp)
     - [4️⃣ PDF Prefetch](#4️⃣-pdf-prefetch-tải-trước-pdf---không-phải-agentic-workflow)
   - [5a. Retrieve Context](#5a-retrieve-context)
   - [5b. Evaluate Context](#5b-evaluate-context)
   - [📊 Scoring Mechanism](#-scoring-mechanism---cách-chấm-điểm-chi-tiết)
   - [⏹️ Điều kiện dừng](#️-điều-kiện-dừng-stopping-conditions-chi-tiết)
   - [5c. Direct Article Fetch](#5c-direct-article-fetch)
   - [5d. Refine Keywords](#5d-refine-keywords)
6. [STEP 3: Response Generation](#6-step-3-response-generation)
7. [STEP 4: Self-Reflection](#7-step-4-self-reflection)
   - [📊 Final Confidence Calculation](#-final-confidence-calculation)
8. [Final Output](#8-final-output)
9. [Các Case Studies](#9-các-case-studies)

---

## 1. TỔNG QUAN PIPELINE

### 🎯 Mục đích tổng thể
Hệ thống Agentic Query được thiết kế để trả lời câu hỏi pháp luật Việt Nam một cách **chính xác**, **có trích dẫn nguồn**, và **tự kiểm tra** câu trả lời.

### 📊 Sơ đồ tổng quan

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                           USER QUESTION                                      │
│                "Tuổi nghỉ hưu của người lao động là bao nhiêu?"             │
└─────────────────────────────────────────────────────────────────────────────┘
                                      │
                                      ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│  STEP 0+1: PLANNING + ROUTING (QueryPlanner)                                │
│  ┌───────────────────────────────────────────────────────────────────────┐  │
│  │ is_legal_question?                                                    │  │
│  │   ├── NO  → Return non_legal_response directly (1 LLM call)          │  │
│  │   └── YES → Extract keywords + Choose strategy                        │  │
│  └───────────────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────────────┘
                                      │
                          (only if is_legal = true)
                                      ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│  STEP 2: REASONING LOOP (max 2 iterations)                                  │
│  ┌───────────────────────────────────────────────────────────────────────┐  │
│  │  [RETRIEVE] → [EVALUATE] → [DECIDE]                                   │  │
│  │       │            │           │                                      │  │
│  │       │            │      is_sufficient?                              │  │
│  │       │            │        ├── NO → [DIRECT FETCH] + [REFINE]       │  │
│  │       │            │        │              └──────── loop back ──┘   │  │
│  │       │            │        └── YES → proceed                         │  │
│  └───────────────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────────────┘
                                      │
                                      ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│  STEP 3: RESPONSE GENERATION (CitationResponseGenerator)                    │
│  ┌───────────────────────────────────────────────────────────────────────┐  │
│  │  Context + Question → Gemini (with thinking) → Answer + Citations     │  │
│  └───────────────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────────────┘
                                      │
                                      ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│  STEP 4: SELF-REFLECTION (Optional - SelfReflector)                         │
│  ┌───────────────────────────────────────────────────────────────────────┐  │
│  │  Answer + Citations → Verify claims → Detect hallucinations           │  │
│  └───────────────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────────────┘
                                      │
                                      ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                          FINAL OUTPUT                                        │
│  AgenticQueryResult {                                                        │
│    answer: "Theo Điều 169 BLLĐ 2019 [1], tuổi nghỉ hưu...",                │
│    citations: [{id: "[1]", article: "Điều 169", law: "BLLĐ 2019"}],        │
│    confidence: 0.85,                                                        │
│    thinking: "...",                                                         │
│    reasoning_trace: [...]                                                   │
│  }                                                                          │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 2. 🔗 DATA FLOW - LIÊN KẾT GIỮA CÁC BƯỚC

### 🎯 Mục đích
Section này mô tả chi tiết **output của bước nào là input của bước nào**, giúp hiểu rõ data flow trong pipeline.

### 📊 TỔNG QUAN DATA FLOW

```
┌─────────────────────────────────────────────────────────────────────────────────────────────────┐
│                                    COMPLETE DATA FLOW DIAGRAM                                    │
└─────────────────────────────────────────────────────────────────────────────────────────────────┘

  ┌───────────────┐
  │ USER QUESTION │ ─────────────────────────────────────────────────────────────────────────┐
  │   (string)    │                                                                          │
  └───────┬───────┘                                                                          │
          │                                                                                  │
          ▼                                                                                  │
┌─────────────────────┐                                                                      │
│  STEP 1: PLANNING   │                                                                      │
│  (QueryPlanner)     │                                                                      │
├─────────────────────┤                                                                      │
│ INPUT:              │                                                                      │
│  • question (str)   │                                                                      │
│                     │                                                                      │
│ OUTPUT:             │                                                                      │
│  • QueryPlan {      │                                                                      │
│     is_legal,       │──┐ (if non-legal) ──────────────────────────────────┐               │
│     intent,         │  │                                                  ▼               │
│     complexity,     │  │                                          ┌─────────────┐         │
│     keywords,       │  │                                          │ DIRECT      │         │
│     strategy        │  │                                          │ RESPONSE    │         │
│    }                │  │                                          │ (non_legal_ │         │
└─────────┬───────────┘  │                                          │  response)  │         │
          │              │                                          └──────┬──────┘         │
          │ (if legal)   │                                                 │                │
          ▼              │                                                 │                │
┌─────────────────────┐  │                                                 │                │
│ STEP 2a: RETRIEVE   │  │                                                 │                │
│ (ContextRetriever)  │  │                                                 │                │
├─────────────────────┤  │                                                 │                │
│ INPUT:              │  │                                                 │                │
│  • question ────────│──│─────────────────────────────────────────────────│────────────────┤
│  • keywords ◄───────│──┘ (từ QueryPlan.initial_keywords)                 │                │
│  • strategy ◄───────│──── (từ QueryPlan.retrieval_strategy)              │                │
│                     │                                                    │                │
│ OUTPUT:             │                                                    │                │
│  • AccumulatedCtx { │                                                    │                │
│     entities,       │                                                    │                │
│     relationships,  │                                                    │                │
│     articles        │                                                    │                │
│    }                │                                                    │                │
└─────────┬───────────┘                                                    │                │
          │                                                                │                │
          ▼                                                                │                │
┌─────────────────────┐                                                    │                │
│ STEP 2b: EVALUATE   │                                                    │                │
│ (ContextEvaluator)  │                                                    │                │
├─────────────────────┤                                                    │                │
│ INPUT:              │                                                    │                │
│  • question ────────│────────────────────────────────────────────────────│────────────────┤
│  • context ◄────────│── (từ Step 2a: AccumulatedContext)                 │                │
│  • iteration ◄──────│── (current iteration number)                       │                │
│                     │                                                    │                │
│ OUTPUT:             │                                                    │                │
│  • ContextEval {    │                                                    │                │
│     confidence,     │                                                    │                │
│     is_sufficient,  │──┐                                                 │                │
│     missing_info,   │  │                                                 │                │
│     suggestions,    │  │                                                 │                │
│     direct_article_ │  │                                                 │                │
│       requests      │  │                                                 │                │
│    }                │  │                                                 │                │
└─────────────────────┘  │                                                 │                │
          │              │                                                 │                │
          │              │ (if NOT sufficient AND iteration < max)         │                │
          │              ▼                                                 │                │
          │    ┌─────────────────────┐                                     │                │
          │    │ STEP 2c: DIRECT     │                                     │                │
          │    │ ARTICLE FETCH       │                                     │                │
          │    ├─────────────────────┤                                     │                │
          │    │ INPUT:              │                                     │                │
          │    │  • direct_article_  │◄── (từ ContextEval.direct_article_  │                │
          │    │    requests         │      requests)                      │                │
          │    │                     │                                     │                │
          │    │ OUTPUT:             │                                     │                │
          │    │  • articles[] ──────│──┐                                  │                │
          │    └─────────────────────┘  │                                  │                │
          │              │              │                                  │                │
          │              ▼              │                                  │                │
          │    ┌─────────────────────┐  │                                  │                │
          │    │ STEP 2d: REFINE     │  │                                  │                │
          │    │ KEYWORDS            │  │                                  │                │
          │    ├─────────────────────┤  │                                  │                │
          │    │ INPUT:              │  │                                  │                │
          │    │  • question ────────│──│──────────────────────────────────│────────────────┤
          │    │  • current_keywords │◄─│── (từ previous iteration)        │                │
          │    │  • missing_info ◄───│──│── (từ ContextEval.missing_info)  │                │
          │    │  • suggestions ◄────│──│── (từ ContextEval.suggestions)   │                │
          │    │                     │  │                                  │                │
          │    │ OUTPUT:             │  │                                  │                │
          │    │  • refined_keywords │──│──┐                               │                │
          │    └─────────────────────┘  │  │                               │                │
          │              │              │  │                               │                │
          │              └──────────────│──│── (loop back to RETRIEVE      │                │
          │                             │  │    with new keywords)         │                │
          │                             │  │                               │                │
          │ (if sufficient OR max_iter) │  │                               │                │
          ▼                             │  │                               │                │
┌─────────────────────┐                 │  │                               │                │
│ STEP 3: GENERATE    │                 │  │                               │                │
│ (CitationGenerator) │                 │  │                               │                │
├─────────────────────┤                 │  │                               │                │
│ INPUT:              │                 │  │                               │                │
│  • question ────────│─────────────────│──│───────────────────────────────│────────────────┤
│  • context ◄────────│── (AccumulatedContext từ Reasoning Loop,           │                │
│                     │    bao gồm articles từ Direct Fetch) ◄─────────────┘                │
│                     │                                                                     │
│ OUTPUT:             │                                                                     │
│  • DraftResponse {  │                                                                     │
│     answer_text,    │                                                                     │
│     citations,      │                                                                     │
│     thinking        │                                                                     │
│    }                │                                                                     │
└─────────┬───────────┘                                                                     │
          │                                                                                 │
          ▼                                                                                 │
┌─────────────────────┐                                                                     │
│ STEP 4: REFLECT     │                                                                     │
│ (SelfReflector)     │                                                                     │
├─────────────────────┤                                                                     │
│ INPUT:              │                                                                     │
│  • question ────────│─────────────────────────────────────────────────────────────────────┤
│  • draft ◄──────────│── (DraftResponse từ Step 3)                                         │
│  • context ◄────────│── (AccumulatedContext từ Reasoning Loop)                            │
│                     │                                                                     │
│ OUTPUT:             │                                                                     │
│  • Verification {   │                                                                     │
│     passed,         │                                                                     │
│     hallucinations, │                                                                     │
│     errors,         │                                                                     │
│     refined_answer  │                                                                     │
│    }                │                                                                     │
└─────────┬───────────┘                                                                     │
          │                                                                                 │
          ▼                                                                                 │
┌─────────────────────┐                                                                     │
│ FINAL OUTPUT        │                                                                     │
│ AgenticQueryResult  │                                                                     │
├─────────────────────┤                                                                     │
│ COMPOSED FROM:      │                                                                     │
│  • query ◄──────────│───────────────────────────────────────────────────── (original)    │
│  • answer ◄─────────│── (refined_answer từ Step 4, hoặc answer_text từ Step 3)           │
│  • citations ◄──────│── (từ DraftResponse.citations)                                      │
│  • confidence ◄─────│── (từ ContextEvaluation.confidence * verification_factor)           │
│  • thinking ◄───────│── (từ DraftResponse.thinking)                                       │
│  • trace ◄──────────│── (all ReasoningSteps từ tất cả các steps)                         │
└─────────────────────┘
```

---

### 📋 BẢNG MAPPING INPUT/OUTPUT CHI TIẾT

#### 🔄 Step-by-Step Data Dependencies

| Step | Input | Nguồn | Output | Được sử dụng bởi |
|------|-------|-------|--------|------------------|
| **1. Planning** | `question` | User | `QueryPlan` | Step 2a, 2d, 3, 4 |
| **2a. Retrieve** | `question` | User | `AccumulatedContext` | Step 2b, 3, 4 |
| | `keywords` | Step 1 (`initial_keywords`) hoặc Step 2d (`refined_keywords`) | | |
| | `strategy` | Step 1 (`retrieval_strategy`) | | |
| **2b. Evaluate** | `question` | User | `ContextEvaluation` | Step 2c, 2d, Final |
| | `context` | Step 2a | | |
| | `iteration` | Loop counter | | |
| **2c. Direct Fetch** | `direct_article_requests` | Step 2b | `articles[]` | Merge vào Step 2a context |
| **2d. Refine** | `question` | User | `refined_keywords` | Step 2a (next iteration) |
| | `current_keywords` | Step 1 hoặc Step 2d (previous) | | |
| | `missing_info` | Step 2b | | |
| | `suggestions` | Step 2b | | |
| **3. Generate** | `question` | User | `DraftResponse` | Step 4, Final |
| | `context` | Step 2a (accumulated) | | |
| **4. Reflect** | `question` | User | `VerificationResult` | Final |
| | `draft` | Step 3 | | |
| | `context` | Step 2a (accumulated) | | |
| **Final** | ALL above | All steps | `AgenticQueryResult` | Return to user |

---

### 🔗 CHI TIẾT TỪNG LIÊN KẾT

#### 1️⃣ User Question → Tất cả các Steps

```python
# Question được truyền xuyên suốt pipeline
question = "Tuổi nghỉ hưu của người lao động là bao nhiêu?"

# Step 1: Planning
plan = planner.plan(question)  # ← question

# Step 2a: Retrieve  
context = retriever.retrieve(question, keywords, strategy)  # ← question

# Step 2b: Evaluate
evaluation = evaluator.evaluate(question, context, iteration)  # ← question

# Step 2d: Refine
new_keywords = refiner.refine(question, current_keywords, missing_info)  # ← question

# Step 3: Generate
draft = generator.generate(question, context)  # ← question

# Step 4: Reflect
verification = reflector.reflect(question, draft, context)  # ← question
```

#### 2️⃣ QueryPlan → Reasoning Loop

```python
# Step 1 Output
plan = QueryPlan(
    initial_keywords = {
        "high_level": ["nghỉ hưu", "tuổi lao động"],
        "low_level": ["người lao động", "Bộ luật Lao động"]
    },
    retrieval_strategy = "hybrid",
    ...
)

# Step 2a Input - lần đầu tiên
context = retriever.retrieve_hybrid(
    high_keywords=plan.initial_keywords["high_level"],  # ← từ QueryPlan
    low_keywords=plan.initial_keywords["low_level"],    # ← từ QueryPlan
    strategy=plan.retrieval_strategy                     # ← từ QueryPlan
)
```

#### 3️⃣ AccumulatedContext → Evaluator → Generator

```python
# Step 2a Output
context = AccumulatedContext(
    entities=[...],      # 8 entities
    relationships=[...], # 5 relationships
    articles=[...]       # 3 articles (Điều 169, 170, 171)
)

# Step 2b Input
evaluation = evaluator.evaluate(
    question=question,
    context=context,  # ← AccumulatedContext từ Step 2a
    iteration=1
)

# Step 3 Input (sau khi reasoning loop kết thúc)
draft = generator.generate(
    question=question,
    context=context   # ← AccumulatedContext đã được merge từ tất cả iterations
)
```

#### 4️⃣ ContextEvaluation → Direct Fetch + Refine

```python
# Step 2b Output
evaluation = ContextEvaluation(
    confidence_score=0.45,
    is_sufficient=False,
    missing_info=["Thiếu Điều 169 về tuổi nghỉ hưu cụ thể"],  # ← Step 2d sẽ dùng
    suggestions=["Tìm thêm về tuổi nghỉ hưu nam/nữ"],         # ← Step 2d sẽ dùng
    direct_article_requests=[                                   # ← Step 2c sẽ dùng
        {"article_number": "169", "law_name": "Bộ luật Lao động 2019"}
    ]
)

# Step 2c Input
direct_articles = fetch_direct_articles(
    requests=evaluation.direct_article_requests  # ← từ ContextEvaluation
)

# Step 2d Input
refined_keywords = refiner.refine(
    question=question,
    current_keywords=current_keywords,
    missing_info=evaluation.missing_info,   # ← từ ContextEvaluation
    suggestions=evaluation.suggestions       # ← từ ContextEvaluation
)
```

#### 5️⃣ Refined Keywords → Next Iteration Retrieve

```python
# Step 2d Output (Iteration 1)
refined_keywords = {
    "high_level": ["nghỉ hưu", "tuổi lao động", "bảo hiểm xã hội"],  # thêm "bảo hiểm xã hội"
    "low_level": ["người lao động", "Điều 169", "tuổi nghỉ hưu nam", "tuổi nghỉ hưu nữ"]
}

# Step 2a Input (Iteration 2)
context_iter2 = retriever.retrieve_hybrid(
    high_keywords=refined_keywords["high_level"],  # ← từ Step 2d iteration 1
    low_keywords=refined_keywords["low_level"]     # ← từ Step 2d iteration 1
)

# Merge với context cũ
accumulated_context.merge(context_iter2)
```

#### 6️⃣ DraftResponse → Self-Reflection → Final

```python
# Step 3 Output
draft = DraftResponse(
    answer_text="Theo Điều 169 BLLĐ 2019 [1], tuổi nghỉ hưu...",
    citations=[
        Citation(id="[1]", article_number="Điều 169", law_name="BLLĐ 2019", ...)
    ],
    thinking="Phân tích: câu hỏi về tuổi nghỉ hưu..."
)

# Step 4 Input
verification = reflector.reflect(
    question=question,
    draft=draft,      # ← DraftResponse từ Step 3
    context=context   # ← AccumulatedContext từ Reasoning Loop
)

# Final Output Composition
final_result = AgenticQueryResult(
    query=question,                                      # ← Original question
    answer=verification.refined_answer or draft.answer_text,  # ← Step 4 hoặc Step 3
    citations=draft.citations,                           # ← Step 3
    confidence=evaluation.confidence_score * (0.8 if not verification.passed else 1.0),
    thinking=draft.thinking,                             # ← Step 3
    reasoning_trace=all_steps                            # ← Tất cả ReasoningSteps
)
```

---

### 🔄 ITERATION DATA FLOW

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                           ITERATION 1                                        │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│  plan.initial_keywords ──► RETRIEVE ──► context_1                          │
│                                              │                              │
│  question + context_1 ───► EVALUATE ──► evaluation_1                       │
│                                              │                              │
│                              confidence=0.45 (< 0.7) → CONTINUE            │
│                                              │                              │
│  evaluation_1.direct_requests ──► DIRECT_FETCH ──► articles_direct         │
│                                                          │                  │
│  context_1.merge(articles_direct)                        │                  │
│                                              ◄───────────┘                  │
│                                                                             │
│  question + keywords + evaluation_1.missing_info ──► REFINE               │
│                                                          │                  │
│                              refined_keywords ◄──────────┘                  │
│                                    │                                        │
└────────────────────────────────────│────────────────────────────────────────┘
                                     │
                                     ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                           ITERATION 2                                        │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│  refined_keywords ──────► RETRIEVE ──► context_2                           │
│                                              │                              │
│  context_1.merge(context_2) = accumulated_context                          │
│                                              │                              │
│  question + accumulated ──► EVALUATE ──► evaluation_2                      │
│                                              │                              │
│                              confidence=0.82 (>= 0.7) → SUFFICIENT         │
│                                              │                              │
└──────────────────────────────────────────────│──────────────────────────────┘
                                               │
                                               ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                          PROCEEED TO GENERATION                              │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│  question + accumulated_context ──────────────► GENERATE                   │
│                                                      │                      │
│                                        draft_response ◄──────────────┘      │
│                                                                             │
│  question + draft_response + accumulated ──────► REFLECT                   │
│                                                      │                      │
│                                          verification ◄──────────────┘      │
│                                                                             │
│  COMPOSE FINAL ◄── question + draft + verification + confidence            │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 3. STEP 0: NON-LEGAL ROUTING

### 🎯 Mục đích
Phát hiện và xử lý nhanh các câu hỏi **KHÔNG liên quan đến pháp luật** (chào hỏi, toán học, kiến thức chung...) để tiết kiệm resources và giảm latency.

### 📥 Input
```python
question: str  # Câu hỏi của user
# Ví dụ: "Xin chào", "1+1=?", "Thủ đô Việt Nam ở đâu?"
```

### 📤 Output (nếu là non-legal)
```python
{
    "is_legal_question": False,
    "non_legal_category": "greeting",  # greeting | general_knowledge | math | chitchat | personal | coding | other
    "non_legal_response": "Xin chào! Tôi là trợ lý pháp luật Việt Nam. Tôi có thể giúp bạn tra cứu các quy định pháp luật như Bộ luật Lao động, Luật Dân sự, Luật Doanh nghiệp... Bạn cần tìm hiểu về vấn đề gì?"
}
```

### 📝 Prompt sử dụng (trong QUERY_ANALYSIS_PROMPT)

```
## BƯỚC 1: Phân loại câu hỏi (is_legal_question)

### CÂU HỎI PHÁP LUẬT (is_legal_question = true):
- Hỏi về luật, điều khoản, nghị định, thông tư
- Hỏi về quyền, nghĩa vụ, trách nhiệm pháp lý
- Hỏi về thủ tục pháp lý, quy trình hành chính
- Hỏi về chế tài, xử phạt, hình phạt
- Hỏi về hợp đồng, lao động, hôn nhân, dân sự, hình sự

### CÂU HỎI KHÔNG LIÊN QUAN PHÁP LUẬT (is_legal_question = false):
- **greeting**: Chào hỏi - "Hello", "Hi", "Xin chào"
- **general_knowledge**: Kiến thức chung - "Thủ đô Việt Nam là gì?"
- **math**: Toán học - "1+1=?", "Tính 5*6"
- **chitchat**: Tán gẫu - "Hôm nay bạn thế nào?"
- **personal**: Cá nhân về AI - "Bạn là ai?"
- **coding**: Lập trình - "Viết code Python"
```

### 🔄 Các trường hợp

| Câu hỏi | is_legal | Category | Response |
|---------|----------|----------|----------|
| "Xin chào" | ❌ false | greeting | "Xin chào! Tôi là trợ lý pháp luật..." |
| "1 + 1 = ?" | ❌ false | math | "1 + 1 = 2. Nếu bạn cần hỗ trợ về pháp luật..." |
| "Bạn là ai?" | ❌ false | personal | "Tôi là AI trợ lý pháp luật Việt Nam..." |
| "Tuổi nghỉ hưu?" | ✅ true | - | → Tiếp tục pipeline |
| "Quy định về thai sản?" | ✅ true | - | → Tiếp tục pipeline |

### ⚡ Lợi ích
- **1 LLM call** thay vì full pipeline (5-6 calls)
- **Latency ~1s** thay vì ~15-30s
- **Tiết kiệm tokens** và cost

---

## 4. STEP 1: QUERY PLANNING

### 🎯 Mục đích
Phân tích câu hỏi pháp luật để:
1. Xác định **intent** (ý định): hỏi sự kiện, quy trình, so sánh...
2. Đánh giá **complexity** (độ phức tạp)
3. Trích xuất **keywords** để tìm kiếm
4. Chọn **retrieval strategy** phù hợp

### 📥 Input
```python
question: str  # Câu hỏi pháp luật của user
# Ví dụ: "Quyền đơn phương chấm dứt hợp đồng lao động của người lao động?"
```

### 📤 Output
```python
QueryPlan {
    original_query: "Quyền đơn phương chấm dứt hợp đồng lao động của người lao động?",
    
    is_legal_question: True,
    
    intent: "procedural",  # factual | procedural | comparative | definitional | conditional | multi_part
    
    complexity: "moderate",  # simple | moderate | complex
    
    retrieval_strategy: "hybrid",  # entity_focused | relationship_focused | hybrid | article_direct
    
    initial_keywords: {
        "high_level": ["quyền lao động", "chấm dứt hợp đồng", "đơn phương"],
        "low_level": ["người lao động", "hợp đồng lao động", "Bộ luật Lao động"]
    },
    
    sub_questions: [  # Nếu complex
        "Người lao động có quyền đơn phương chấm dứt HĐLĐ khi nào?",
        "Thời hạn báo trước khi đơn phương chấm dứt HĐLĐ?"
    ],
    
    reasoning: "Câu hỏi về quyền đơn phương chấm dứt HĐLĐ cần tìm Điều 35, 36 BLLĐ 2019"
}
```

### 📝 Prompt đầy đủ (QUERY_ANALYSIS_PROMPT)

```
Bạn là Query Analyzer chuyên nghiệp cho hệ thống tra cứu pháp luật Việt Nam.

## Nhiệm vụ QUAN TRỌNG NHẤT
**BƯỚC 1**: Xác định câu hỏi có LIÊN QUAN ĐẾN PHÁP LUẬT hay không.
**BƯỚC 2**: Nếu liên quan pháp luật → phân tích chi tiết. Nếu KHÔNG → phân loại và dừng.

## Câu hỏi cần phân tích
{question}

## BƯỚC 2: Nếu is_legal_question = true, phân tích chi tiết

### Intent (Ý định của câu hỏi pháp luật)
- **factual**: Hỏi về sự kiện, con số, thông tin cụ thể (VD: "Tuổi nghỉ hưu là bao nhiêu?")
- **procedural**: Hỏi về quy trình, thủ tục, các bước (VD: "Thủ tục đăng ký kết hôn?")
- **comparative**: So sánh giữa các đối tượng (VD: "So sánh quyền của A và B")
- **definitional**: Hỏi định nghĩa, khái niệm (VD: "Thế nào là hợp đồng lao động?")
- **conditional**: Hỏi điều kiện, trường hợp (VD: "Khi nào được nghỉ việc không cần báo trước?")
- **multi_part**: Câu hỏi nhiều phần (VD: "Quyền và nghĩa vụ của người lao động?")

### Complexity (Độ phức tạp)
- **simple**: 1 khái niệm, 1-2 điều luật, trả lời trực tiếp
- **moderate**: 2-3 khái niệm, 2-4 điều luật, cần tổng hợp
- **complex**: Nhiều khái niệm, nhiều điều luật, cần reasoning

### Retrieval Strategy
- **entity_focused**: Khi câu hỏi về entity cụ thể (người, tổ chức, văn bản)
- **relationship_focused**: Khi câu hỏi về mối quan hệ, quy trình
- **hybrid**: Khi cần cả entity và relationship
- **article_direct**: Khi có thể tìm trực tiếp điều luật

### Keywords
- **high_level**: Khái niệm trừu tượng, chủ đề lớn (VD: "lao động", "hôn nhân")
- **low_level**: Thực thể cụ thể, từ khóa chi tiết (VD: "người lao động", "hợp đồng lao động")

## Output Format (JSON)
{
  "is_legal_question": true,
  "intent": "factual|procedural|comparative|definitional|conditional|multi_part",
  "complexity": "simple|moderate|complex",
  "sub_questions": ["câu hỏi con nếu complex"],
  "retrieval_strategy": "entity_focused|relationship_focused|hybrid|article_direct",
  "keywords": {
    "high_level": ["khái niệm 1", "khái niệm 2"],
    "low_level": ["thực thể 1", "thực thể 2"]
  },
  "reasoning": "Giải thích ngắn gọn"
}
```

### 🔄 Các trường hợp Intent

| Intent | Ví dụ câu hỏi | Đặc điểm |
|--------|--------------|----------|
| `factual` | "Tuổi nghỉ hưu là bao nhiêu?" | Hỏi con số, sự kiện cụ thể |
| `procedural` | "Thủ tục đăng ký kết hôn gồm những bước nào?" | Hỏi quy trình, các bước |
| `comparative` | "So sánh HĐLĐ xác định và không xác định thời hạn?" | So sánh 2+ đối tượng |
| `definitional` | "Hợp đồng lao động là gì?" | Hỏi định nghĩa |
| `conditional` | "Khi nào được đơn phương chấm dứt HĐLĐ không cần báo trước?" | Hỏi điều kiện |
| `multi_part` | "Quyền và nghĩa vụ của người lao động?" | Nhiều phần riêng biệt |

### 🔄 Các trường hợp Complexity

| Complexity | Đặc điểm | Số điều luật cần | Số iterations |
|------------|----------|-----------------|---------------|
| `simple` | 1 khái niệm đơn giản | 1-2 | 1 |
| `moderate` | 2-3 khái niệm liên quan | 2-4 | 1-2 |
| `complex` | Nhiều khái niệm, cần reasoning | 4+ | 2 |

---

### 🔧 CHI TIẾT TỪNG BƯỚC TRONG PLANNING

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                      PLANNING PROCESS (QueryPlanner)                         │
└─────────────────────────────────────────────────────────────────────────────┘

Question: "Tuổi nghỉ hưu của người lao động là bao nhiêu?"
                            │
                            ▼
    ┌───────────────────────────────────────────────────────────────┐
    │  BƯỚC 1-1: BUILD PROMPT                                       │
    │  - Format QUERY_ANALYSIS_PROMPT với question                 │
    │  - Prompt hướng dẫn LLM phân loại + trích xuất keywords      │
    └───────────────────────────────────────────────────────────────┘
                            │
                            ▼
    ┌───────────────────────────────────────────────────────────────┐
    │  BƯỚC 1-2: LLM CALL (Gemini)                                  │
    │  - model.generate_content(prompt)                            │
    │  - temperature = 0.2 (low cho deterministic)                 │
    │  - max_output_tokens = 4096                                   │
    └───────────────────────────────────────────────────────────────┘
                            │
                            ▼
    ┌───────────────────────────────────────────────────────────────┐
    │  BƯỚC 1-3: PARSE JSON RESPONSE                                │
    │  - Strip markdown code blocks (```json...```)                │
    │  - json.loads() với error handling                          │
    │  - Auto-fix truncated JSON (fix missing brackets)           │
    └───────────────────────────────────────────────────────────────┘
                            │
                            ▼
    ┌───────────────────────────────────────────────────────────────┐
    │  BƯỚC 1-4: ROUTING DECISION                                   │
    │  - Nếu is_legal_question = false → Return non_legal_response │
    │  - Nếu is_legal_question = true → Continue to Reasoning Loop │
    └───────────────────────────────────────────────────────────────┘
                            │
                            ▼
    ┌───────────────────────────────────────────────────────────────┐
    │  BƯỚC 1-5: CONVERT TO QueryPlan OBJECT                        │
    │  - Map JSON fields → QueryPlan dataclass                     │
    │  - Validate keywords, strategy                               │
    │  - Set defaults if fields missing                            │
    └───────────────────────────────────────────────────────────────┘
                            │
                            ▼
                      QueryPlan object
```

---

#### BƯỚC 1-1: Build Prompt

```python
# File: planner.py - QueryPlanner.plan()

def plan(self, question: str) -> QueryPlan:
    """Analyze question and create query plan."""
    
    # Build prompt từ QUERY_ANALYSIS_PROMPT template
    prompt = QUERY_ANALYSIS_PROMPT.format(question=question)
    
    # Prompt hướng dẫn LLM:
    # - BƯỚC 1: Xác định is_legal_question (true/false)
    # - BƯỚC 2: Nếu true → phân tích intent, complexity, keywords
    # - BƯỚC 3: Nếu false → xác định non_legal_category + response
```

#### BƯỚC 1-2: LLM Call

```python
# File: planner.py - QueryPlanner.plan()

try:
    # Gọi Gemini API với low temperature cho deterministic output
    response = self.model.generate_content(
        prompt,
        generation_config=genai.types.GenerationConfig(
            temperature=0.2,        # Low for consistency
            max_output_tokens=4096,
        )
    )
    response_text = response.text.strip()
    
except Exception as e:
    logger.error(f"Planning failed: {e}")
    return self._fallback_plan(question)  # Fallback nếu LLM fail
```

#### BƯỚC 1-3: Parse JSON Response

```python
# File: planner.py - QueryPlanner._parse_json_response()

def _parse_json_response(self, response_text: str) -> dict:
    """Parse JSON with markdown cleanup and truncation fix."""
    
    text = response_text
    
    # Step 1: Remove markdown code blocks
    if "```json" in text:
        text = text.split("```json")[1].split("```")[0]
    elif "```" in text:
        text = text.split("```")[1].split("```")[0]
    
    text = text.strip()
    
    # Step 2: Try direct parse
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    
    # Step 3: Find JSON object pattern
    json_match = re.search(r'\{[\s\S]*\}', text)
    if json_match:
        try:
            return json.loads(json_match.group())
        except json.JSONDecodeError:
            pass
    
    # Step 4: Auto-fix truncated JSON (do LLM output bị cắt)
    fixed_text = self._fix_truncated_json(text)
    if fixed_text:
        try:
            return json.loads(fixed_text)
        except:
            pass
    
    raise ValueError("Could not parse JSON response")

def _fix_truncated_json(self, text: str) -> str:
    """Fix truncated JSON by adding missing brackets."""
    
    # Count open/close brackets
    open_braces = text.count('{')
    close_braces = text.count('}')
    open_brackets = text.count('[')
    close_brackets = text.count(']')
    
    # Add missing closing brackets
    if open_brackets > close_brackets:
        text += ']' * (open_brackets - close_brackets)
    if open_braces > close_braces:
        text += '}' * (open_braces - close_braces)
    
    return text
```

#### BƯỚC 1-4: Routing Decision

```python
# File: planner.py - QueryPlanner._dict_to_plan()

def _dict_to_plan(self, plan_dict: dict, question: str) -> QueryPlan:
    """Convert parsed dict to QueryPlan with routing logic."""
    
    is_legal = plan_dict.get('is_legal_question', True)
    
    # ⭐ ROUTING: Non-legal question → Return early
    if not is_legal:
        logger.info(f"Non-legal question detected: {plan_dict.get('non_legal_category')}")
        
        return QueryPlan(
            original_query=question,
            is_legal_question=False,
            non_legal_category=plan_dict.get('non_legal_category', 'other'),
            non_legal_response=plan_dict.get('non_legal_response', 
                'Tôi là trợ lý pháp luật Việt Nam. Hãy hỏi tôi về pháp luật!'),
            # Empty fields for non-legal
            intent=None,
            complexity=None,
            retrieval_strategy=None,
            initial_keywords={"high_level": [], "low_level": []},
            ...
        )
    
    # Legal question → Full analysis
    return QueryPlan(
        original_query=question,
        is_legal_question=True,
        intent=plan_dict.get('intent', 'factual'),
        complexity=plan_dict.get('complexity', 'moderate'),
        retrieval_strategy=RetrievalStrategy(
            plan_dict.get('retrieval_strategy', 'hybrid')
        ),
        initial_keywords={
            "high_level": plan_dict.get('keywords', {}).get('high_level', []),
            "low_level": plan_dict.get('keywords', {}).get('low_level', [])
        },
        sub_questions=plan_dict.get('sub_questions', []),
        reasoning=plan_dict.get('reasoning', '')
    )
```

#### BƯỚC 1-5: Fallback Plan (khi LLM fail)

```python
# File: planner.py - QueryPlanner._fallback_plan()

def _fallback_plan(self, question: str) -> QueryPlan:
    """Create fallback plan when LLM fails."""
    
    # Simple keyword extraction without LLM
    keywords = self._extract_keywords_simple(question)
    
    return QueryPlan(
        original_query=question,
        is_legal_question=True,  # Assume legal by default
        intent="factual",
        complexity="moderate",
        retrieval_strategy=RetrievalStrategy.HYBRID,
        initial_keywords=keywords,
        sub_questions=[],
        reasoning="Fallback plan - LLM analysis failed"
    )

def _extract_keywords_simple(self, question: str) -> dict:
    """Extract keywords without LLM using simple rules."""
    
    # Remove stop words
    stop_words = {'là', 'gì', 'như', 'thế', 'nào', 'bao', 'nhiêu', 'của', 'và', 'hoặc'}
    
    words = question.replace('?', '').replace('.', '').split()
    keywords = [w for w in words if w.lower() not in stop_words and len(w) > 2]
    
    return {
        "high_level": keywords[:2],  # First 2 as high-level
        "low_level": keywords        # All as low-level
    }
```

---

### 📝 FULL QUERY_ANALYSIS_PROMPT (từ prompts.py)

```python
QUERY_ANALYSIS_PROMPT = """Bạn là Query Analyzer chuyên nghiệp cho hệ thống tra cứu pháp luật Việt Nam.

## Nhiệm vụ QUAN TRỌNG NHẤT
**BƯỚC 1**: Xác định câu hỏi có LIÊN QUAN ĐẾN PHÁP LUẬT hay không.
**BƯỚC 2**: Nếu liên quan pháp luật → phân tích chi tiết. Nếu KHÔNG → phân loại và trả về response phù hợp.

## Câu hỏi cần phân tích
{question}

## BƯỚC 1: Phân loại câu hỏi (is_legal_question)

### CÂU HỎI PHÁP LUẬT (is_legal_question = true):
- Hỏi về luật, điều khoản, nghị định, thông tư
- Hỏi về quyền, nghĩa vụ, trách nhiệm pháp lý
- Hỏi về thủ tục pháp lý, quy trình hành chính
- Hỏi về chế tài, xử phạt, hình phạt
- Hỏi về hợp đồng, lao động, hôn nhân gia đình, dân sự, hình sự

### CÂU HỎI KHÔNG LIÊN QUAN PHÁP LUẬT (is_legal_question = false):
Nếu là câu hỏi KHÔNG liên quan pháp luật, xác định loại:
- **greeting**: Chào hỏi xã giao - "Hello", "Hi", "Xin chào", "Chào bạn"
- **general_knowledge**: Kiến thức chung - "Thủ đô Việt Nam là gì?", "Ai là tổng thống Mỹ?"
- **math**: Toán học - "1+1=?", "Tính 5*6"
- **chitchat**: Tán gẫu - "Hôm nay bạn thế nào?", "Bạn có khỏe không?"
- **personal**: Hỏi về AI/bạn - "Bạn là ai?", "Bạn làm được gì?"
- **coding**: Lập trình - "Viết code Python", "Debug lỗi này"
- **other**: Khác - không thuộc các loại trên

Khi is_legal_question = false, bạn PHẢI:
1. Xác định non_legal_category
2. Viết non_legal_response thân thiện, ngắn gọn, và gợi ý người dùng hỏi về pháp luật

## Output Format (JSON)

### Nếu là câu hỏi PHÁP LUẬT:
{{
  "is_legal_question": true,
  "intent": "factual|procedural|comparative|definitional|conditional|multi_part",
  "complexity": "simple|moderate|complex",
  "sub_questions": ["câu hỏi con nếu complex"],
  "retrieval_strategy": "entity_focused|relationship_focused|hybrid|article_direct",
  "keywords": {{
    "high_level": ["khái niệm 1", "khái niệm 2"],
    "low_level": ["thực thể 1", "thực thể 2"]
  }},
  "reasoning": "Giải thích ngắn gọn"
}}

### Nếu KHÔNG phải câu hỏi pháp luật:
{{
  "is_legal_question": false,
  "non_legal_category": "greeting|general_knowledge|math|chitchat|personal|coding|other",
  "non_legal_response": "Câu trả lời thân thiện + gợi ý hỏi về pháp luật"
}}
"""
```

---

### 🔄 NON-LEGAL ROUTING EXAMPLES

| Câu hỏi | Category | Response từ LLM |
|---------|----------|-----------------|
| "Xin chào" | greeting | "Xin chào! Tôi là trợ lý pháp luật Việt Nam. Tôi có thể giúp bạn tra cứu các quy định pháp luật về lao động, dân sự, hình sự, doanh nghiệp... Bạn cần tìm hiểu vấn đề gì?" |
| "1 + 1 = ?" | math | "1 + 1 = 2. Nếu bạn cần hỗ trợ về các quy định pháp luật, hãy hỏi tôi!" |
| "Bạn là ai?" | personal | "Tôi là AI trợ lý pháp luật Việt Nam, được phát triển để giúp tra cứu và giải đáp các câu hỏi về pháp luật. Bạn có câu hỏi gì về luật không?" |
| "Viết code Python" | coding | "Tôi chuyên về tư vấn pháp luật Việt Nam, không hỗ trợ lập trình. Nếu bạn cần tìm hiểu về quy định pháp luật, hãy hỏi tôi!" |

---

### ⚡ PERFORMANCE NOTES

| Metric | Giá trị |
|--------|---------|
| Latency (non-legal) | ~1-2 giây (chỉ 1 LLM call) |
| Latency (legal) | ~2-3 giây (1 LLM call) |
| Tokens consumed | ~500-800 tokens |
| Success rate | ~98% parse JSON thành công |

---

## 5. STEP 2: REASONING LOOP

### 🎯 Mục đích tổng thể
Vòng lặp để **tìm kiếm → đánh giá → bổ sung** context cho đến khi đủ thông tin để trả lời.

### ⚙️ Tham số
```python
max_iterations: int = 2       # Số lần lặp tối đa
confidence_threshold: float = 0.7  # Ngưỡng confidence để dừng
```

---

### 🔁 CHI TIẾT TỪNG ITERATION - GIẢI THÍCH BẰNG LỜI

#### 📖 Giới thiệu

Reasoning Loop là **trung tâm** của hệ thống. Mỗi iteration gồm 5 bước con:

```
┌────────────────────────────────────────────────────────────────────────────────┐
│                     MỘT ITERATION ĐẦY ĐỦ                                       │
│                                                                                │
│   ① RETRIEVE    →   ② EVALUATE   →   ③ DECISION   →   ④ DIRECT FETCH         │
│   (Tìm kiếm)        (Đánh giá)       (Quyết định)     (Lấy trực tiếp)         │
│       │                 │                │                  │                  │
│       │                 │                │                  │                  │
│       │                 │                ▼                  │                  │
│       │                 │         ┌────────────┐            │                  │
│       │                 │         │ SUFFICIENT?│            │                  │
│       │                 │         └─────┬──────┘            │                  │
│       │                 │               │                   │                  │
│       │                 │    YES───────►│◄───────NO         │                  │
│       │                 │               │       │           │                  │
│       │                 │               ▼       ▼           │                  │
│       │                 │          [DỪNG]   ⑤ REFINE       │                  │
│       │                 │                   (Tinh chỉnh)    │                  │
│       │                 │                       │           │                  │
│       │                 │                       └───────────┘                  │
│       │                 │                             │                        │
│       └─────────────────┴─────────────────────────────┴────── Loop back ───────┤
│                                                                                │
└────────────────────────────────────────────────────────────────────────────────┘
```

---

#### 🗣️ GIẢI THÍCH BẰNG LỜI CHO TỪNG BƯỚC

##### ① RETRIEVE - Bước Tìm Kiếm

**Mô tả bằng lời:**
> "Lấy keywords từ Planning (hoặc từ Refine ở iteration trước), hệ thống đi tìm trong cơ sở dữ liệu để lấy ra:
> - Các thực thể pháp lý liên quan (người lao động, tuổi nghỉ hưu, v.v.)
> - Các mối quan hệ giữa chúng (người lao động CÓ QUYỀN nghỉ hưu)
> - Nội dung các điều luật thực tế (Điều 169, 170, v.v.)"

**Điều kiện thực thi:**
| Điều kiện | Giá trị | Hành động |
|-----------|---------|-----------|
| `iteration == 1` | TRUE | Dùng `initial_keywords` từ QueryPlan |
| `iteration > 1` | TRUE | Dùng `refined_keywords` từ Refine step trước |
| `strategy == "hybrid"` | TRUE | Kết hợp cả entity và relationship search |
| `strategy == "entity_focused"` | TRUE | Chỉ tập trung tìm entities |

**Ví dụ cụ thể:**
```
Iteration 1:
├── Keywords: ["nghỉ hưu", "tuổi lao động", "người lao động"]
├── Strategy: hybrid
└── Kết quả:
    ├── Entities: 5 (người lao động, tuổi nghỉ hưu, BLLĐ 2019, ...)
    ├── Relationships: 3 (CO_QUYEN, THUOC_VE, ...)
    └── Articles: 2 (Điều 3, Điều 5 - nhưng chưa phải điều chính!)
```

---

##### ② EVALUATE - Bước Đánh Giá

**Mô tả bằng lời:**
> "Sau khi có context, hệ thống tự hỏi: 'Context này có đủ để trả lời câu hỏi chưa?'
> Hệ thống sẽ đánh giá 3 tiêu chí:
> - **Entity coverage**: Có đủ thực thể liên quan không?
> - **Article coverage**: Có điều luật nào trả lời TRỰC TIẾP câu hỏi không?
> - **Relationship coverage**: Có mối quan hệ logic giải thích không?
> 
> Nếu score < 0.7, hệ thống sẽ liệt kê cái còn thiếu (`missing_info`) và gợi ý tìm thêm gì (`suggestions`)."

**Logic đánh giá chi tiết:**

| Tiêu chí | Khi nào đạt điểm CAO (0.8-1.0) | Khi nào điểm THẤP (0-0.3) |
|----------|-------------------------------|---------------------------|
| `entity_coverage` | Có tất cả entities trong câu hỏi | Không có entity nào liên quan |
| `article_coverage` | Có điều luật trả lời **trực tiếp** | Chỉ có điều luật gián tiếp hoặc không có |
| `relationship_coverage` | Có relationships giải thích logic | Không có relationships |

**Công thức confidence:**
```
confidence = LLM_overall_assessment()

Trong đó LLM sẽ nhìn:
- Câu hỏi hỏi gì?
- Context có gì?
- Có trả lời được không?
→ Output: 0.0 - 1.0
```

**Outputs quan trọng từ Evaluate:**
```python
{
    "confidence_score": 0.45,           # Điểm tổng
    "is_sufficient": False,             # False vì < 0.7
    "missing_info": [                   # CÁI CÒN THIẾU
        "Thiếu điều luật quy định cụ thể tuổi nghỉ hưu (62 tuổi nam, 60 tuổi nữ)"
    ],
    "suggestions": [                    # GỢI Ý TÌM THÊM
        "Tìm Điều 169 Bộ luật Lao động 2019 về tuổi nghỉ hưu"
    ],
    "direct_article_requests": [        # YÊU CẦU LẤY TRỰC TIẾP
        {"article_number": "169", "law_name": "Bộ luật Lao động 2019"}
    ]
}
```

---

##### ③ DECISION - Bước Quyết Định

**Mô tả bằng lời:**
> "Dựa trên kết quả đánh giá, hệ thống quyết định một trong 3 đường:
> 
> **Đường 1 - SUFFICIENT**: Context đủ tốt rồi → Dừng lại, sang bước Generation
> 
> **Đường 2 - CONTINUE**: Context chưa đủ nhưng còn cơ hội → Lấy thêm (Direct Fetch) + Tinh chỉnh keywords (Refine) → Iteration tiếp theo
> 
> **Đường 3 - MAX_REACHED**: Đã chạy hết số iterations cho phép → Đành sang Generation với context hiện có"

**Bảng quyết định:**

| confidence | iteration | Decision | Hành động tiếp theo |
|------------|-----------|----------|---------------------|
| ≥ 0.7 | bất kỳ | `SUFFICIENT` | → Step 3: Generation |
| < 0.7 | < max (2) | `CONTINUE` | → Direct Fetch → Refine → Iteration +1 |
| < 0.7 | = max (2) | `MAX_REACHED` | → Step 3: Generation (với warning) |
| = 0.0 | = max (2) | `NO_CONTEXT` | → Generation với "Không tìm thấy thông tin" |

**Flowchart quyết định:**
```
         evaluation.confidence
                  │
                  ▼
            ┌───────────┐
            │  >= 0.7?  │
            └─────┬─────┘
                  │
        YES───────┴───────NO
          │               │
          ▼               ▼
    ┌──────────┐    ┌───────────┐
    │SUFFICIENT│    │iteration  │
    │→ DỪNG   │    │  < max?   │
    └──────────┘    └─────┬─────┘
                          │
              YES─────────┴─────────NO
                │                   │
                ▼                   ▼
          ┌──────────┐        ┌──────────┐
          │CONTINUE  │        │MAX_REACH │
          │→ Loop    │        │→ DỪNG    │
          └──────────┘        └──────────┘
```

---

##### ④ DIRECT FETCH - Lấy Điều Luật Trực Tiếp

**Mô tả bằng lời:**
> "Nếu trong bước Evaluate, hệ thống phát hiện cần một điều luật CỤ THỂ (ví dụ: 'Điều 169'), 
> thay vì đợi iteration sau tìm lại, hệ thống sẽ TRỰC TIẾP load điều luật đó từ file JSON.
> 
> Đây là 'shortcut' để tiết kiệm thời gian và đảm bảo lấy đúng điều luật quan trọng."

**Điều kiện kích hoạt:**
| Điều kiện | Giải thích |
|-----------|------------|
| `direct_article_requests` không rỗng | Evaluator đã chỉ ra cần điều luật nào |
| `article_number` hợp lệ | Số điều tồn tại trong hệ thống |
| `law_name` match được | Tên luật khớp với dữ liệu |

**Ví dụ:**
```
Input từ Evaluate:
  direct_article_requests: [
    {"article_number": "169", "law_name": "Bộ luật Lao động 2019"},
    {"article_number": "170", "law_name": "Bộ luật Lao động 2019"}
  ]

↓ Direct Fetch ↓

Output:
  articles: [
    {
      "article_number": "Điều 169",
      "article_title": "Tuổi nghỉ hưu",
      "content": "1. Người lao động bảo đảm điều kiện về thời gian đóng BHXH...",
      "law_name": "Bộ luật Lao động 2019"
    },
    {
      "article_number": "Điều 170",
      "article_title": "Nghỉ hưu ở tuổi thấp hơn",
      "content": "...",
      "law_name": "Bộ luật Lao động 2019"
    }
  ]

→ Merge vào accumulated_context.articles
```

**Khi KHÔNG kích hoạt:**
- Evaluator không chỉ ra điều luật cụ thể nào
- Đã đạt confidence >= 0.7 (không cần fetch thêm)

---

##### ⑤ REFINE - Tinh Chỉnh Keywords

**Mô tả bằng lời:**
> "Nếu decision là CONTINUE, hệ thống cần tinh chỉnh keywords để iteration sau tìm tốt hơn.
> 
> Dựa trên `missing_info` (cái còn thiếu) và `suggestions` (gợi ý từ Evaluator), 
> hệ thống tạo ra keywords mới, cụ thể hơn, để lần tìm kiếm sau hiệu quả hơn.
> 
> Ví dụ: Nếu thiếu thông tin về 'tuổi nghỉ hưu nam', hệ thống sẽ thêm keyword cụ thể đó."

**Điều kiện kích hoạt:**
| Điều kiện | Kết quả |
|-----------|---------|
| `decision == "CONTINUE"` | ✅ Chạy Refine |
| `decision == "SUFFICIENT"` | ❌ Không cần Refine |
| `decision == "MAX_REACHED"` | ❌ Không còn iteration nào để dùng |

**Quá trình Refine:**
```
Input:
├── current_keywords: ["nghỉ hưu", "tuổi lao động"]
├── missing_info: ["Thiếu quy định cụ thể tuổi nghỉ hưu nam/nữ"]
└── suggestions: ["Tìm Điều 169 BLLĐ 2019"]

↓ LLM Analysis ↓

Output:
└── refined_keywords: {
      "high_level": ["nghỉ hưu", "tuổi lao động", "bảo hiểm xã hội"],
      "low_level": ["Điều 169", "tuổi nghỉ hưu nam", "tuổi nghỉ hưu nữ", "62 tuổi", "60 tuổi"]
    }

→ Keywords này được dùng cho iteration tiếp theo
```

---

#### 📊 VÍ DỤ HOÀN CHỈNH 2 ITERATIONS

**Câu hỏi:** "Tuổi nghỉ hưu của người lao động là bao nhiêu?"

```
╔══════════════════════════════════════════════════════════════════════════════╗
║                              ITERATION 1                                      ║
╠══════════════════════════════════════════════════════════════════════════════╣
║                                                                              ║
║  ① RETRIEVE                                                                  ║
║  ├── Keywords: ["nghỉ hưu", "tuổi lao động", "người lao động"]              ║
║  ├── Strategy: hybrid                                                        ║
║  └── Result:                                                                 ║
║      ├── Entities: 5 (người lao động, tuổi nghỉ hưu, nghỉ hưu sớm...)       ║
║      ├── Relationships: 3                                                    ║
║      └── Articles: 2 (Điều 3 định nghĩa, Điều 5 nguyên tắc)                 ║
║                    ⚠ CHƯA CÓ ĐIỀU 169 - điều quy định tuổi cụ thể!         ║
║                                                                              ║
║  ② EVALUATE                                                                  ║
║  ├── entity_coverage: 0.7 (khá tốt)                                         ║
║  ├── article_coverage: 0.2 (thấp! không có điều luật trả lời trực tiếp)    ║
║  ├── relationship_coverage: 0.5                                              ║
║  ├── confidence_score: 0.45                                                  ║
║  ├── is_sufficient: FALSE                                                    ║
║  ├── missing_info: ["Thiếu điều luật quy định tuổi nghỉ hưu cụ thể"]       ║
║  ├── suggestions: ["Tìm Điều 169 BLLĐ 2019"]                                ║
║  └── direct_article_requests: [{article: "169", law: "BLLĐ 2019"}]          ║
║                                                                              ║
║  ③ DECISION                                                                  ║
║  ├── confidence: 0.45 < 0.7 → NOT SUFFICIENT                                ║
║  ├── iteration: 1 < max(2) → CAN CONTINUE                                   ║
║  └── Decision: CONTINUE ✓                                                   ║
║                                                                              ║
║  ④ DIRECT FETCH                                                              ║
║  ├── Requests: [{"article": "169", "law": "BLLĐ 2019"}]                     ║
║  └── Fetched: Điều 169 - Tuổi nghỉ hưu (full content!)                      ║
║      → Merge vào accumulated_context                                         ║
║                                                                              ║
║  ⑤ REFINE                                                                    ║
║  ├── Current keywords: ["nghỉ hưu", "tuổi lao động", "người lao động"]      ║
║  ├── Missing info: ["Thiếu tuổi cụ thể nam/nữ"]                             ║
║  └── Refined keywords:                                                       ║
║      ├── high_level: ["nghỉ hưu", "tuổi lao động", "bảo hiểm xã hội"]      ║
║      └── low_level: ["Điều 169", "tuổi nam", "tuổi nữ", "62 tuổi"]         ║
║                                                                              ║
║  → LOOP BACK to iteration 2 với refined keywords                            ║
║                                                                              ║
╚══════════════════════════════════════════════════════════════════════════════╝
                                    │
                                    ▼
╔══════════════════════════════════════════════════════════════════════════════╗
║                              ITERATION 2                                      ║
╠══════════════════════════════════════════════════════════════════════════════╣
║                                                                              ║
║  ① RETRIEVE                                                                  ║
║  ├── Keywords: ["bảo hiểm xã hội", "Điều 169", "tuổi nam", "tuổi nữ"...]   ║
║  ├── Strategy: hybrid                                                        ║
║  └── Result:                                                                 ║
║      ├── Entities: +3 (thêm về BHXH, lộ trình tăng tuổi...)                 ║
║      ├── Relationships: +2                                                   ║
║      └── Articles: +1 (Điều 170 - nghỉ hưu sớm)                             ║
║                                                                              ║
║  Accumulated (tổng hợp từ 2 iterations):                                     ║
║      ├── Entities: 8                                                         ║
║      ├── Relationships: 5                                                    ║
║      └── Articles: 4 (Điều 3, 5, 169, 170) ✓ ĐÃ CÓ ĐIỀU 169!               ║
║                                                                              ║
║  ② EVALUATE                                                                  ║
║  ├── entity_coverage: 0.85 (tốt)                                            ║
║  ├── article_coverage: 0.90 (cao! có Điều 169 trả lời trực tiếp)           ║
║  ├── relationship_coverage: 0.7                                              ║
║  ├── confidence_score: 0.85                                                  ║
║  ├── is_sufficient: TRUE ✓                                                  ║
║  └── evaluation_reasoning: "Có đủ điều luật trả lời câu hỏi về tuổi"       ║
║                                                                              ║
║  ③ DECISION                                                                  ║
║  ├── confidence: 0.85 >= 0.7 → SUFFICIENT                                   ║
║  └── Decision: STOP - PROCEED TO GENERATION ✓                               ║
║                                                                              ║
║  ④ DIRECT FETCH: [SKIPPED - không cần]                                       ║
║                                                                              ║
║  ⑤ REFINE: [SKIPPED - không cần]                                            ║
║                                                                              ║
║  → EXIT LOOP, PROCEED TO STEP 3: GENERATION                                 ║
║                                                                              ║
╚══════════════════════════════════════════════════════════════════════════════╝
```

---

#### ❓ CÁC CÂU HỎI THƯỜNG GẶP

**Q1: Tại sao cần EVALUATE? Sao không cứ tìm hết rồi generate?**

> A: EVALUATE giúp hệ thống **tự biết khi nào đủ thông tin**. Nếu cứ tìm hết 2 iterations mỗi lần, sẽ:
> - Tốn thời gian với câu hỏi đơn giản (chỉ cần 1 iteration)
> - Có thể thêm quá nhiều thông tin không liên quan (noise)

**Q2: DIRECT FETCH khác gì với RETRIEVE?**

| | RETRIEVE | DIRECT FETCH |
|--|----------|--------------|
| **Cách tìm** | Semantic search (keyword → entity → article) | Trực tiếp load bằng số điều |
| **Khi nào dùng** | Mỗi iteration, tìm broad | Khi đã biết chính xác cần điều nào |
| **Accuracy** | Có thể miss điều quan trọng | 100% chính xác (nếu tồn tại) |
| **Speed** | Chậm hơn (nhiều bước) | Nhanh (1 bước) |

**Q3: Nếu max_iterations=2 mà vẫn chưa đủ thông tin thì sao?**

> A: Hệ thống vẫn tiếp tục sang Generation, nhưng:
> - Confidence score sẽ thấp hơn
> - Câu trả lời có thể không đầy đủ
> - User sẽ thấy warning hoặc confidence thấp trong response

**Q4: REFINE có phải lúc nào cũng tạo keywords tốt hơn không?**

> A: Không phải lúc nào cũng vậy. Có thể:
> - **Tốt hơn**: Nếu missing_info rõ ràng → keywords cụ thể hơn
> - **Không khác**: Nếu đã optimal rồi → giữ nguyên
> - **Xấu hơn (hiếm)**: Nếu refine sai hướng → iteration sau có thể kém hơn

---

#### 📚 GIẢI THÍCH CÁC KHÁI NIỆM QUAN TRỌNG

##### 0️⃣ `is_sufficient` (Đã đủ thông tin chưa?)

**Định nghĩa:**
> `is_sufficient` là **cờ boolean** (True/False) cho biết context hiện có đã **đủ để trả lời câu hỏi** chưa. Đây là kết quả quan trọng nhất của bước EVALUATE.

**Công thức xác định:**
```python
is_sufficient = (confidence_score >= confidence_threshold)
# Trong đó:
#   - confidence_score: Điểm đánh giá từ LLM (0.0 - 1.0)
#   - confidence_threshold: Ngưỡng mặc định = 0.7
```

**Ý nghĩa:**
| Giá trị | Điều kiện | Hành động tiếp theo |
|---------|-----------|---------------------|
| `is_sufficient = True` | confidence ≥ 0.7 | **DỪNG** reasoning loop, sang bước Generation |
| `is_sufficient = False` | confidence < 0.7 | **TIẾP TỤC** lấy thêm context (Direct Fetch + Refine) |

**Ví dụ trong code:**
```python
# Sau bước Evaluate
evaluation = ContextEvaluation(
    confidence_score=0.45,      # Điểm thấp hơn ngưỡng
    is_sufficient=False,        # ← KHÔNG đủ thông tin
    missing_info=[...],
    suggestions=[...],
    direct_article_requests=[...]
)

# Logic quyết định
if evaluation.is_sufficient:
    # DỪNG - Context đủ tốt
    proceed_to_generation()
else:
    if iteration < max_iterations:
        # TIẾP TỤC - Cần thêm context
        do_direct_fetch()
        refine_keywords()
        goto_next_iteration()
    else:
        # DỪNG - Đã hết số lần cho phép
        proceed_to_generation_with_warning()
```

**Các trường hợp thường gặp:**
```
Câu hỏi đơn giản + context đầy đủ ngay lần đầu:
  → confidence = 0.85 → is_sufficient = True → Iteration 1 dừng ✓

Câu hỏi phức tạp + context thiếu lần đầu:
  → confidence = 0.45 → is_sufficient = False → Continue
  → (Direct Fetch + Refine)
  → Iteration 2: confidence = 0.82 → is_sufficient = True → Dừng ✓

Câu hỏi mơ hồ + không tìm được context tốt:
  → Iteration 1: confidence = 0.3 → False → Continue
  → Iteration 2: confidence = 0.4 → False → MAX_REACHED
  → Proceed với warning
```

---

##### 1️⃣ `missing_info` (Thông tin còn thiếu)

**Định nghĩa:**
> `missing_info` là danh sách các thông tin mà hệ thống **nhận ra còn thiếu** để trả lời câu hỏi. Được tạo bởi bước EVALUATE dựa trên việc so sánh **câu hỏi** với **context đã có**.

**Đặc điểm:**
| Thuộc tính | Giá trị |
|------------|---------|
| **Kiểu dữ liệu** | `List[str]` - danh sách các chuỗi mô tả |
| **Output từ** | Step 2b (EVALUATE) |
| **Được dùng bởi** | Step 2d (REFINE) để tạo keywords mới |
| **Ngôn ngữ** | Tiếng Việt, mô tả cụ thể |

**Ví dụ cụ thể:**
```python
# Câu hỏi: "Tuổi nghỉ hưu của người lao động là bao nhiêu?"
# Context có: entities về "người lao động", "nghỉ hưu"
# Context thiếu: Điều luật quy định con số cụ thể

missing_info = [
    "Thiếu điều luật quy định tuổi nghỉ hưu cụ thể (số tuổi nam, nữ)",
    "Thiếu thông tin về lộ trình tăng tuổi nghỉ hưu theo năm",
    "Thiếu quy định về nghỉ hưu sớm"
]
```

**Cách Evaluator xác định missing_info:**
```
┌─────────────────────────────────────────────────────────────────┐
│                   LOGIC XÁC ĐỊNH MISSING_INFO                    │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│   Câu hỏi: "Tuổi nghỉ hưu là bao nhiêu?"                       │
│       │                                                         │
│       ▼                                                         │
│   Cần gì để trả lời?                                           │
│   ├── Con số cụ thể (tuổi nam, nữ)                             │
│   ├── Căn cứ pháp lý (điều luật nào)                           │
│   └── Điều kiện áp dụng                                         │
│       │                                                         │
│       ▼                                                         │
│   Context có gì?                                                │
│   ├── ✅ Entity "người lao động" - có                          │
│   ├── ✅ Entity "nghỉ hưu" - có                                 │
│   └── ❌ Article quy định tuổi - KHÔNG CÓ                       │
│       │                                                         │
│       ▼                                                         │
│   missing_info = ["Thiếu điều luật quy định tuổi cụ thể"]      │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

---

##### 2️⃣ `suggestions` (Gợi ý tìm kiếm)

**Định nghĩa:**
> `suggestions` là danh sách các **gợi ý cụ thể** để tìm thêm thông tin. Khác với `missing_info` (mô tả cái thiếu), `suggestions` chỉ ra **cách tìm** hoặc **tìm ở đâu**.

**So sánh với missing_info:**
| | `missing_info` | `suggestions` |
|--|----------------|---------------|
| **Trả lời câu hỏi** | "Cái gì còn thiếu?" | "Tìm cái đó ở đâu/như thế nào?" |
| **Tính chất** | Mô tả vấn đề | Đề xuất giải pháp |
| **Ví dụ** | "Thiếu tuổi nghỉ hưu cụ thể" | "Tìm Điều 169 BLLĐ 2019" |
| **Dùng để** | Hiểu context gaps | Tạo keywords mới |

**Ví dụ cụ thể:**
```python
# Cùng câu hỏi về tuổi nghỉ hưu

missing_info = [
    "Thiếu điều luật quy định tuổi nghỉ hưu cụ thể"
]

suggestions = [
    "Tìm Điều 169 Bộ luật Lao động 2019 về tuổi nghỉ hưu",
    "Tìm thêm keyword: tuổi nghỉ hưu nam, tuổi nghỉ hưu nữ, 62 tuổi, 60 tuổi",
    "Có thể tham khảo Chương XI BLLĐ 2019 về người lao động cao tuổi"
]
```

**Nguồn gốc suggestions:**
- **Từ LLM reasoning**: Evaluator (LLM) suy luận và gợi ý
- **Từ entity hints**: Nếu entity có reference đến điều luật khác
- **Từ relationship hints**: Nếu relationship chỉ đến điều luật liên quan

---

##### 3️⃣ `direct_article_requests` (Yêu cầu lấy điều luật trực tiếp)

**Định nghĩa:**
> `direct_article_requests` là danh sách các điều luật **CỤ THỂ** mà Evaluator xác định cần lấy. Khác với suggestions (gợi ý chung), đây là **yêu cầu chính xác** với số điều và tên luật.

**Cấu trúc:**
```python
direct_article_requests = [
    {
        "article_number": "169",        # Số điều (bắt buộc)
        "law_name": "Bộ luật Lao động 2019",  # Tên luật (bắt buộc)
        "reason": "Quy định trực tiếp về tuổi nghỉ hưu"  # Lý do (optional)
    },
    {
        "article_number": "170",
        "law_name": "Bộ luật Lao động 2019",
        "reason": "Quy định về nghỉ hưu sớm - bổ sung"
    }
]
```

**So sánh 3 khái niệm:**
```
┌───────────────────────────────────────────────────────────────────────────────┐
│                        SO SÁNH 3 KHÁI NIỆM                                    │
├───────────────────────────────────────────────────────────────────────────────┤
│                                                                               │
│  missing_info          suggestions              direct_article_requests       │
│  (Cái thiếu)           (Gợi ý tìm)             (Yêu cầu cụ thể)              │
│       │                     │                         │                       │
│       ▼                     ▼                         ▼                       │
│  "Thiếu tuổi cụ      "Tìm BLLĐ 2019           [{article: "169",              │
│   thể nam/nữ"         Chương XI"                law: "BLLĐ 2019"}]           │
│       │                     │                         │                       │
│       └─────────────────────┴─────────────────────────┤                       │
│                             │                         │                       │
│                             ▼                         ▼                       │
│                      [STEP 2d: REFINE]        [STEP 2c: DIRECT FETCH]        │
│                      Tạo keywords mới         Load trực tiếp điều luật        │
│                                                                               │
└───────────────────────────────────────────────────────────────────────────────┘
```

---

##### 4️⃣ PDF Prefetch (Tải trước PDF) - KHÔNG PHẢI AGENTIC WORKFLOW

**⚠️ Lưu ý:** PDF Prefetch là **feature riêng về UI/UX**, không phải phần của agentic query workflow.

**Định nghĩa:**
> PDF Prefetch là service chạy **background** để **load trước** nội dung PDF của các citations trong khi response đang được generate. Mục đích: khi user click vào citation, PDF hiển thị **ngay lập tức** (không phải chờ).

**Vị trí trong hệ thống:**
```
┌─────────────────────────────────────────────────────────────────────────────┐
│                      PDF PREFETCH - KHÔNG THUỘC AGENTIC WORKFLOW             │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│   AGENTIC WORKFLOW                           PDF PREFETCH SERVICE           │
│   ┌──────────────┐                          ┌──────────────────────┐        │
│   │ Planning     │                          │                      │        │
│   │ Reasoning    │                          │  Chạy SONG SONG      │        │
│   │ Generation   │ ──── citations ────────► │  với Response        │        │
│   │ Reflection   │                          │                      │        │
│   └──────┬───────┘                          │  Load PDF từ         │        │
│          │                                  │  Landing AI          │        │
│          ▼                                  │                      │        │
│   ┌──────────────┐                          │  Cache kết quả       │        │
│   │ Response     │                          └──────────┬───────────┘        │
│   │ (streaming)  │                                     │                    │
│   └──────────────┘                                     │                    │
│          │                                             │                    │
│          └─────────────────────────┬─────────────────┘                    │
│                                    ▼                                        │
│                            ┌───────────────┐                                │
│                            │ User clicks   │                                │
│                            │ citation [1]  │                                │
│                            └───────┬───────┘                                │
│                                    │                                        │
│                                    ▼                                        │
│                            ┌───────────────┐                                │
│                            │ PDF hiện      │                                │
│                            │ NGAY LẬP TỨC  │ ← Đã được prefetch!           │
│                            │ (từ cache)    │                                │
│                            └───────────────┘                                │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

**Cách hoạt động:**
1. Khi response đang stream về frontend
2. Citations được gửi qua SSE (Server-Sent Events)
3. Backend bắt đầu prefetch PDF cho mỗi citation
4. Kết quả được cache với LRU (Least Recently Used)
5. Khi user click → lấy từ cache (instant) hoặc fetch mới (nếu chưa có)

**Các trạng thái prefetch:**
| Status | Ý nghĩa | Icon UI |
|--------|---------|---------|
| `pending` | Đang load | ⏳ Loading spinner |
| `ready` | Đã cache xong | ✅ Có thể click |
| `error` | Lỗi khi load | ❌ Sẽ retry khi click |
| `not_started` | Chưa bắt đầu | ⚪ |

---

### 5a. RETRIEVE CONTEXT

#### 🎯 Mục đích
Truy vấn **Neo4j Knowledge Graph** để lấy:
- **Entities**: Các thực thể pháp lý liên quan (qua LLM entity selection)
- **Relationships**: Mối quan hệ giữa các entities
- **Articles**: Nội dung các điều luật gốc

> **⚠️ LƯU Ý:** ChromaDB vector search **KHÔNG được sử dụng** trong Agentic Query.
> Trong `engine.py:150`, `ContextRetriever` được khởi tạo với `entity_vdb=None`, dẫn đến vector search bị skip.
> Retrieval chỉ dựa vào Neo4j graph queries + LLM entity selection.

#### 📥 Input
```python
keywords: {
    "high_level": ["nghỉ hưu", "tuổi lao động"],
    "low_level": ["người lao động", "Bộ luật Lao động"]
}
retrieval_strategy: "hybrid"  # Từ QueryPlan
```

#### 📤 Output
```python
AccumulatedContext {
    entities: [
        RetrievedEntityWithProvenance {
            id: "entity_123",
            name: "người lao động",
            entity_type: "CHU_THE",
            description: "Người làm việc theo hợp đồng lao động...",
            source_ids: ["Điều 3. Giải thích từ ngữ - Bộ luật Lao động 2019"],
            similarity: 0.95
        },
        # ... more entities
    ],
    
    relationships: [
        {
            "source_entity": "người lao động",
            "target_entity": "tuổi nghỉ hưu",
            "relation_type": "CO_QUYEN",
            "description": "Người lao động có quyền nghỉ hưu khi đủ tuổi"
        },
        # ... more relationships
    ],
    
    articles: [
        RetrievedArticleWithContext {
            id: "article_169",
            article_number: "Điều 169",
            article_title: "Tuổi nghỉ hưu",
            content: "1. Người lao động bảo đảm điều kiện về thời gian...",
            law_name: "Bộ luật Lao động 2019",
            chapter_number: "Chương XI",
            relevance_score: 0.98
        },
        # ... more articles
    ]
}
```

#### 🔧 Chi tiết quy trình Retrieve

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                      RETRIEVE PROCESS (ContextRetriever)                     │
└─────────────────────────────────────────────────────────────────────────────┘

Keywords: ["nghỉ hưu", "tuổi", "người lao động"]
                            │
                            ▼
    ┌───────────────────────────────────────────────────────────────┐
    │  STEP 0: LAW-NAME SHORTCUT ⭐ NEW                             │
    │  - Check keywords against _law_name_to_json_paths            │
    │  - Nếu khớp tên luật → search_articles_by_law_name() trực   │
    │    tiếp, bypass entity selection hoàn toàn                   │
    │  - Score normalization: min(raw_score / 20.0, 0.95)          │
    │  - Merge kết quả shortcut + entity-based results             │
    └───────────────────────────────────────────────────────────────┘
                            │
                            ▼
    ┌───────────────────────────────────────────────────────────────┐
    │  STEP 1: SCORE-BASED PRE-FILTER ENTITIES ⭐ UPDATED           │
    │  - Duyệt 31,000+ entities trong cache                        │
    │  - Score-based matching (không còn boolean):                  │
    │    • name match: +3 điểm                                     │
    │    • source_ids match: +2 điểm                               │
    │    • description match: +1 điểm                              │
    │  - Sort theo tổng score giảm dần                             │
    │  - Filter bỏ: CHUONG, VAN_BAN_GOC (structural entities)     │
    └───────────────────────────────────────────────────────────────┘
                            │
                            ▼
    ┌───────────────────────────────────────────────────────────────┐
    │  STEP 2: LLM ENTITY SELECTION (with Law Grouping) ⭐ UPDATED  │
    │  - Entities grouped by source law: "### Từ văn bản: X"       │
    │  - Gửi grouped entities + question cho Gemini                │
    │  - LLM chọn 15 entities liên quan nhất                       │
    │  - Semantic matching + law context                           │
    └───────────────────────────────────────────────────────────────┘
                            │
                            ▼
    ┌───────────────────────────────────────────────────────────────┐
    │  STEP 3: GET RELATIONSHIPS (Neo4j)                            │
    │  - Query: MATCH (e1)-[r]->(e2) WHERE e1.name IN [entities]   │
    │  - Lấy 1-hop relationships                                   │
    │  - Include: relation_type, description, source_ids           │
    └───────────────────────────────────────────────────────────────┘
                            │
                            ▼
    ┌───────────────────────────────────────────────────────────────┐
    │  STEP 4: LOAD ARTICLE CONTENT                                 │
    │  - Parse source_ids: "Điều 169. Tuổi nghỉ hưu - BLLĐ 2019"  │
    │  - Load full content từ JSON files                           │
    │  - Score normalization: min(raw_score / 20.0, 0.95)          │
    │  - Return top_k_articles (default: 5)                        │
    └───────────────────────────────────────────────────────────────┘
                            │
                            ▼
                    AccumulatedContext
```

#### � CHI TIẾT TỪNG BƯỚC TRONG RETRIEVE

##### BƯỚC 2a-1: Load Entity Cache (Chỉ chạy 1 lần khi khởi động)

```python
# File: context_retriever.py - _load_all_entities()
# Query tất cả entities từ Neo4j, lọc bỏ entities structural

MATCH (n:Entity_legal_vn)
WHERE n.entity_type IS NOT NULL 
  AND n.entity_type <> 'CHUONG'       # Bỏ qua chương
  AND n.entity_type <> 'VAN_BAN_GOC'  # Bỏ qua văn bản gốc
  AND n.entity_type <> 'VAN_BAN_PHAM_LUAT'  # Bỏ qua văn bản phạm luật
RETURN n.id, n.name, n.entity_type, n.description, n.source_ids

# Kết quả: Cache ~31,000 entities
# Mỗi entity có: id, name, name_lower (for matching), entity_type, description, source_ids
```

##### BƯỚC 2a-2: Score-based Pre-filter ⭐ UPDATED (March 2026)

> **Thay đổi:** Trước đây dùng boolean matching (match/không match). Nay dùng **score-based ranking** để entities có tên khớp keyword được ưu tiên cao hơn entities chỉ khớp trong description.

```python
# File: context_retriever.py - _llm_entity_extraction() 
# Keywords từ QueryPlan được dùng để lọc và XẾP HẠNG entities

keywords = ["nghỉ hưu", "tuổi lao động", "người lao động"]
keywords_lower = [k.lower() for k in keywords]

scored_entities = []  # (entity, score) pairs
for entity in all_entities_cache:  # 31,000+ entities
    entity_name_lower = entity['name'].lower()
    entity_desc_lower = (entity.get('description', '') or '').lower()
    source_ids_str = ' '.join(entity.get('source_ids', [])).lower()
    
    # Score-based matching (thay vì boolean)
    score = 0
    for kw in keywords_lower:
        if kw in entity_name_lower:
            score += 3   # ⭐ Name match: ưu tiên cao nhất
        if kw in source_ids_str:
            score += 2   # Source_ids match: ưu tiên vừa
        if kw in entity_desc_lower:
            score += 1   # Description match: ưu tiên thấp
    
    if score > 0:
        scored_entities.append((entity, score))

# Sort theo score giảm dần → entities có name match lên đầu
scored_entities.sort(key=lambda x: x[1], reverse=True)
filtered_entities = [e for e, s in scored_entities]

# Nếu quá ít kết quả (< 50), thêm entities với legal types phổ biến
legal_types = ['QUY_DINH', 'DIEU_KHOAN', 'QUYEN', 'NGHIA_VU', 'CHE_DO', 'THOI_HAN']

# Cap tối đa: 2000 entities để gửi cho LLM
# Kết quả: ~200-2000 filtered entities, ưu tiên entities khớp tên
```

**Ví dụ so sánh cũ vs mới:**
| Entity | Name Match | Source Match | Desc Match | Old (boolean) | New (score) |
|--------|-----------|-------------|------------|--------------|-------------|
| "Cơ sở giáo dục đại học" (từ Luật GDĐH) | ✅ GDĐH | ✅ | ✅ | Included | **Score 6** (top) |
| "Cơ sở giáo dục đại học" (từ QĐ khác) | ✅ | ✗ | ✅ | Included | Score 4 |
| Entity chỉ khớp description | ✗ | ✗ | ✅ | Included | Score 1 (bottom) |

##### BƯỚC 2a-3: LLM Entity Selection (Gemini) ⭐ UPDATED - Law Grouping

> **Thay đổi (March 2026):** Entities giờ được **nhóm theo văn bản gốc** (law grouping) trước khi gửi cho LLM. Giúp LLM phân biệt entities cùng tên nhưng từ các luật khác nhau.

```python
# File: context_retriever.py - _llm_entity_extraction()
# Gửi filtered entities cho Gemini, GROUPED BY LAW

# BƯỚC MỚI: Group entities theo source law
from collections import defaultdict
law_groups = defaultdict(list)
for e in filtered_entities:
    # Trích tên luật từ source_ids: "Điều X. Title - Luật ABC" → "Luật ABC"
    law_name = _extract_law_name(e.get('source_ids', []))
    law_groups[law_name].append(e)

# Format entities GROUPED BY LAW cho LLM
entity_list_parts = []
for law_name, entities in law_groups.items():
    entity_list_parts.append(f"\n### Từ văn bản: {law_name}")
    for e in entities:
        entity_list_parts.append(
            f"- {e['name']} (type: {e['entity_type']}) "
            f"[refs: {', '.join(e['source_ids'][:2])}]"
        )
entity_list_str = "\n".join(entity_list_parts)

# Prompt gửi cho Gemini (với law grouping context):
prompt = f"""
Bạn là một chuyên gia phân tích pháp luật Việt Nam.

Danh sách entities từ hệ thống tri thức pháp luật (nhóm theo văn bản):
{entity_list_str}

Câu hỏi của người dùng: "{query_text}"

Nhiệm vụ: Chọn ra TỐI THIỂU 5 và TỐI ĐA 15 thực thể LIÊN QUAN NHẤT.

Yêu cầu:
- Chỉ chọn entities có liên quan trực tiếp hoặc gián tiếp đến câu hỏi
- ⭐ Khi có nhiều entities CÙNG TÊN từ các văn bản khác nhau, ưu tiên
  entities từ văn bản ĐÚNG CHỦ ĐỀ câu hỏi
- Ưu tiên entities có references (refs) liên quan đến chủ đề câu hỏi
- Ưu tiên entities cụ thể hơn entities chung chung
- Trả về ĐÚNG TÊN thực thể như trong danh sách

Output JSON:
{{ "selected_entities": ["Tên Entity 1", "Tên Entity 2", ...] }}
"""

# Response từ Gemini:
{
  "selected_entities": [
    "tuổi nghỉ hưu",
    "người lao động cao tuổi",
    "nghỉ hưu",
    "bảo hiểm xã hội",
    "lương hưu"
  ]
}

# Map tên entities đã chọn về RetrievedEntity objects
# Kết quả: 5-15 selected entities
```

##### BƯỚC 2a-4: Get Relationships từ Neo4j

```python
# File: context_retriever.py - _get_relationships_for_entities()
# Lấy 1-hop relationships của các entities đã chọn

selected_entity_names = ["tuổi nghỉ hưu", "người lao động cao tuổi", ...]

# Cypher query:
MATCH (s:Entity_legal_vn)-[r]->(t:Entity_legal_vn)
WHERE s.name IN $names OR t.name IN $names
RETURN s.name as source, 
       type(r) as rel_type, 
       t.name as target,
       r.description, 
       r.source_ids
LIMIT 20

# Kết quả:
relationships = [
    {
        "source_entity": "người lao động",
        "target_entity": "tuổi nghỉ hưu",
        "relation_type": "CO_QUYEN",
        "description": "NLĐ có quyền nghỉ hưu khi đủ tuổi",
        "source_ids": ["Điều 169. Tuổi nghỉ hưu - Bộ luật Lao động 2019"]
    },
    ...
]
```

##### BƯỚC 2a-5: Load Article Content từ JSON

```python
# File: context_retriever.py - _get_top_articles_from_entities()

# Step 1: Thu thập article references từ entities' source_ids
article_refs = {}
for entity in selected_entities:
    for source_id in entity.source_ids:
        # source_id format: "Điều 169. Tuổi nghỉ hưu - Bộ luật Lao động 2019"
        article_refs[source_id] = article_refs.get(source_id, 0) + 1

# Step 2: Score by frequency (nhiều entities reference = quan trọng hơn)
sorted_refs = sorted(article_refs.items(), key=lambda x: x[1], reverse=True)

# Step 3: Parse article number và law_name từ source_id
# Example: "Điều 169. Tuổi nghỉ hưu - Bộ luật Lao động 2019"
#   → article_num = "Điều 169"
#   → law_name = "Bộ luật Lao động 2019"

# Step 4: Load full content từ JSON files
# Files location: data/inputs/*.json, data/inputs-append/*.json
article_data = _load_article_content_from_json(
    article_num="169",
    law_name_hint="Bộ luật Lao động 2019",
    article_title_hint="Tuổi nghỉ hưu"
)

# Kết quả:
{
    "article_number": "Điều 169",
    "article_title": "Tuổi nghỉ hưu",
    "law_name": "Bộ luật Lao động 2019",
    "chapter_number": "Chương XI",
    "content": """1. Người lao động bảo đảm điều kiện về thời gian đóng bảo hiểm xã hội 
theo quy định của pháp luật về bảo hiểm xã hội được hưởng lương hưu khi đủ tuổi nghỉ hưu.
2. Tuổi nghỉ hưu của người lao động trong điều kiện lao động bình thường được điều chỉnh 
theo lộ trình cho đến khi đủ 62 tuổi đối với lao động nam vào năm 2028 và đủ 60 tuổi 
đối với lao động nữ vào năm 2035...."""
}

# Return: top_k_articles (default 5) RetrievedArticle với full content
```

#### �📝 Prompt cho LLM Entity Selection (ENTITY_SELECTION_PROMPT)

```
Bạn là Entity Matcher cho hệ thống pháp luật Việt Nam.

## Nhiệm vụ
Chọn các entities liên quan nhất đến câu hỏi từ danh sách entities có sẵn.

## Câu hỏi
{question}

## Danh sách entities có sẵn (top {entity_count}):
{entities_list}

## Hướng dẫn
1. Chọn entities có liên quan TRỰC TIẾP đến câu hỏi
2. Ưu tiên entities có tên/description khớp với keywords trong câu hỏi
3. Chọn tối đa {max_entities} entities
4. Nếu không có entity nào liên quan, trả về danh sách rỗng

## Output Format (JSON)
{
  "selected_entities": ["tên entity 1", "tên entity 2", ...],
  "reasoning": "Giải thích tại sao chọn các entities này"
}
```

#### 🔄 4 Retrieval Strategies ⭐ UPDATED

| Strategy | Khi nào dùng | Flow |
|----------|-------------|------|
| `entity_focused` | Câu hỏi về entity cụ thể | Keywords → Entities → Relationships → Articles |
| `relationship_focused` | Câu hỏi về mối quan hệ, quy trình | Keywords → Relationships → Connected Entities → Articles |
| `hybrid` | Default, kết hợp | Chạy cả 2 strategies, merge & deduplicate |
| `article_direct` | Khi có thể tìm trực tiếp điều luật | ⭐ Keywords → `retrieve_hybrid(all_keywords, all_keywords)` |

> **⭐ NEW (March 2026):** `article_direct` strategy giờ có handler riêng trong `reasoning_loop.py _retrieve()`. Trước đó strategy này bị fall-through sang `hybrid` default do thiếu handler.

---

### 5b. EVALUATE CONTEXT

#### 🎯 Mục đích
Đánh giá xem context đã **đủ để trả lời câu hỏi chưa**:
- Nếu đủ (`confidence >= 0.7`) → Proceed to Generation
- Nếu thiếu → Identify missing info, suggest refinements

#### 📥 Input
```python
question: str  # Câu hỏi gốc
context: AccumulatedContext  # Context từ Retrieve step
iteration: int  # Iteration hiện tại (1, 2, ...)
```

#### 📤 Output
```python
ContextEvaluation {
    confidence_score: 0.45,  # 0.0 - 1.0
    is_sufficient: False,     # True nếu >= threshold (0.7)
    
    # Breakdown scores
    entity_coverage: 0.6,      # Đủ entities không?
    article_coverage: 0.3,     # Đủ điều luật không?
    relationship_coverage: 0.5, # Đủ relationships không?
    
    # Cần gì thêm?
    missing_info: [
        "Thiếu điều luật quy định cụ thể về tuổi nghỉ hưu nam/nữ",
        "Thiếu quy định về điều kiện nghỉ hưu sớm"
    ],
    
    # Gợi ý cho iteration tiếp theo
    suggestions: [
        "Tìm Điều 169 Bộ luật Lao động 2019",
        "Tìm thêm về tuổi nghỉ hưu nữ"
    ],
    
    # 🌟 QUAN TRỌNG: Yêu cầu lấy điều luật cụ thể
    direct_article_requests: [
        {
            "article_number": "169",
            "law_name": "Bộ luật Lao động 2019",
            "reason": "Quy định chi tiết về tuổi nghỉ hưu"
        }
    ],
    
    evaluation_reasoning: "Context có entities liên quan nhưng thiếu điều luật trực tiếp quy định tuổi nghỉ hưu cụ thể"
}
```

---

#### 🔧 CHI TIẾT TỪNG BƯỚC TRONG EVALUATE

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                      EVALUATE PROCESS (ContextEvaluator)                     │
└─────────────────────────────────────────────────────────────────────────────┘

AccumulatedContext { entities: 8, relationships: 5, articles: 2 }
                            │
                            ▼
    ┌───────────────────────────────────────────────────────────────┐
    │  BƯỚC 2b-1: FORMAT CONTEXT FOR PROMPT                         │
    │  - format_entities_for_prompt(entities) → entities_text      │
    │  - format_relationships_for_prompt(rels) → rels_text         │
    │  - format_articles_for_prompt(articles) → articles_text      │
    └───────────────────────────────────────────────────────────────┘
                            │
                            ▼
    ┌───────────────────────────────────────────────────────────────┐
    │  BƯỚC 2b-2: BUILD EVALUATION PROMPT                           │
    │  - CONTEXT_EVALUATION_PROMPT.format(...)                     │
    │  - Include: question, entities, relationships, articles      │
    │  - Hướng dẫn LLM đánh giá 3 coverage scores                  │
    └───────────────────────────────────────────────────────────────┘
                            │
                            ▼
    ┌───────────────────────────────────────────────────────────────┐
    │  BƯỚC 2b-3: LLM CALL (Gemini)                                 │
    │  - model.generate_content(prompt)                            │
    │  - temperature = 0.2 (low cho consistent scoring)            │
    │  - max_output_tokens = 4096                                   │
    └───────────────────────────────────────────────────────────────┘
                            │
                            ▼
    ┌───────────────────────────────────────────────────────────────┐
    │  BƯỚC 2b-4: PARSE JSON RESPONSE                               │
    │  - _parse_json_response() với auto-fix truncation           │
    │  - Extract: confidence_score, coverages, missing_info        │
    │  - Extract: suggestions, direct_article_requests             │
    └───────────────────────────────────────────────────────────────┘
                            │
                            ▼
    ┌───────────────────────────────────────────────────────────────┐
    │  BƯỚC 2b-5: CONVERT TO ContextEvaluation OBJECT               │
    │  - _dict_to_evaluation(parsed_dict)                          │
    │  - is_sufficient = confidence >= threshold (0.7)             │
    │  - Create ReasoningStep for trace                            │
    └───────────────────────────────────────────────────────────────┘
                            │
                            ▼
                    ContextEvaluation object
```

---

##### BƯỚC 2b-1: Format Context for Prompt

```python
# File: prompts.py - Helper functions

def format_entities_for_prompt(entities: list, max_items: int = 20) -> str:
    """Format entities list cho prompt"""
    if not entities:
        return "(Không có entities)"
    
    lines = []
    for i, e in enumerate(entities[:max_items]):
        if isinstance(e, dict):
            name = e.get('name', 'N/A')
            etype = e.get('entity_type', 'N/A')
            desc = e.get('description', '')[:100]
        else:
            name = getattr(e, 'name', 'N/A')
            etype = getattr(e, 'entity_type', 'N/A')
            desc = getattr(e, 'description', '')[:100]
        
        lines.append(f"{i+1}. [{etype}] {name}")
        if desc:
            lines.append(f"   └─ {desc}...")
    
    if len(entities) > max_items:
        lines.append(f"... và {len(entities) - max_items} entities khác")
    
    return "\n".join(lines)


def format_articles_for_prompt(articles: list, max_items: int = 10) -> str:
    """Format articles list cho prompt"""
    if not articles:
        return "(Không có điều luật)"
    
    lines = []
    for i, a in enumerate(articles[:max_items]):
        num = getattr(a, 'article_number', 'N/A')
        title = getattr(a, 'article_title', '')
        law = getattr(a, 'law_name', 'N/A')
        content = getattr(a, 'content', '')[:300]
        
        lines.append(f"\n### [{i+1}] {num}. {title}")
        lines.append(f"**Văn bản:** {law}")
        lines.append(f"**Nội dung:**\n{content}...")
    
    return "\n".join(lines)


def format_relationships_for_prompt(relationships: list, max_items: int = 15) -> str:
    """Format relationships list cho prompt"""
    if not relationships:
        return "(Không có relationships)"
    
    lines = []
    for i, r in enumerate(relationships[:max_items]):
        source = r.get('source_entity', 'N/A')
        target = r.get('target_entity', 'N/A')
        rel_type = r.get('relation_type', 'N/A')
        desc = r.get('description', '')[:80]
        
        lines.append(f"{i+1}. {source} ──[{rel_type}]──▶ {target}")
        if desc:
            lines.append(f"   └─ {desc}")
    
    return "\n".join(lines)
```

##### BƯỚC 2b-2: Build Evaluation Prompt

```python
# File: context_evaluator.py - ContextEvaluator.evaluate()

def evaluate(self, question: str, context: AccumulatedContext, iteration: int):
    """Evaluate context sufficiency."""
    
    # Format context for prompt
    entities_text = format_entities_for_prompt(
        [e.to_dict() for e in context.entities]
    )
    relationships_text = format_relationships_for_prompt(
        context.relationships
    )
    articles_text = format_articles_for_prompt(context.articles)
    
    # Build prompt từ template
    prompt = CONTEXT_EVALUATION_PROMPT.format(
        question=question,
        entity_count=len(context.entities),
        entities_text=entities_text,
        relationship_count=len(context.relationships),
        relationships_text=relationships_text,
        article_count=len(context.articles),
        articles_text=articles_text
    )
```

##### BƯỚC 2b-3: LLM Call ⭐ UPDATED - Graceful Fallback

> **Thay đổi (March 2026):** Trước đây `evaluate()` throw `RuntimeError` khi LLM fail, làm crash toàn bộ pipeline. Nay dùng **graceful fallback** với `_fallback_evaluation()` + `_fallback_step()`.

```python
# File: context_evaluator.py - ContextEvaluator.evaluate()

try:
    # Gọi Gemini API
    response = self.model.generate_content(
        prompt,
        generation_config=genai.types.GenerationConfig(
            temperature=0.2,        # Low for consistent evaluation
            max_output_tokens=4096,
        )
    )
    response_text = response.text.strip()
    
except Exception as e:
    logger.error(f"Evaluation failed: {e}")
    # ⭐ Graceful fallback (không còn raise RuntimeError)
    return self._fallback_evaluation(context), self._fallback_step(str(e))
    # _fallback_evaluation() dùng heuristic: entity_count/5, article_count/3, rel_count/5
    # _fallback_step() tạo ReasoningStep với error info cho trace
```

##### BƯỚC 2b-4: Parse JSON Response

```python
# File: context_evaluator.py - ContextEvaluator._parse_json_response()

def _parse_json_response(self, response_text: str) -> dict:
    """Parse JSON với auto-fix cho truncated responses."""
    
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
        
        # Try to fix truncated JSON (add missing brackets)
        json_match = re.search(r'\{[\s\S]*', text)
        if json_match:
            partial_json = json_match.group()
            open_braces = partial_json.count('{') - partial_json.count('}')
            open_brackets = partial_json.count('[') - partial_json.count(']')
            
            fixed_json = partial_json
            fixed_json = re.sub(r',\s*$', '', fixed_json)  # Remove trailing comma
            fixed_json += ']' * open_brackets
            fixed_json += '}' * open_braces
            
            try:
                return json.loads(fixed_json)
            except json.JSONDecodeError:
                pass
        
        raise ValueError(f"Could not parse JSON: {text[:200]}")
```

##### BƯỚC 2b-5: Convert to ContextEvaluation ⭐ UPDATED - Hard Cap

> **Thay đổi (March 2026):** Thêm **MAX_DIRECT_REQUESTS = 10** hard-cap để ngăn LLM tạo quá nhiều direct_article_requests (bug 241 điều luật).

```python
# File: context_evaluator.py - ContextEvaluator._dict_to_evaluation()

MAX_DIRECT_REQUESTS = 10  # ⭐ Hard cap - ngăn LLM dump

def _dict_to_evaluation(self, eval_dict: dict) -> ContextEvaluation:
    """Convert parsed dict to ContextEvaluation object."""
    
    confidence = float(eval_dict.get('confidence_score', 0.5))
    
    # Parse direct_article_requests (QUAN TRỌNG cho Direct Fetch)
    direct_requests = eval_dict.get('direct_article_requests', [])
    if not isinstance(direct_requests, list):
        direct_requests = []
    
    # ⭐ HARD CAP: Giới hạn số lượng direct_article_requests
    if len(direct_requests) > MAX_DIRECT_REQUESTS:
        logger.warning(
            f"⚠️ direct_article_requests quá nhiều: {len(direct_requests)} "
            f"→ truncate còn {MAX_DIRECT_REQUESTS}"
        )
        direct_requests = direct_requests[:MAX_DIRECT_REQUESTS]
    
    return ContextEvaluation(
        confidence_score=confidence,
        is_sufficient=(confidence >= self.confidence_threshold),  # 0.7
        missing_info=eval_dict.get('missing_info', []),
        suggestions=eval_dict.get('suggestions', []),
        direct_article_requests=direct_requests,  # ← Dùng cho Direct Fetch, max 10
        evaluation_reasoning=eval_dict.get('evaluation_reasoning', ''),
        entity_coverage=float(eval_dict.get('entity_coverage', 0.5)),
        article_coverage=float(eval_dict.get('article_coverage', 0.5)),
        relationship_coverage=float(eval_dict.get('relationship_coverage', 0.5))
    )
```

##### Fallback Evaluation (khi LLM fail)

```python
# File: context_evaluator.py - ContextEvaluator._fallback_evaluation()

def _fallback_evaluation(self, context: AccumulatedContext) -> ContextEvaluation:
    """Fallback evaluation based on simple heuristics."""
    
    # Simple scoring based on counts
    entity_score = min(len(context.entities) / 5, 1.0)     # 5 entities = 1.0
    article_score = min(len(context.articles) / 3, 1.0)    # 3 articles = 1.0
    rel_score = min(len(context.relationships) / 5, 1.0)   # 5 relationships = 1.0
    
    # Article weighted higher (x2)
    confidence = (entity_score + article_score * 2 + rel_score) / 4
    
    missing = []
    if len(context.entities) < 2:
        missing.append("Cần thêm entities liên quan")
    if len(context.articles) < 1:
        missing.append("Cần tìm điều luật cụ thể")
    
    return ContextEvaluation(
        confidence_score=confidence,
        is_sufficient=(confidence >= self.confidence_threshold),
        missing_info=missing,
        suggestions=["Mở rộng tìm kiếm entities", "Tìm điều luật liên quan"],
        evaluation_reasoning="Fallback evaluation based on counts",
        entity_coverage=entity_score,
        article_coverage=article_score,
        relationship_coverage=rel_score
    )
```

##### Quick Evaluate (không dùng LLM)

```python
# File: context_evaluator.py - ContextEvaluator.quick_evaluate()

def quick_evaluate(self, context: AccumulatedContext) -> bool:
    """Quick evaluation without LLM call - for fast iteration checks."""
    
    # Basic heuristics - all 3 conditions must be met
    has_entities = len(context.entities) >= 2
    has_articles = len(context.articles) >= 1
    has_article_content = any(
        len(a.content) > 100 for a in context.articles
    )
    
    return has_entities and has_articles and has_article_content
```

---

#### 📝 Prompt đầy đủ (CONTEXT_EVALUATION_PROMPT)

```
Bạn là Context Evaluator cho hệ thống pháp luật Việt Nam.

## Nhiệm vụ
Đánh giá xem context đã đủ để trả lời câu hỏi chưa.

## Câu hỏi gốc
{question}

## Context hiện có

### Entities đã tìm thấy ({entity_count}):
{entities_text}

### Relationships đã tìm thấy ({relationship_count}):
{relationships_text}

### Điều luật đã tìm thấy ({article_count}):
{articles_text}

## Tiêu chí đánh giá

### 1. Entity Coverage (0-1)
- Có đủ entities liên quan đến câu hỏi không?
- Các entities có đúng loại không?

### 2. Article Coverage (0-1)
- Có điều luật nào trực tiếp trả lời câu hỏi không?
- Nội dung điều luật có đầy đủ không?

### 3. Relationship Coverage (0-1)
- Có mối quan hệ giải thích logic không?

### 4. Overall Confidence (0-1)
- >= 0.8: Đủ để trả lời
- < 0.8: Cần thêm context

## Output Format (JSON)
{
  "confidence_score": 0.0-1.0,
  "is_sufficient": true/false,
  "entity_coverage": 0.0-1.0,
  "article_coverage": 0.0-1.0,
  "relationship_coverage": 0.0-1.0,
  "missing_info": ["thông tin còn thiếu 1", "thông tin còn thiếu 2"],
  "suggestions": ["gợi ý tìm thêm 1", "gợi ý tìm thêm 2"],
  "direct_article_requests": [
    {"article_number": "36", "law_name": "Bộ luật Lao động 2019", "reason": "Quy định về..."}
  ],
  "evaluation_reasoning": "Giải thích đánh giá"
}

## Lưu ý
- Đánh giá nghiêm ngặt - chỉ is_sufficient = true khi thực sự đủ thông tin
- **QUAN TRỌNG**: Khi phát hiện cần điều luật cụ thể, PHẢI liệt kê trong "direct_article_requests"
- ⭐ **direct_article_requests TỐI ĐA 10 điều luật** (hard cap trong code và prompt)
- ⭐ **TUYỆT ĐỐI KHÔNG liệt kê toàn bộ điều luật** của một văn bản. Chỉ liệt kê điều luật TRỰC TIẼP trả lời câu hỏi.
```

#### 🔄 Quyết định sau Evaluate

| Điều kiện | Quyết định | Hành động |
|-----------|------------|----------|
| `confidence >= 0.7` | SUFFICIENT | → Proceed to Step 3 (Generation) |
| `confidence < 0.7` AND `iteration < max` | CONTINUE | → Direct Fetch + Refine + Next iteration |
| `confidence < 0.7` AND `iteration = max` | PROCEED ANYWAY | → Proceed with available context |

---

### 📊 SCORING MECHANISM - CÁCH CHẤM ĐIỂM CHI TIẾT

#### 🎯 Tổng quan

Hệ thống sử dụng **LLM-based evaluation** làm chính và **heuristic-based fallback** khi LLM fail.

#### 📈 1. LLM-Based Scoring (Primary)

LLM đánh giá **3 coverage scores** và tổng hợp thành **confidence_score**:

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         LLM SCORING CRITERIA                                 │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│  1. ENTITY COVERAGE (0.0 - 1.0)                                            │
│     ├── 1.0: Có TẤT CẢ entities cần thiết để trả lời                       │
│     ├── 0.7: Có PHẦN LỚN entities quan trọng                               │
│     ├── 0.5: Có MỘT SỐ entities liên quan                                  │
│     ├── 0.3: Có ÍT entities, thiếu nhiều                                   │
│     └── 0.0: KHÔNG có entity nào liên quan                                 │
│                                                                             │
│  2. ARTICLE COVERAGE (0.0 - 1.0) ⭐ QUAN TRỌNG NHẤT                         │
│     ├── 1.0: Có điều luật TRỰC TIẾP trả lời câu hỏi với đầy đủ nội dung   │
│     ├── 0.8: Có điều luật chính + một số điều bổ sung                      │
│     ├── 0.5: Có điều luật liên quan nhưng không trực tiếp                  │
│     ├── 0.3: Chỉ có điều luật gián tiếp                                    │
│     └── 0.0: KHÔNG có điều luật nào                                        │
│                                                                             │
│  3. RELATIONSHIP COVERAGE (0.0 - 1.0)                                       │
│     ├── 1.0: Có đủ relationships giải thích logic giữa các concepts        │
│     ├── 0.5: Có một số relationships                                       │
│     └── 0.0: Không có relationships                                        │
│                                                                             │
│  4. OVERALL CONFIDENCE = LLM's holistic assessment                          │
│     ├── LLM tổng hợp 3 scores + đánh giá "đủ để trả lời không?"           │
│     └── is_sufficient = (confidence >= 0.7)                                │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

**Ví dụ LLM output:**
```json
{
  "confidence_score": 0.45,
  "is_sufficient": false,
  "entity_coverage": 0.6,
  "article_coverage": 0.3,
  "relationship_coverage": 0.5,
  "missing_info": ["Thiếu Điều 169 quy định tuổi nghỉ hưu cụ thể"],
  "evaluation_reasoning": "Có entities về 'người lao động', 'nghỉ hưu' nhưng thiếu điều luật quy định con số cụ thể"
}
```

#### 📉 2. Fallback Scoring (khi LLM fail)

Khi LLM gặp lỗi (timeout, parse error...), hệ thống dùng **heuristic-based scoring**:

```python
# Fallback Formula (từ context_evaluator.py)

entity_score = min(len(context.entities) / 5, 1.0)
# → 5 entities = 1.0, 2 entities = 0.4, 0 entities = 0.0

article_score = min(len(context.articles) / 3, 1.0)
# → 3 articles = 1.0, 1 article = 0.33, 0 articles = 0.0

relationship_score = min(len(context.relationships) / 5, 1.0)
# → 5 relationships = 1.0, 2 relationships = 0.4

# Overall confidence với TRỌNG SỐ (article quan trọng hơn)
confidence = (entity_score + article_score * 2 + relationship_score) / 4
#              ↑              ↑                    ↑
#            weight=1      weight=2              weight=1
```

**Ví dụ fallback:**
```python
context = {
    entities: 4,      # entity_score = 4/5 = 0.8
    articles: 2,      # article_score = 2/3 = 0.67
    relationships: 3  # rel_score = 3/5 = 0.6
}

confidence = (0.8 + 0.67*2 + 0.6) / 4 = 2.74 / 4 = 0.685
# → is_sufficient = False (< 0.7)
```

#### 📋 3. Quick Evaluate (không dùng LLM)

Dùng cho **fast checks** trong iteration, không tốn LLM call:

```python
def quick_evaluate(context) -> bool:
    """Quick heuristic check without LLM"""
    has_entities = len(context.entities) >= 2
    has_articles = len(context.articles) >= 1
    has_article_content = any(len(a.content) > 100 for a in context.articles)
    
    return has_entities and has_articles and has_article_content
```

| Condition | Quick Check |
|-----------|-------------|
| entities >= 2 | ✅ Required |
| articles >= 1 | ✅ Required |
| article.content > 100 chars | ✅ Required (có nội dung thực) |

---

### ⏹️ ĐIỀU KIỆN DỪNG (STOPPING CONDITIONS) CHI TIẾT

#### 🛑 3 Điều kiện để DỪNG Reasoning Loop

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                      STOPPING CONDITIONS FLOWCHART                          │
└─────────────────────────────────────────────────────────────────────────────┘

                        [After each iteration]
                                │
                                ▼
                    ┌─────────────────────┐
                    │  EVALUATE CONTEXT   │
                    │  → confidence_score │
                    └──────────┬──────────┘
                               │
               ┌───────────────┼───────────────┐
               ▼               ▼               ▼
        ┌────────────┐  ┌────────────┐  ┌────────────┐
        │ CONDITION 1│  │ CONDITION 2│  │ CONDITION 3│
        │            │  │            │  │            │
        │ confidence │  │ iteration  │  │  context   │
        │  >= 0.7    │  │ >= max (2) │  │  is_empty  │
        │            │  │            │  │ after retry│
        └─────┬──────┘  └─────┬──────┘  └─────┬──────┘
              │               │               │
              ▼               ▼               ▼
        ┌─────────┐     ┌─────────┐     ┌─────────┐
        │  STOP   │     │  STOP   │     │  STOP   │
        │SUFFICIENT│    │MAX ITER │    │ NO DATA │
        │ Quality │     │ Proceed │     │  Error  │
        └─────────┘     └─────────┘     └─────────┘
```

#### 📝 Chi tiết từng điều kiện

| # | Điều kiện | Khi nào xảy ra | Hành động | Log |
|---|-----------|----------------|-----------|-----|
| 1 | `confidence >= 0.7` | Context đủ tốt để trả lời | ✅ Proceed to Generation | "✓ Context sufficient" |
| 2 | `iteration >= max_iterations` | Đã chạy hết 2 iterations | ⚠️ Proceed với context hiện có | "⚠ Max iterations reached" |
| 3 | `context.is_empty()` | Không tìm được gì sau retrieval | ❌ Proceed với warning | "✗ No context found" |

#### 🔧 Code implementation (reasoning_loop.py)

```python
for iteration in range(1, max_iterations + 1):
    # Retrieve context
    context = retrieve(keywords, strategy)
    accumulated.merge(context)
    
    # Evaluate
    evaluation = evaluator.evaluate(question, accumulated)
    
    # CONDITION 1: Sufficient confidence
    if evaluation.is_sufficient:  # confidence >= 0.7
        logger.info(f"✓ Context sufficient at iteration {iteration}")
        decision = "sufficient"
        break  # STOP
    
    # CONDITION 2: Max iterations reached
    if iteration >= max_iterations:
        logger.warning(f"⚠ Max iterations reached")
        decision = "max_iterations"
        break  # STOP
    
    # Otherwise: Continue to next iteration
    # Direct fetch + Refine keywords
    keywords = refine_keywords(evaluation.missing_info)

# After loop: CONDITION 3 is checked implicitly
# If accumulated.is_empty() → Generator will handle gracefully
```

#### 📊 Ví dụ các scenarios

**Scenario 1: STOP - Sufficient (Iteration 1)**
```
Iteration 1:
  Retrieve: 8 entities, 3 articles (Điều 169, 170, 171)
  Evaluate: confidence = 0.85
  Decision: SUFFICIENT ✓
  → Proceed to Generation
Total iterations: 1
```

**Scenario 2: STOP - Sufficient (Iteration 2)**
```
Iteration 1:
  Retrieve: 5 entities, 1 article
  Evaluate: confidence = 0.45
  Decision: CONTINUE
  Direct Fetch: Điều 169, 170
  Refine keywords: +["tuổi nghỉ hưu nam", "nữ"]

Iteration 2:
  Retrieve: +4 entities, +2 articles
  Evaluate: confidence = 0.78
  Decision: SUFFICIENT ✓
  → Proceed to Generation
Total iterations: 2
```

**Scenario 3: STOP - Max Iterations**
```
Iteration 1:
  Retrieve: 3 entities, 0 articles
  Evaluate: confidence = 0.25
  Decision: CONTINUE
  Refine keywords...

Iteration 2:
  Retrieve: +2 entities, 1 article (gián tiếp)
  Evaluate: confidence = 0.55
  Decision: MAX ITERATIONS ⚠️
  → Proceed với context không đủ
Total iterations: 2 (max reached)
```

**Scenario 4: STOP - No Context**
```
Iteration 1:
  Retrieve: 0 entities, 0 articles
  Evaluate: confidence = 0.0
  Decision: CONTINUE
  
Iteration 2:
  Retrieve: 0 entities, 0 articles
  Evaluate: confidence = 0.0
  Decision: MAX ITERATIONS + NO_CONTEXT ❌
  → Generator sẽ return "Không tìm thấy thông tin"
```

---

### 5c. DIRECT ARTICLE FETCH

#### 🎯 Mục đích
Khi Evaluator phát hiện cần **điều luật cụ thể** (ví dụ: "Điều 169 BLLĐ 2019"), fetch trực tiếp từ JSON files thay vì chờ iteration tiếp theo.

#### 📥 Input
```python
direct_article_requests: [
    {"article_number": "169", "law_name": "Bộ luật Lao động 2019", "reason": "..."},
    {"article_number": "170", "law_name": "Bộ luật Lao động 2019", "reason": "..."}
]
```

#### 📤 Output
```python
[
    RetrievedArticleWithContext {
        id: "DIRECT_Điều_169",
        article_number: "Điều 169",
        article_title: "Tuổi nghỉ hưu",
        content: "1. Người lao động bảo đảm điều kiện về thời gian đóng bảo hiểm xã hội...",
        law_name: "Bộ luật Lao động 2019",
        chapter_number: "Chương XI",
        relevance_score: 100  # High score for direct fetch
    },
    # ...
]
```

---

#### 🔧 CHI TIẾT TỪNG BƯỚC TRONG DIRECT FETCH

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                      DIRECT FETCH PROCESS (ReasoningLoop)                    │
└─────────────────────────────────────────────────────────────────────────────┘

direct_article_requests: [{"article_number": "169", "law_name": "BLLĐ 2019"}]
                            │
                            ▼
    ┌───────────────────────────────────────────────────────────────┐
    │  BƯỚC 2c-1: PARSE REQUEST                                     │
    │  - Extract article_number: "169"                             │
    │  - Extract law_name: "Bộ luật Lao động 2019"                 │
    │  - Extract reason (optional)                                 │
    └───────────────────────────────────────────────────────────────┘
                            │
                            ▼
    ┌───────────────────────────────────────────────────────────────┐
    │  BƯỚC 2c-2: LOAD FROM JSON                                    │
    │  - _load_article_content_from_json(article_num, law_hint)    │
    │  - Tìm trong data/inputs/*.json và data/inputs-append/*.json │
    │  - Match bằng article_number + law_name keyword              │
    └───────────────────────────────────────────────────────────────┘
                            │
                            ▼
    ┌───────────────────────────────────────────────────────────────┐
    │  BƯỚC 2c-3: CREATE RetrievedArticle OBJECT                    │
    │  - id: "DIRECT_{article_num}_{law_name}"                     │
    │  - relevance_score: 10 (high priority)                       │
    │  - Include full content, title, chapter                      │
    └───────────────────────────────────────────────────────────────┘
                            │
                            ▼
    ┌───────────────────────────────────────────────────────────────┐
    │  BƯỚC 2c-4: MERGE INTO ACCUMULATED CONTEXT                    │
    │  - Check duplicate bằng article id                           │
    │  - Append vào accumulated_context.articles                   │
    │  - Log: "✓ Added N direct articles from evaluator"          │
    └───────────────────────────────────────────────────────────────┘
                            │
                            ▼
                    Updated AccumulatedContext
```

---

##### BƯỚC 2c-1: Parse Request

```python
# File: reasoning_loop.py - ReasoningLoop._fetch_direct_articles()

def _fetch_direct_articles(
    self,
    article_requests: List[Dict[str, str]],
    iteration: int
) -> tuple[ReasoningStep, List[RetrievedArticleWithContext]]:
    """Fetch specific articles directly by number and law name."""
    
    start_time = time.time()
    fetched_articles = []
    fetch_details = []
    
    # ⭐ HARD_CAP = 15: Phòng chống LLM dump (3-layer defense)
    # Layer 1: Prompt instruction (TỐI ĐA 10)
    # Layer 2: _dict_to_evaluation() MAX_DIRECT_REQUESTS = 10
    # Layer 3: HARD_CAP = 15 (safety net)
    HARD_CAP = 15
    if len(article_requests) > HARD_CAP:
        logger.warning(
            f"⚠️ LLM dump detected: {len(article_requests)} requests "
            f"→ truncate còn {HARD_CAP}"
        )
        article_requests = article_requests[:HARD_CAP]
    
    for req in article_requests:
        article_num = req.get('article_number', '')  # "169"
        law_name = req.get('law_name', '')           # "Bộ luật Lao động 2019"
        reason = req.get('reason', '')               # "Quy định về tuổi nghỉ hưu"
        
        if not article_num:
            continue
        
        logger.info(f"  → Fetching Điều {article_num} from {law_name}")
```

##### BƯỚC 2c-2: Load from JSON

```python
# File: reasoning_loop.py - continue from above

        try:
            # Use existing method to load article content
            article_content = self.retriever._load_article_content_from_json(
                article_num=article_num,
                law_name_hint=law_name,
                article_title_hint=None
            )
            
            # article_content structure:
            # {
            #     "article_number": "Điều 169",
            #     "article_title": "Tuổi nghỉ hưu",
            #     "law_name": "Bộ luật Lao động 2019",
            #     "chapter_number": "Chương XI",
            #     "content": "1. Người lao động bảo đảm điều kiện..."
            # }
```

##### BƯỚC 2c-3: Create RetrievedArticle Object

```python
# File: reasoning_loop.py - continue from above

            if article_content and article_content.get('content'):
                article = RetrievedArticleWithContext(
                    id=f"DIRECT_{article_num}_{law_name.replace(' ', '_')}",
                    article_number=f"Điều {article_num}",
                    article_title=article_content.get('article_title', ''),
                    content=article_content['content'],
                    law_name=article_content.get('law_name', law_name),
                    chapter_number=article_content.get('chapter_number', ''),
                    related_entities=[],
                    relevance_score=10  # ⭐ High score for direct fetch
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
```

##### BƯỚC 2c-4: Create ReasoningStep and Return

```python
# File: reasoning_loop.py - continue from above

    duration_ms = int((time.time() - start_time) * 1000)
    
    step = ReasoningStep(
        step_name=f"Direct Article Fetch (Iteration {iteration})",
        step_type=StepType.RETRIEVE,
        input_summary=f"Requested: {len(article_requests)} articles",
        output_summary=f"Found: {len(fetched_articles)} articles",
        full_output={
            "requests": article_requests,
            "results": fetch_details,
            "found_count": len(fetched_articles)
        },
        duration_ms=duration_ms
    )
    
    return step, fetched_articles


# Usage in main loop:
if evaluation.direct_article_requests:
    direct_step, direct_articles = self._fetch_direct_articles(
        evaluation.direct_article_requests, iteration
    )
    emit_step(direct_step)
    
    # Merge direct articles into accumulated context
    for article in direct_articles:
        existing_ids = {a.id for a in accumulated.articles}
        if article.id not in existing_ids:
            accumulated.articles.append(article)
    
    logger.info(f"✓ Added {len(direct_articles)} direct articles")
```

#### ⚡ P1 FIX: Early Direct Fetch

Khi câu hỏi có reference trực tiếp đến điều luật (ví dụ: "Điều 134 Bộ luật Hình sự quy định gì?"), hệ thống phát hiện sớm và fetch ngay trước iteration 1:

```python
# File: reasoning_loop.py - ReasoningLoop._detect_explicit_article_refs()

def _detect_explicit_article_refs(self, question: str) -> List[Dict[str, str]]:
    """P1 FIX: Detect explicit article references in query for early fetch."""
    
    # Pattern: Điều + number, optionally followed by law name
    pattern = r'[Đđ]iều\s+(\d+)(?:\s+(?:của\s+)?([^,.\n?]+?))?'
    
    matches = re.findall(pattern, question, re.IGNORECASE)
    
    detected = []
    for article_num, law_hint in matches:
        law_name = self._match_law_name(law_hint)  # Normalize law name
        detected.append({
            "article_number": article_num,
            "law_name": law_name,
            "reason": "Explicit article reference detected in query"
        })
    
    return detected


# In run() method - trước iteration 1:
explicit_refs = self._detect_explicit_article_refs(question)
if explicit_refs:
    early_step, early_articles = self._fetch_direct_articles(explicit_refs, 0)
    emit_step(early_step)
    
    for article in early_articles:
        accumulated.articles.append(article)
    logger.info(f"P1: Pre-loaded {len(early_articles)} articles from explicit refs")
```

#### ⚡ Optimization
- Nếu Direct Fetch lấy được **>= 3 articles**, có thể **skip retrieval** ở iteration tiếp theo
- Giảm latency đáng kể khi evaluator đã biết chính xác cần điều luật gì

---

### 5d. REFINE KEYWORDS

#### 🎯 Mục đích
Tạo **keywords mới** dựa trên:
- `missing_info` từ Evaluator
- `suggestions` từ Evaluator

Để iteration tiếp theo tìm được thông tin còn thiếu.

#### 📥 Input
```python
question: str  # Câu hỏi gốc
current_keywords: {"high_level": [...], "low_level": [...]}
missing_info: ["Thiếu điều luật về tuổi nghỉ hưu cụ thể"]
suggestions: ["Tìm Điều 169 BLLĐ 2019"]
```

#### 📤 Output
```python
{
    "high_level": ["nghỉ hưu", "tuổi lao động", "bảo hiểm xã hội"],  # Thêm "bảo hiểm xã hội"
    "low_level": ["người lao động", "Điều 169", "tuổi nghỉ hưu nam", "tuổi nghỉ hưu nữ"]  # Thêm cụ thể
}
```

---

#### 🔧 CHI TIẾT TỪNG BƯỚC TRONG REFINE

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                      REFINE PROCESS (ReasoningLoop)                          │
└─────────────────────────────────────────────────────────────────────────────┘

missing_info: ["Thiếu tuổi nghỉ hưu cụ thể"]
suggestions: ["Tìm Điều 169 BLLĐ 2019"]
                            │
                            ▼
    ┌───────────────────────────────────────────────────────────────┐
    │  BƯỚC 2d-1: BUILD REFINEMENT PROMPT                           │
    │  - KEYWORD_REFINEMENT_PROMPT.format(...)                     │
    │  - Include: question, current_keywords, missing, suggestions │
    └───────────────────────────────────────────────────────────────┘
                            │
                            ▼
    ┌───────────────────────────────────────────────────────────────┐
    │  BƯỚC 2d-2: LLM CALL (Gemini)                                 │
    │  - model.generate_content(prompt)                            │
    │  - temperature = 0.2 (low cho consistent keywords)           │
    │  - max_output_tokens = 2048                                   │
    └───────────────────────────────────────────────────────────────┘
                            │
                            ▼
    ┌───────────────────────────────────────────────────────────────┐
    │  BƯỚC 2d-3: PARSE JSON RESPONSE                               │
    │  - Extract additional_high_level, additional_low_level       │
    │  - Extract refined_query (optional)                          │
    └───────────────────────────────────────────────────────────────┘
                            │
                            ▼
    ┌───────────────────────────────────────────────────────────────┐
    │  BƯỚC 2d-4: MERGE WITH CURRENT KEYWORDS                       │
    │  - Combine unique keywords                                   │
    │  - Cap: high_level max 10, low_level max 15                  │
    │  - Return refined_keywords                                   │
    └───────────────────────────────────────────────────────────────┘
                            │
                            ▼
                    refined_keywords → Next Iteration
```

---

##### BƯỚC 2d-1: Build Refinement Prompt

```python
# File: reasoning_loop.py - ReasoningLoop._refine_keywords_with_llm()

def _refine_keywords_with_llm(
    self,
    question: str,
    current_keywords: Dict[str, List[str]],
    missing_info: List[str],
    suggestions: List[str]
) -> Dict[str, List[str]]:
    """Refine keywords using LLM for better quality."""
    
    try:
        # Build prompt từ template
        prompt = KEYWORD_REFINEMENT_PROMPT.format(
            question=question,
            current_high_level=", ".join(current_keywords.get('high_level', [])),
            current_low_level=", ".join(current_keywords.get('low_level', [])),
            missing_info="\n".join(f"- {info}" for info in missing_info) if missing_info else "(Không có)",
            suggestions="\n".join(f"- {s}" for s in suggestions) if suggestions else "(Không có)"
        )
```

##### BƯỚC 2d-2: LLM Call

```python
# File: reasoning_loop.py - continue from above

        # Call LLM với low temperature
        response = self.model.generate_content(
            prompt,
            generation_config=genai.types.GenerationConfig(
                temperature=0.2,        # Low for consistent keywords
                max_output_tokens=2048,
            )
        )
```

##### BƯỚC 2d-3: Parse JSON Response

```python
# File: reasoning_loop.py - continue from above

        # Parse response
        result = self._parse_json_response(response.text.strip())
        
        # Expected structure:
        # {
        #     "additional_high_level": ["bảo hiểm xã hội"],
        #     "additional_low_level": ["Điều 169", "tuổi nam", "tuổi nữ"],
        #     "refined_query": "Tuổi nghỉ hưu nam và nữ theo BLLĐ 2019",
        #     "reasoning": "Cần thêm keywords cụ thể về tuổi nghỉ hưu"
        # }
```

##### BƯỚC 2d-4: Merge with Current Keywords

```python
# File: reasoning_loop.py - continue from above

        # Merge với existing keywords (unique, preserve order)
        new_high_level = list(set(
            current_keywords.get('high_level', []) + 
            result.get('additional_high_level', [])
        ))
        new_low_level = list(set(
            current_keywords.get('low_level', []) + 
            result.get('additional_low_level', [])
        ))
        
        logger.info(f"✓ LLM refined keywords: +{len(result.get('additional_high_level', []))} high, +{len(result.get('additional_low_level', []))} low")
        
        # Return với caps
        return {
            "high_level": new_high_level[:10],   # Max 10
            "low_level": new_low_level[:15]      # Max 15
        }
        
    except Exception as e:
        logger.warning(f"LLM keyword refinement failed: {e}, using fallback")
        return self._refine_keywords_fallback(current_keywords, missing_info, suggestions)
```

##### Fallback Refinement (khi LLM fail)

```python
# File: reasoning_loop.py - ReasoningLoop._refine_keywords_fallback()

def _refine_keywords_fallback(
    self,
    current_keywords: Dict[str, List[str]],
    missing_info: List[str],
    suggestions: List[str]
) -> Dict[str, List[str]]:
    """Fallback keyword refinement using simple extraction."""
    
    additional_keywords = []
    
    # Extract keywords from missing_info and suggestions
    stop_words = {'cần', 'thêm', 'tìm', 'về', 'cho', 'các', 'những', 'thiếu', 'có'}
    
    for info in missing_info + suggestions:
        words = info.replace(',', ' ').replace('.', ' ').split()
        keywords = [w for w in words if len(w) > 2 and w.lower() not in stop_words]
        additional_keywords.extend(keywords[:3])  # Max 3 per info
    
    new_low_level = list(set(
        current_keywords.get('low_level', []) + additional_keywords
    ))[:15]  # Cap at 15
    
    return {
        "high_level": current_keywords.get('high_level', []),
        "low_level": new_low_level
    }
```

#### 📝 Prompt đầy đủ (KEYWORD_REFINEMENT_PROMPT)

```python
KEYWORD_REFINEMENT_PROMPT = """Bạn là Keyword Refiner cho hệ thống pháp luật Việt Nam.

## Nhiệm vụ
Dựa trên đánh giá context, tạo thêm keywords để tìm kiếm thông tin còn thiếu.

## Câu hỏi gốc
{question}

## Keywords đã sử dụng
- High-level: {current_high_level}
- Low-level: {current_low_level}

## Thông tin còn thiếu
{missing_info}

## Gợi ý từ evaluator
{suggestions}

## Output Format (JSON)
{{
  "additional_high_level": ["keyword mới 1"],
  "additional_low_level": ["keyword mới 2"],
  "refined_query": "câu hỏi refined nếu cần",
  "reasoning": "Giải thích tại sao chọn keywords này"
}}
"""
```

#### 🔄 Ví dụ Refine Flow

```
Input:
├── question: "Tuổi nghỉ hưu của người lao động?"
├── current_keywords:
│   ├── high_level: ["nghỉ hưu", "tuổi lao động"]
│   └── low_level: ["người lao động", "BLLĐ"]
├── missing_info: ["Thiếu điều luật quy định tuổi nghỉ hưu cụ thể"]
└── suggestions: ["Tìm Điều 169 BLLĐ 2019 về tuổi nghỉ hưu"]

↓ LLM Refinement ↓

Output:
└── refined_keywords:
    ├── high_level: ["nghỉ hưu", "tuổi lao động", "bảo hiểm xã hội"]
    └── low_level: ["người lao động", "BLLĐ", "Điều 169", "tuổi nam", "tuổi nữ", "62 tuổi"]

→ Iteration 2 sẽ dùng refined_keywords để retrieve context mới
```

---

## 6. STEP 3: RESPONSE GENERATION

### 🎯 Mục đích
Tạo **câu trả lời cuối cùng** với:
- **Inline citations** [1], [2], [3]...
- **Structured format** (markdown)
- **Thinking process** (từ Gemini 3 Pro)

### 📥 Input
```python
question: str  # Câu hỏi gốc
context: AccumulatedContext  # Context từ Reasoning Loop
```

### 📤 Output
```python
DraftResponse {
    answer_text: """
Theo quy định tại **Điều 169 Bộ luật Lao động 2019** [1], tuổi nghỉ hưu của người lao động được quy định như sau:

**1. Tuổi nghỉ hưu trong điều kiện lao động bình thường:**
- Nam: đủ **62 tuổi** (áp dụng từ năm 2028)
- Nữ: đủ **60 tuổi** (áp dụng từ năm 2035)

**2. Lộ trình tăng tuổi nghỉ hưu:**
- Từ năm 2021, mỗi năm tăng 3 tháng đối với nam và 4 tháng đối với nữ [1].

**3. Nghỉ hưu sớm:**
Người lao động có thể nghỉ hưu ở tuổi thấp hơn tối đa 5 tuổi trong các trường hợp [2]:
- Làm công việc nặng nhọc, độc hại, nguy hiểm
- Làm việc ở vùng có điều kiện kinh tế - xã hội đặc biệt khó khăn
...
    """,
    
    citations: [
        Citation {
            id: "[1]",
            article_number: "Điều 169",
            article_title: "Tuổi nghỉ hưu",
            law_name: "Bộ luật Lao động 2019",
            content_snippet: "Người lao động bảo đảm điều kiện về thời gian đóng bảo hiểm...",
            full_content: "..." # Full article content for verification
        },
        Citation {
            id: "[2]",
            article_number: "Điều 170",
            article_title: "Nghỉ hưu ở tuổi thấp hơn",
            law_name: "Bộ luật Lao động 2019",
            content_snippet: "...",
            full_content: "..."
        }
    ],
    
    thinking: """
    [Suy luận của Gemini 3 Pro]
    
    Phân tích câu hỏi:
    - Người dùng hỏi về tuổi nghỉ hưu của người lao động
    - Cần tìm quy định cụ thể về độ tuổi
    
    Rà soát điều luật:
    - Điều 169 BLLĐ 2019: Quy định tuổi nghỉ hưu chi tiết
      + Nam: 62 tuổi (lộ trình đến 2028)
      + Nữ: 60 tuổi (lộ trình đến 2035)
    - Điều 170: Các trường hợp nghỉ hưu sớm
    
    Kết luận:
    - Trả lời đầy đủ dựa trên Điều 169, 170
    - Cần cite cả 2 điều
    """
}
```

---

### 🔧 CHI TIẾT TỪNG BƯỚC TRONG GENERATE

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                      GENERATE PROCESS (CitationResponseGenerator)            │
└─────────────────────────────────────────────────────────────────────────────┘

AccumulatedContext { entities: 8, relationships: 5, articles: 4 }
                            │
                            ▼
    ┌───────────────────────────────────────────────────────────────┐
    │  BƯỚC 3-1: FORMAT ARTICLES WITH IDs                           │
    │  - Assign [1], [2], [3]... to each article                   │
    │  - Include full content for LLM to cite accurately           │
    └───────────────────────────────────────────────────────────────┘
                            │
                            ▼
    ┌───────────────────────────────────────────────────────────────┐
    │  BƯỚC 3-2: CHOOSE PROMPT TEMPLATE                             │
    │  - use_simple_prompt=True → SIMPLE_CITATION_PROMPT           │
    │  - use_simple_prompt=False → CITATION_RESPONSE_PROMPT        │
    │  - Format với question + articles_context + entities         │
    └───────────────────────────────────────────────────────────────┘
                            │
                            ▼
    ┌───────────────────────────────────────────────────────────────┐
    │  BƯỚC 3-3: CONFIGURE THINKING (Gemini 3 Pro only)             │
    │  - thinking_config với thinking_level                        │
    │  - include_thoughts=True để capture native thinking          │
    │  - temperature = 0.7 (higher cho creative answers)           │
    └───────────────────────────────────────────────────────────────┘
                            │
                            ▼
    ┌───────────────────────────────────────────────────────────────┐
    │  BƯỚC 3-4: LLM CALL (with streaming option)                   │
    │  - client.models.generate_content_stream() hoặc non-stream   │
    │  - Extract native thinking từ response                       │
    │  - Extract response text (JSON format)                       │
    └───────────────────────────────────────────────────────────────┘
                            │
                            ▼
    ┌───────────────────────────────────────────────────────────────┐
    │  BƯỚC 3-5: PARSE JSON + VALIDATE CITATIONS                    │
    │  - _parse_json_response() với auto-fix                       │
    │  - _dict_to_draft_response() → DraftResponse                 │
    │  - _validate_citations() → check citations exist in context  │
    └───────────────────────────────────────────────────────────────┘
                            │
                            ▼
                    DraftResponse object
```

---

##### BƯỚC 3-1: Format Articles with IDs

```python
# File: citation_generator.py - CitationResponseGenerator._format_articles_with_ids()

def _format_articles_with_ids(self, articles: list) -> str:
    """Format articles với citation IDs [1], [2], etc."""
    
    if not articles:
        return "(Không có điều luật liên quan)"
    
    formatted = []
    for i, article in enumerate(articles):
        citation_id = f"[{i+1}]"
        
        # Get article properties
        article_num = getattr(article, 'article_number', 'N/A')
        title = getattr(article, 'article_title', '')
        law = getattr(article, 'law_name', 'N/A')
        content = getattr(article, 'content', '')
        
        formatted.append(f"""
### {citation_id} {article_num}. {title}
**Văn bản:** {law}
**Nội dung:**
{content}
---
""")
    
    return "\n".join(formatted)

# Example output:
# ### [1] Điều 169. Tuổi nghỉ hưu
# **Văn bản:** Bộ luật Lao động 2019
# **Nội dung:**
# 1. Người lao động bảo đảm điều kiện về thời gian đóng BHXH...
# ---
```

##### BƯỚC 3-2: Choose Prompt Template

```python
# File: citation_generator.py - CitationResponseGenerator.generate()

def generate(self, question: str, context: AccumulatedContext):
    """Generate response with citations."""
    
    # Format articles với IDs
    articles_context = self._format_articles_with_ids(context.articles)
    
    # Choose prompt template
    if self.use_simple_prompt:
        # SIMPLE: Faster, less context
        prompt = SIMPLE_CITATION_PROMPT.format(
            question=question,
            articles_context=articles_context
        )
        logger.info(f"Using SIMPLE prompt ({len(prompt)} chars)")
    else:
        # COMPLEX: More context, includes entities & relationships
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
            relationships_context=relationships_context
        )
        logger.info(f"Using COMPLEX prompt ({len(prompt)} chars)")
```

##### BƯỚC 3-3: Configure Thinking (Gemini 3 Pro)

```python
# File: citation_generator.py - continuation

    # Check if model supports native thinking
    is_gemini_3 = "gemini-3" in self.model_name.lower()
    
    if is_gemini_3:
        # Gemini 3 Pro: Configure thinking level
        thinking_config = genai_types.ThinkingConfig(
            thinking_level=self.thinking_level,  # "low" | "medium" | "high"
            include_thoughts=self.show_thinking   # True to capture thinking
        ) if self.use_thinking else None
    else:
        # Gemini 2.5 Pro: Only include_thoughts supported
        thinking_config = genai_types.ThinkingConfig(
            include_thoughts=True
        ) if self.use_thinking else None
```

##### BƯỚC 3-4: LLM Call (with Streaming)

```python
# File: citation_generator.py - continuation

    # Streaming mode (preferred for UI)
    if self.enable_streaming and USE_NEW_API and self.client:
        response_stream = self.client.models.generate_content_stream(
            model=self.model_name,
            contents=prompt,
            config=genai_types.GenerateContentConfig(
                temperature=self.temperature,       # 0.7 for creative
                max_output_tokens=16384,
                thinking_config=thinking_config
            )
        )
        
        full_text = ""
        thinking_text = ""
        
        for chunk in response_stream:
            if chunk.candidates and chunk.candidates[0].content:
                for part in chunk.candidates[0].content.parts:
                    if not part.text:
                        continue
                    
                    # Check if this is thinking content (native thinking)
                    try:
                        if part.thought:
                            thinking_text += part.text
                            logger.info(f"🧠 Native thinking: {len(part.text)} chars")
                            if on_thinking and self.show_thinking:
                                on_thinking(part.text)  # Stream to UI
                        else:
                            full_text += part.text
                            if on_text:
                                on_text(part.text)      # Stream to UI
                    except AttributeError:
                        # No thought attribute - treat as normal text
                        full_text += part.text
                        if on_text:
                            on_text(part.text)
    else:
        # Non-streaming mode
        response = self.model.generate_content(prompt, ...)
        full_text = response.text
        thinking_text = ""  # Extract từ response nếu có
```

##### BƯỚC 3-5: Parse JSON + Validate Citations

```python
# File: citation_generator.py - continuation

    # Parse response JSON
    response_dict = self._parse_json_response(full_text.strip())
    
    # IMPORTANT: Prioritize native thinking over JSON thinking
    if thinking_text:
        response_dict['thinking'] = thinking_text
        logger.info(f"✓ Using native thinking: {len(thinking_text)} chars")
    elif not response_dict.get('thinking'):
        response_dict['thinking'] = ""
    
    # Convert to DraftResponse
    draft = self._dict_to_draft_response(response_dict, context)
    
    # Validate citations - ensure they match actual articles
    draft = self._validate_citations(draft, context)
    
    return draft, reasoning_step


def _dict_to_draft_response(self, response_dict: dict, context: AccumulatedContext):
    """Convert parsed dict to DraftResponse."""
    
    citations = []
    for c in response_dict.get('citations', []):
        citation = Citation(
            id=c.get('id', ''),
            article_number=c.get('article_number', ''),
            article_title=c.get('article_title', ''),
            law_name=c.get('law_name', ''),
            content_snippet=c.get('content_snippet', '')[:200],  # Truncate
            full_content=self._find_full_content(c, context)     # Add full for verify
        )
        citations.append(citation)
    
    return DraftResponse(
        answer_text=response_dict.get('answer_text', ''),
        citations=citations,
        thinking=response_dict.get('thinking', '')
    )


def _validate_citations(self, draft: DraftResponse, context: AccumulatedContext):
    """Validate that citations reference actual articles in context."""
    
    valid_citations = []
    article_nums = {a.article_number for a in context.articles}
    
    for citation in draft.citations:
        if citation.article_number in article_nums:
            valid_citations.append(citation)
        else:
            logger.warning(f"⚠ Invalid citation: {citation.article_number} not in context")
    
    draft.citations = valid_citations
    return draft
```

---

### 📝 Prompt đầy đủ (SIMPLE_CITATION_PROMPT - khuyến nghị)

```
Bạn là AI Tư vấn Pháp luật Việt Nam chuyên nghiệp. Nhiệm vụ của bạn là trả lời câu hỏi pháp lý dựa trên các điều luật được cung cấp.

**LƯU Ý**: Hãy SUY LUẬN VÀ PHÂN TÍCH BẰNG TIẾNG VIỆT trong quá trình thinking của bạn.

## CÂU HỎI
{question}

## ĐIỀU LUẬT LIÊN QUAN
{articles_context}

## HƯỚNG DẪN TRẢ LỜI
1. Trả lời trực tiếp câu hỏi dựa trên điều luật
2. Sử dụng [1], [2]... để trích dẫn điều luật
3. Giải thích rõ ràng, dễ hiểu
4. Nếu tình huống cụ thể, áp dụng điều luật vào tình huống đó

## OUTPUT (JSON)
{
  "answer_text": "Câu trả lời với [1], [2] citations. Dùng **bold** cho điểm quan trọng.",
  "citations": [
    {
      "id": "[1]",
      "article_number": "Điều X",
      "article_title": "Tên điều",
      "law_name": "Tên luật",
      "content_snippet": "Đoạn trích ngắn (max 150 ký tự)"
    }
  ]
}
```

### 📝 Prompt phức tạp (CITATION_RESPONSE_PROMPT - advanced)

```
Bạn là Legal AI Assistant chuyên về pháp luật Việt Nam.

## Nhiệm vụ
Trả lời câu hỏi pháp lý với citations đầy đủ đến điều luật.

**SỬ DỤNG KHẢ NĂNG SUY LUẬN NỘI BỘ (native thinking)** của bạn để:
1. Phân tích câu hỏi đang hỏi gì
2. Rà soát từng điều luật trong context
3. Xây dựng lập luận pháp lý từng bước
4. Kiểm tra tính chính xác của từng claim
5. Tổng hợp kết luận

## Câu hỏi
{question}

## Context

### Điều luật liên quan:
{articles_context}

### Entities liên quan:
{entities_context}

### Relationships:
{relationships_context}

## Hướng dẫn trả lời

### 1. Format Citation
- Sử dụng [1], [2], [3]... để cite điều luật
- Mỗi claim quan trọng phải có citation

### 2. Cấu trúc câu trả lời
- Bắt đầu bằng câu trả lời trực tiếp
- Giải thích chi tiết với citations
- Liệt kê các quyền/nghĩa vụ cụ thể
- Nêu các trường hợp ngoại lệ
- Kết luận ngắn gọn

### 3. Nguyên tắc
- Chỉ trả lời dựa trên context được cung cấp
- Nếu không có đủ thông tin, nói rõ
- Không bịa đặt thông tin

## Output Format (JSON)
{
  "answer_text": "Câu trả lời với [1], [2]... citations inline.",
  "citations": [
    {
      "id": "[1]",
      "article_number": "Điều X",
      "article_title": "Tên điều",
      "law_name": "Tên luật",
      "content_snippet": "Đoạn trích ngắn (max 200 ký tự)"
    }
  ]
}
```

### 🔧 Streaming Mode
Với models hỗ trợ thinking (Gemini 3 Pro, Gemini 2.5 Pro):
- **Thinking tokens** được stream riêng → callback `on_thinking()`
- **Response text** được stream riêng → callback `on_text()`
- UI có thể hiển thị real-time quá trình suy nghĩ

---

## 7. STEP 4: SELF-REFLECTION

### 🎯 Mục đích
**Tự kiểm tra** câu trả lời để phát hiện:
1. **Hallucinations**: Claims không có trong điều luật
2. **Errors**: Claims sai so với điều luật
3. **Missing info**: Thông tin quan trọng bị bỏ sót

### 📥 Input
```python
question: str  # Câu hỏi gốc
draft: DraftResponse  # Câu trả lời từ Generator
context: AccumulatedContext  # Context đầy đủ
```

### 📤 Output
```python
VerificationResult {
    passed: True,  # True nếu không có lỗi nghiêm trọng
    
    hallucinations: [],  # Các claims bịa đặt
    # Ví dụ nếu có: ["Tuổi nghỉ hưu là 65 tuổi" - không có trong điều luật]
    
    errors: [],  # Các claims sai
    # Ví dụ nếu có: ["Nam nghỉ hưu 60 tuổi" - sai, phải là 62 tuổi]
    
    issues: [
        ReflectionIssue {
            severity: "minor",  # minor | major | critical
            claim: "...",
            issue: "...",
            suggestion: "..."
        }
    ],
    
    refined_answer: None,  # Câu trả lời đã sửa (nếu cần)
    
    reasoning: "Câu trả lời chính xác, citations khớp với nội dung điều luật"
}
```

---

### 🔧 CHI TIẾT TỪNG BƯỚC TRONG SELF-REFLECTION

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                      REFLECT PROCESS (SelfReflector)                         │
└─────────────────────────────────────────────────────────────────────────────┘

DraftResponse { answer_text: "...", citations: [...], thinking: "..." }
                            │
                            ▼
    ┌───────────────────────────────────────────────────────────────┐
    │  BƯỚC 4-1: FORMAT CITED ARTICLES FOR VERIFICATION             │
    │  - format_cited_articles_for_reflection(citations)           │
    │  - Include FULL CONTENT (not snippet) for accurate verify    │
    │  - LLM so sánh claim với nội dung đầy đủ                     │
    └───────────────────────────────────────────────────────────────┘
                            │
                            ▼
    ┌───────────────────────────────────────────────────────────────┐
    │  BƯỚC 4-2: BUILD REFLECTION PROMPT                            │
    │  - SELF_REFLECTION_PROMPT.format(...)                        │
    │  - Include: question, answer_text, full article content      │
    └───────────────────────────────────────────────────────────────┘
                            │
                            ▼
    ┌───────────────────────────────────────────────────────────────┐
    │  BƯỚC 4-3: LLM CALL (Gemini)                                  │
    │  - model.generate_content(prompt)                            │
    │  - temperature = 0.2 (low cho accurate checking)             │
    │  - max_output_tokens = 4096                                   │
    └───────────────────────────────────────────────────────────────┘
                            │
                            ▼
    ┌───────────────────────────────────────────────────────────────┐
    │  BƯỚC 4-4: PARSE JSON + CLASSIFY ISSUES                       │
    │  - _parse_json_response() với auto-fix                       │
    │  - Classify: hallucinations → major, errors → major          │
    │  - Determine passed based on severity                        │
    └───────────────────────────────────────────────────────────────┘
                            │
                            ▼
    ┌───────────────────────────────────────────────────────────────┐
    │  BƯỚC 4-5: CONVERT TO VerificationResult                      │
    │  - _dict_to_verification(parsed_dict)                        │
    │  - passed = True nếu không có critical/major issues          │
    │  - Create ReasoningStep for trace                            │
    └───────────────────────────────────────────────────────────────┘
                            │
                            ▼
                    VerificationResult object
```

---

##### BƯỚC 4-1: Format Cited Articles for Verification

```python
# File: prompts.py - format_cited_articles_for_reflection()

def format_cited_articles_for_reflection(citations: list) -> str:
    """Format citations với FULL CONTENT cho Self-Reflection.
    
    Khác với format_articles_for_prompt (snippet), hàm này include
    FULL CONTENT để LLM có thể verify chính xác từng claim.
    """
    if not citations:
        return "(Không có điều luật được trích dẫn)"
    
    lines = []
    for c in citations:
        cid = getattr(c, 'id', '')                    # "[1]"
        article = getattr(c, 'article_number', '')     # "Điều 169"
        title = getattr(c, 'article_title', '')        # "Tuổi nghỉ hưu"
        law = getattr(c, 'law_name', '')               # "Bộ luật Lao động 2019"
        
        # ⭐ KEY: Use full_content, not snippet
        full_content = getattr(c, 'full_content', getattr(c, 'content_snippet', ''))
        
        lines.append(f"\n### {cid} {article}. {title}")
        lines.append(f"**Văn bản:** {law}")
        lines.append(f"**Nội dung đầy đủ:**")
        lines.append(full_content)
    
    return "\n".join(lines)
```

##### BƯỚC 4-2: Build Reflection Prompt

```python
# File: self_reflector.py - SelfReflector.reflect()

def reflect(self, question: str, draft: DraftResponse, context: AccumulatedContext):
    """Reflect on draft response quality."""
    
    start_time = time.time()
    
    try:
        # Format cited articles với FULL content
        cited_articles_text = format_cited_articles_for_reflection(draft.citations)
        
        # Build prompt
        prompt = SELF_REFLECTION_PROMPT.format(
            question=question,
            answer=draft.answer_text,
            cited_articles=cited_articles_text
        )
        
        logger.info(f"Self-reflection prompt: {len(prompt)} chars")
```

##### BƯỚC 4-3: LLM Call

```python
# File: self_reflector.py - continuation

        # Call LLM với low temperature cho accurate checking
        response = self.model.generate_content(
            prompt,
            generation_config=genai.types.GenerationConfig(
                temperature=0.2,        # Low for objective checking
                max_output_tokens=4096,
            )
        )
        
        response_text = response.text.strip()
```

##### BƯỚC 4-4: Parse JSON + Classify Issues

```python
# File: self_reflector.py - _parse_json_response()

    def _parse_json_response(self, response_text: str) -> dict:
        """Parse JSON với fallback handling."""
        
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
                except:
                    pass
            
            # Try to fix truncated JSON
            fixed = self._fix_truncated_json(text)
            if fixed:
                try:
                    return json.loads(fixed)
                except:
                    pass
        
        # Default to passed if can't parse
        logger.warning("Could not parse reflection response, using default")
        return {
            "passed": True,
            "hallucinations": [],
            "errors": [],
            "reasoning": "Could not parse reflection response"
        }
```

##### BƯỚC 4-5: Convert to VerificationResult

```python
# File: self_reflector.py - _dict_to_verification()

def _dict_to_verification(self, result_dict: dict) -> VerificationResult:
    """Convert parsed dict to VerificationResult."""
    
    issues = []
    
    # Convert hallucinations to issues (major severity)
    for hall in result_dict.get('hallucinations', []):
        issue = ReflectionIssue(
            issue_type='hallucination',
            description=hall,
            severity='major',
            suggestion='Xóa hoặc sửa claim này'
        )
        issues.append(issue)
    
    # Convert errors to issues (major severity)
    for err in result_dict.get('errors', []):
        issue = ReflectionIssue(
            issue_type='incorrect_citation',
            description=err,
            severity='major',
            suggestion='Sửa lại theo đúng nội dung điều luật'
        )
        issues.append(issue)
    
    # Determine if passed
    has_critical = any(i.severity == 'critical' for i in issues)
    has_major = any(i.severity == 'major' for i in issues)
    
    # passed = True nếu không có critical issues
    # passed = False nếu có critical hoặc result_dict says failed
    passed = result_dict.get('passed', True) and not has_critical
    
    return VerificationResult(
        passed=passed,
        issues=issues,
        refined_answer=result_dict.get('refined_answer'),
        reflection_reasoning=result_dict.get('reasoning', ''),
        needs_more_context=result_dict.get('needs_more_context', False),
        additional_queries=result_dict.get('additional_queries', [])
    )
```

##### Fallback Verification (khi LLM fail)

```python
# File: self_reflector.py - _fallback_verification()

def _fallback_verification(self, draft: DraftResponse) -> VerificationResult:
    """Fallback verification using simple checks (no LLM)."""
    
    issues = []
    
    # Check 1: Answer too short
    if len(draft.answer_text) < 50:
        issues.append(ReflectionIssue(
            issue_type="incomplete",
            description="Câu trả lời quá ngắn",
            severity="minor",
            suggestion="Cần giải thích chi tiết hơn"
        ))
    
    # Check 2: No citations
    if not draft.citations:
        issues.append(ReflectionIssue(
            issue_type="missing_citation",
            description="Không có citations",
            severity="major",
            suggestion="Cần thêm citations từ điều luật"
        ))
    
    # Check 3: Citation markers in text
    citation_markers = re.findall(r'\[\d+\]', draft.answer_text)
    if draft.citations and not citation_markers:
        issues.append(ReflectionIssue(
            issue_type="unused_citation",
            description="Citations không được sử dụng trong câu trả lời",
            severity="minor",
            suggestion="Thêm citation markers [1], [2]... vào câu trả lời"
        ))
    
    has_critical = any(i.severity == 'critical' for i in issues)
    
    return VerificationResult(
        passed=not has_critical and len(issues) <= 1,
        issues=issues,
        refined_answer=None,
        reflection_reasoning="Fallback verification based on simple checks",
        needs_more_context=False,
        additional_queries=[]
    )
```

##### Quick Check (không dùng LLM)

```python
# File: self_reflector.py - SelfReflector.quick_check()

def quick_check(self, draft: DraftResponse) -> bool:
    """Quick check without LLM call - for fast validation."""
    
    # Basic checks - all 3 conditions must be met
    has_content = len(draft.answer_text) > 30
    has_citations = len(draft.citations) > 0
    has_citation_markers = bool(re.search(r'\[\d+\]', draft.answer_text))
    
    return has_content and has_citations and has_citation_markers
```

---

### 📝 Prompt đầy đủ (SELF_REFLECTION_PROMPT)

```
Bạn là Quality Checker cho hệ thống pháp luật Việt Nam.

## Nhiệm vụ
Kiểm tra câu trả lời có đúng với nội dung điều luật được trích dẫn không.

## Câu hỏi
{question}

## Câu trả lời cần kiểm tra
{answer}

## Điều luật được trích dẫn (NỘI DUNG ĐẦY ĐỦ)
{cited_articles}

## Hướng dẫn kiểm tra
1. Đọc kỹ từng claim trong câu trả lời
2. So sánh với nội dung điều luật tương ứng
3. Xác định có claim nào KHÔNG CÓ trong điều luật (hallucination)
4. Xác định có claim nào SAI SO VỚI điều luật

## Output Format (JSON)
{
  "passed": true/false,
  "hallucinations": ["claim bịa đặt 1", "claim bịa đặt 2"],
  "errors": ["lỗi sai so với điều luật 1"],
  "reasoning": "Giải thích ngắn gọn"
}

## Lưu ý
- passed = true nếu không có hallucination hoặc error nghiêm trọng
- Chỉ báo lỗi khi CHẮC CHẮN sai, không báo khi chỉ thiếu chi tiết nhỏ
```

### ⚡ Skip Self-Reflection
```python
# Có thể skip để tiết kiệm ~60s
engine = AgenticQueryEngine(
    skip_self_reflection=True  # Default: False
)
```

Khi skip:
- Tiết kiệm 1 LLM call (~15-30s)
- Giảm cost
- **Rủi ro**: Có thể có hallucination không được phát hiện

---

### 📊 FINAL CONFIDENCE CALCULATION

#### 🎯 Cách tính Confidence Score cuối cùng

Sau khi hoàn thành pipeline, **final confidence** được tính như sau:

```python
# Step 1: Lấy confidence từ last evaluation
last_eval_confidence = 0.7  # Default

for step in reversed(all_steps):
    if step.step_type == StepType.EVALUATE:
        last_eval_confidence = step.full_output.get('confidence_score', 0.7)
        break

# Step 2: Điều chỉnh dựa trên verification (nếu có)
final_confidence = last_eval_confidence

if verification and not verification.passed:
    final_confidence *= 0.8  # Giảm 20% nếu verification failed

# Ví dụ:
# - Evaluation confidence = 0.85
# - Verification passed = True
# → Final confidence = 0.85

# - Evaluation confidence = 0.85
# - Verification passed = False (có hallucination)
# → Final confidence = 0.85 * 0.8 = 0.68
```

#### 📋 Confidence Interpretation

| Confidence | Interpretation | Recommended Action |
|------------|----------------|-------------------|
| **0.9 - 1.0** | Rất cao | Tin tưởng hoàn toàn |
| **0.7 - 0.9** | Cao | Tin tưởng, có thể verify manual |
| **0.5 - 0.7** | Trung bình | Cần kiểm tra lại |
| **0.3 - 0.5** | Thấp | Không đủ thông tin, cần research thêm |
| **0.0 - 0.3** | Rất thấp | Không nên sử dụng, thiếu data |

#### 🔧 Factors ảnh hưởng Confidence

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                    FACTORS AFFECTING CONFIDENCE                              │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│  📈 TĂNG CONFIDENCE                    📉 GIẢM CONFIDENCE                   │
│  ─────────────────                    ────────────────                      │
│  ✓ Nhiều articles trực tiếp           ✗ Ít hoặc không có articles          │
│  ✓ Articles có nội dung đầy đủ        ✗ Articles thiếu nội dung            │
│  ✓ Entities đúng loại                 ✗ Entities không liên quan           │
│  ✓ Relationships rõ ràng              ✗ Không có relationships             │
│  ✓ Direct fetch thành công            ✗ Direct fetch fail                  │
│  ✓ Verification passed                ✗ Verification failed                │
│  ✓ Không có hallucinations            ✗ Phát hiện hallucinations           │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 8. FINAL OUTPUT

### 📤 AgenticQueryResult

```python
@dataclass
class AgenticQueryResult:
    # Core
    query: str          # "Tuổi nghỉ hưu của người lao động là bao nhiêu?"
    answer: str         # "Theo Điều 169 BLLĐ 2019 [1], tuổi nghỉ hưu..."
    citations: List[Citation]  # [{id, article_number, law_name, ...}]
    
    # Quality
    confidence: float   # 0.85
    
    # Transparency
    thinking: str       # Gemini thinking process
    reasoning_trace: List[ReasoningStep]  # Tất cả các steps
    
    # Meta
    iterations_used: int  # 2
    trace_file: str     # "outputs/traces/query_20260210_123456.json"
    
    metadata: {
        "model": "gemini-3-pro-preview",
        "total_time": 18.5,  # seconds
        "total_entities": 12,
        "total_articles": 5,
        "verification_passed": True,
        "timestamp": "2026-02-10T10:30:00"
    }
```

### 📊 Reasoning Trace Structure

```python
reasoning_trace = [
    ReasoningStep {
        step_name: "Query Analysis & Planning",
        step_type: StepType.PLANNING,
        input_summary: "Question: Tuổi nghỉ hưu...",
        output_summary: "Intent: factual, Complexity: moderate",
        full_output: {QueryPlan},
        duration_ms: 1200
    },
    ReasoningStep {
        step_name: "Context Retrieval (Iteration 1)",
        step_type: StepType.RETRIEVE,
        input_summary: "Keywords: nghỉ hưu, tuổi lao động",
        output_summary: "Found 8 entities, 3 articles",
        full_output: {...},
        duration_ms: 2500
    },
    ReasoningStep {
        step_name: "Context Evaluation (Iteration 1)",
        step_type: StepType.EVALUATE,
        input_summary: "Entities: 8, Articles: 3",
        output_summary: "Confidence: 0.45, Sufficient: False",
        full_output: {ContextEvaluation},
        duration_ms: 1800
    },
    # ... more steps
    ReasoningStep {
        step_name: "Response Generation",
        step_type: StepType.GENERATE,
        input_summary: "Context: 12 entities, 5 articles",
        output_summary: "Generated 450 word answer with 3 citations",
        full_output: {DraftResponse},
        duration_ms: 8500
    },
    ReasoningStep {
        step_name: "Self-Reflection & Verification",
        step_type: StepType.REFLECT,
        input_summary: "Verifying answer with 3 citations",
        output_summary: "Passed: True, 0 issues",
        full_output: {VerificationResult},
        duration_ms: 3200
    }
]
```

---

## 9. CÁC CASE STUDIES

### 📌 Case 1: Simple Factual Question

**Question**: "Tuổi nghỉ hưu của nam giới là bao nhiêu?"

```
STEP 1: Planning
├── Intent: factual
├── Complexity: simple
├── Strategy: entity_focused
└── Keywords: ["tuổi nghỉ hưu", "nam giới", "người lao động"]

STEP 2: Reasoning Loop (1 iteration)
├── Retrieve: 5 entities, 2 articles (Điều 169)
├── Evaluate: confidence=0.85, sufficient=true
└── Decision: PROCEED (không cần iteration 2)

STEP 3: Generate
├── Answer: "Theo Điều 169 BLLĐ 2019 [1], tuổi nghỉ hưu của nam giới là 62 tuổi..."
└── Citations: [Điều 169 - Tuổi nghỉ hưu]

STEP 4: Reflect
└── Passed: true (0 issues)

Total time: ~12s
```

---

### 📌 Case 2: Complex Multi-part Question

**Question**: "Quyền và nghĩa vụ của người lao động khi đơn phương chấm dứt hợp đồng lao động?"

```
STEP 1: Planning
├── Intent: multi_part
├── Complexity: complex
├── Strategy: hybrid
├── Sub-questions:
│   ├── "Người lao động có quyền gì khi đơn phương chấm dứt HĐLĐ?"
│   └── "Người lao động có nghĩa vụ gì khi đơn phương chấm dứt HĐLĐ?"
└── Keywords: ["đơn phương chấm dứt", "quyền", "nghĩa vụ", "người lao động", "hợp đồng lao động"]

STEP 2: Reasoning Loop (2 iterations)
├── Iteration 1:
│   ├── Retrieve: 8 entities, 2 articles (Điều 35)
│   ├── Evaluate: confidence=0.45, sufficient=false
│   ├── Missing: "Thiếu điều luật về nghĩa vụ, trách nhiệm khi vi phạm"
│   ├── Direct Fetch: Điều 35, Điều 40
│   └── Refine keywords: +["Điều 35", "Điều 40", "vi phạm", "bồi thường"]
│
└── Iteration 2:
    ├── Retrieve: +4 entities, +2 articles (Điều 40, 41)
    ├── Evaluate: confidence=0.82, sufficient=true
    └── Decision: PROCEED

STEP 3: Generate
├── Answer: "
│   **1. Quyền của người lao động:**
│   Theo Điều 35 BLLĐ 2019 [1], người lao động có quyền đơn phương chấm dứt HĐLĐ...
│   
│   **2. Nghĩa vụ của người lao động:**
│   - Báo trước cho người sử dụng lao động [1]
│   - Bồi thường nếu vi phạm thời hạn báo trước [2]
│   ..."
└── Citations: 4 điều luật

STEP 4: Reflect
├── Check: Claims vs Citations
└── Passed: true (minor issues: thiếu một số trường hợp ngoại lệ)

Total time: ~25s
```

---

### 📌 Case 3: Non-Legal Question (Routing)

**Question**: "Xin chào, bạn có thể giúp gì?"

```
STEP 0: Routing
├── is_legal_question: false
├── non_legal_category: greeting
└── non_legal_response: "Xin chào! Tôi là trợ lý pháp luật Việt Nam. 
    Tôi có thể giúp bạn tra cứu:
    - Bộ luật Lao động 2019
    - Luật Doanh nghiệp 2020
    - Luật Hôn nhân và Gia đình 2014
    - Và nhiều văn bản pháp luật khác...
    
    Bạn cần tìm hiểu về vấn đề gì?"

⚡ SKIP: Steps 1-4 (không cần RAG pipeline)

Total time: ~1s
```

---

### 📌 Case 4: Question với Article Reference

**Question**: "Điều 134 Bộ luật Hình sự 2015 quy định về tội gì?"

```
STEP 1: Planning
├── Intent: definitional
├── Complexity: simple
├── Strategy: article_direct
└── Keywords: ["Điều 134", "Bộ luật Hình sự 2015"]

STEP 2: Reasoning Loop
├── P1 FIX: Early Article Detection
│   └── Detected: Điều 134 - Bộ luật Hình sự 2015
│
├── Early Direct Fetch:
│   └── Fetched: Điều 134 (Tội cố ý gây thương tích...)
│
├── Evaluate: confidence=0.95, sufficient=true
└── Decision: PROCEED (skip normal retrieval)

STEP 3: Generate
├── Answer: "Điều 134 Bộ luật Hình sự 2015 [1] quy định về **Tội cố ý gây thương tích 
│           hoặc gây tổn hại cho sức khỏe của người khác**..."
└── Citations: [Điều 134 - BLHS 2015]

Total time: ~8s (fast due to direct fetch)
```

---

### 📌 Case 5: Insufficient Context

**Question**: "Quy định về trí tuệ nhân tạo trong pháp luật Việt Nam?"

```
STEP 1: Planning
├── Intent: factual
├── Complexity: moderate
└── Keywords: ["trí tuệ nhân tạo", "AI", "công nghệ"]

STEP 2: Reasoning Loop
├── Iteration 1:
│   ├── Retrieve: 2 entities (không trực tiếp liên quan)
│   ├── Evaluate: confidence=0.15, sufficient=false
│   ├── Missing: "Không tìm thấy điều luật cụ thể về AI"
│   └── Refine: +["công nghệ thông tin", "dữ liệu", "bảo mật"]
│
└── Iteration 2:
    ├── Retrieve: +3 entities (vẫn không trực tiếp)
    ├── Evaluate: confidence=0.25, sufficient=false
    └── Decision: PROCEED (max iterations reached)

STEP 3: Generate
├── Answer: "Hiện tại, trong Knowledge Graph pháp luật của tôi **chưa có điều luật 
│           cụ thể quy định trực tiếp về trí tuệ nhân tạo (AI)**.
│           
│           Tuy nhiên, một số quy định liên quan có thể áp dụng:
│           - Luật An toàn thông tin mạng 2015 [1]
│           - Nghị định về bảo vệ dữ liệu cá nhân...
│           
│           **Lưu ý**: Việt Nam đang xây dựng khung pháp lý cho AI."
└── Note: Câu trả lời thành thật về limitations

Total time: ~20s
```

---

## 📈 THỐNG KÊ HIỆU SUẤT

| Loại câu hỏi | LLM Calls | Thời gian | Tokens (ước tính) |
|--------------|-----------|-----------|-------------------|
| Non-legal (routing) | 1 | ~1s | ~500 |
| Simple factual | 4 | ~12s | ~3,000 |
| Moderate | 5-6 | ~18s | ~5,000 |
| Complex | 6-8 | ~25s | ~8,000 |
| With self-reflection | +1 | +3-5s | +1,500 |

---

## 🔧 CẤU HÌNH

### File: config/settings.yaml

```yaml
agentic:
  # Reasoning loop
  max_iterations: 2
  confidence_threshold: 0.7
  skip_self_reflection: false  # Set true để tiết kiệm ~60s
  
  # Models (có thể dùng mixed models)
  models:
    planner: "gemini-2.5-flash"       # Fast, cheap
    evaluator: "gemini-2.5-flash"     # Fast, cheap
    generator: "gemini-3-pro-preview" # Best quality + thinking
    reflector: "gemini-2.5-flash"     # Fast
    entity_selector: "gemini-2.5-flash"
  
  # Thinking
  thinking:
    level: "high"  # low | high
    show_thinking: true
  
  # Streaming
  streaming:
    enabled: true
  
  # Trace
  trace:
    save_to_file: true
    output_dir: "outputs/traces"
```

---

## 📚 FILES REFERENCE

| Component | File |
|-----------|------|
| Engine (orchestrator) | `query/agentic/engine.py` |
| Planner | `query/agentic/planner.py` |
| Reasoning Loop | `query/agentic/reasoning_loop.py` |
| Context Retriever | `query/context_retriever.py` |
| Context Evaluator | `query/agentic/context_evaluator.py` |
| Citation Generator | `query/agentic/citation_generator.py` |
| Self Reflector | `query/agentic/self_reflector.py` |
| Data Types | `query/agentic/data_types.py` |
| Prompts | `query/agentic/prompts.py` |

---

## 📝 CHANGELOG (March 2026)

### 🐛 Bug Fixes

#### 1. ⭐ 241-Article Bug — 3-Layer Direct Article Cap
**Vấn đề:** LLM có thể liệt kê 241 `direct_article_requests` (toàn bộ điều luật của 1 văn bản), gây quá tải.

**Fix (3 layers):**
| Layer | File | Cap | Mô tả |
|-------|------|-----|-------|
| 1. Prompt instruction | `prompts.py` | 10 | `"direct_article_requests TỐI ĐA 10 điều luật"` + anti-dump |
| 2. Code hard-cap | `context_evaluator.py` | 10 | `MAX_DIRECT_REQUESTS = 10` trong `_dict_to_evaluation()` |
| 3. Safety net | `reasoning_loop.py` | 15 | `HARD_CAP = 15` trong `_fetch_direct_articles()` |

#### 2. ⭐ RETRIEVE Failure — Law-Name Shortcut + Score-based Pre-filter
**Vấn đề:** Câu hỏi về Luật GDĐH không tìm được điều luật vì:
- (A) Entity name collision — entity cùng tên "Cơ sở giáo dục đại học" từ nhiều luật khác nhau
- (B) Không có law-level entity trong cache (VAN_BAN_GOC bị filter ra)
- (C) Boolean pre-filter không phân biệt được entities cùng tên

**Fix:**
1. **Score-based pre-filter** trong `_llm_entity_extraction()`: name=+3, source_ids=+2, desc=+1 (thay boolean match)
2. **Law grouping** trong LLM entity selection prompt: entities grouped by `"### Từ văn bản: X"`
3. **Law-name shortcut** trong `retrieve_local()` và `retrieve_global()`: nếu keywords khớp tên luật → gọi `search_articles_by_law_name()` trực tiếp, bypass entity selection

#### 3. Score Normalization Bug
**Vấn đề:** `search_articles_by_law_name()` trả về scores 20-40+ (bigram+title bonus). Chia cho 10 → scores > 1.0, phá vỡ sort/filter.

**Fix:** `min(raw_score / 20.0, 0.95)` thay vì `score / 10.0`

#### 4. Evaluator Crash → Graceful Fallback
**Vấn đề:** `evaluate()` throw `RuntimeError` khi LLM fail, crash toàn bộ pipeline.

**Fix:** Thay `raise RuntimeError` bằng `return _fallback_evaluation(context), _fallback_step(str(e))`

#### 5. `article_direct` Strategy Handler
**Vấn đề:** Strategy `article_direct` từ planner không có handler riêng trong `reasoning_loop.py _retrieve()`, fall-through sang hybrid default.

**Fix:** Thêm handler: `retrieve_hybrid(all_keywords, all_keywords)`

### 📊 Files Changed

| File | Thay đổi |
|------|---------|
| `query/agentic/prompts.py` | Thêm cap 10 + anti-dump instruction |
| `query/agentic/context_evaluator.py` | MAX_DIRECT_REQUESTS=10 + graceful fallback |
| `query/agentic/reasoning_loop.py` | HARD_CAP=15 + article_direct handler |
| `query/context_retriever.py` | Score-based pre-filter + law grouping + law-name shortcut + score normalization |
| `frontend/src/components/ChatArea.jsx` | Example questions updated cho GDĐH |

*Document version: 1.0 - Created: 2026-02-10*
