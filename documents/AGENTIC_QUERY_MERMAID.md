# Agentic Query Pipeline - Mermaid Diagram

## Tổng quan

Hệ thống Agentic Query Engine thực hiện quy trình suy luận để trả lời câu hỏi pháp luật Việt Nam với các bước:

1. **Query Planning** - Phân tích câu hỏi
2. **Reasoning Loop** - Vòng lặp retrieval-evaluate-decide
3. **Response Generation** - Sinh câu trả lời với citations
4. **Self-Reflection** - Kiểm tra hallucination

---

## Flowchart Tổng Quan

```mermaid
flowchart TB
    subgraph INPUT["📥 INPUT"]
        Q[/"Câu hỏi người dùng"/]
    end

    subgraph STEP1["🎯 STEP 1: Query Analysis & Planning"]
        direction TB
        QP[QueryPlanner]
        QP --> IS_LEGAL{Câu hỏi<br/>pháp luật?}
        IS_LEGAL -->|Không| NON_LEGAL["🔀 Route to Non-Legal Handler<br/>(greeting, math, chitchat...)"]
        IS_LEGAL -->|Có| EXTRACT["Trích xuất:<br/>• Intent<br/>• Complexity<br/>• Keywords<br/>• Retrieval Strategy"]
    end

    subgraph STEP2["🔄 STEP 2: Reasoning Loop"]
        direction TB
        LOOP_START((Iteration i))
        RETRIEVE["🔍 RETRIEVE<br/>Context Retriever"]
        EVALUATE["📊 EVALUATE<br/>Context Evaluator"]
        DECIDE{Confidence<br/>>= threshold?}
        REFINE["🔧 REFINE<br/>Keywords Refinement"]
        MAX_ITER{i >= max<br/>iterations?}
        
        LOOP_START --> RETRIEVE
        RETRIEVE --> EVALUATE
        EVALUATE --> DECIDE
        DECIDE -->|Không| MAX_ITER
        MAX_ITER -->|Không| REFINE
        REFINE --> LOOP_START
        MAX_ITER -->|Có| PROCEED
        DECIDE -->|Có| PROCEED((Proceed))
    end

    subgraph STEP3["✍️ STEP 3: Response Generation"]
        direction TB
        GEN[CitationResponseGenerator]
        THINK["💭 Native Thinking<br/>(Gemini 3 Pro)"]
        CITE["📚 Generate Citations<br/>[1], [2], [3]..."]
        DRAFT["Draft Response"]
        
        GEN --> THINK
        THINK --> CITE
        CITE --> DRAFT
    end

    subgraph STEP4["🔍 STEP 4: Self-Reflection"]
        direction TB
        REFLECT[SelfReflector]
        CHECK["Kiểm tra:<br/>• Hallucination<br/>• Incorrect Citation<br/>• Wrong Numbers<br/>• Incomplete"]
        PASS{Passed?}
        REFINE_ANS["Refine Answer"]
        FINAL_ANS["Final Answer"]
        
        REFLECT --> CHECK
        CHECK --> PASS
        PASS -->|Có issues| REFINE_ANS
        REFINE_ANS --> FINAL_ANS
        PASS -->|Passed| FINAL_ANS
    end

    subgraph OUTPUT["📤 OUTPUT"]
        RESULT[/"AgenticQueryResult<br/>• answer<br/>• citations<br/>• confidence<br/>• trace"/]
    end

    Q --> QP
    NON_LEGAL --> OUTPUT
    EXTRACT --> LOOP_START
    PROCEED --> GEN
    DRAFT --> REFLECT
    FINAL_ANS --> RESULT

    style INPUT fill:#e1f5fe,stroke:#01579b
    style STEP1 fill:#fff3e0,stroke:#e65100
    style STEP2 fill:#e8f5e9,stroke:#2e7d32
    style STEP3 fill:#fce4ec,stroke:#c2185b
    style STEP4 fill:#f3e5f5,stroke:#7b1fa2
    style OUTPUT fill:#e1f5fe,stroke:#01579b
```

---

## Chi Tiết Từng Step

### Step 1: Query Analysis & Planning (QueryPlanner)

```mermaid
flowchart TB
    subgraph PLANNER["🎯 QueryPlanner"]
        direction TB
        INPUT_Q[/"Câu hỏi"/]
        
        subgraph ANALYSIS["Phân tích câu hỏi"]
            LLM_CALL["Gọi Gemini LLM<br/>(QUERY_ANALYSIS_PROMPT)"]
            PARSE["Parse JSON Response"]
        end
        
        subgraph ROUTING["Routing Decision"]
            IS_LEGAL{is_legal_question?}
            
            subgraph NON_LEGAL_PATH["Non-Legal Path"]
                CATEGORY["Phân loại:<br/>• greeting<br/>• general_knowledge<br/>• math<br/>• chitchat<br/>• personal<br/>• coding"]
                DIRECT_RESP["Direct Response<br/>(1 LLM call)"]
            end
            
            subgraph LEGAL_PATH["Legal Path"]
                INTENT["Intent:<br/>• factual<br/>• procedural<br/>• comparative<br/>• definitional<br/>• conditional<br/>• multi_part"]
                COMPLEXITY["Complexity:<br/>• simple<br/>• moderate<br/>• complex"]
                STRATEGY["Strategy:<br/>• entity_focused<br/>• relationship_focused<br/>• hybrid<br/>• article_direct"]
                KEYWORDS["Keywords:<br/>• high_level<br/>• low_level"]
            end
        end
        
        OUTPUT_PLAN[/"QueryPlan"/]
    end
    
    INPUT_Q --> LLM_CALL
    LLM_CALL --> PARSE
    PARSE --> IS_LEGAL
    IS_LEGAL -->|false| CATEGORY
    CATEGORY --> DIRECT_RESP
    DIRECT_RESP --> OUTPUT_PLAN
    IS_LEGAL -->|true| INTENT
    INTENT --> COMPLEXITY
    COMPLEXITY --> STRATEGY
    STRATEGY --> KEYWORDS
    KEYWORDS --> OUTPUT_PLAN

    style PLANNER fill:#fff3e0,stroke:#e65100
    style NON_LEGAL_PATH fill:#ffebee,stroke:#c62828
    style LEGAL_PATH fill:#e8f5e9,stroke:#2e7d32
```

---

### Step 2: Reasoning Loop (Chi tiết)

```mermaid
flowchart TB
    subgraph REASONING_LOOP["🔄 Reasoning Loop"]
        direction TB
        
        START((Start<br/>iteration=1))
        
        subgraph RETRIEVE_STEP["🔍 RETRIEVE Step"]
            direction LR
            P1["P1: Early Article Fetch<br/>(explicit refs in query)"]
            KEYWORDS_IN[/"current_keywords"/]
            
            subgraph RETRIEVER["ContextRetriever"]
                ENTITY_CACHE["Entity Cache<br/>(All entities from Neo4j)"]
                LLM_SELECT["LLM Entity Selection<br/>(Gemini selects relevant entities)"]
                NEO4J["Neo4j Graph<br/>• Get Relationships<br/>• Get Articles"]
            end
            
            CONTEXT_OUT[/"AccumulatedContext<br/>• entities<br/>• relationships<br/>• articles"/]
        end
        
        subgraph EVALUATE_STEP["📊 EVALUATE Step"]
            direction TB
            CTX_IN[/"AccumulatedContext"/]
            EVAL_LLM["Gọi Gemini LLM<br/>(CONTEXT_EVALUATION_PROMPT)"]
            
            subgraph METRICS["Đánh giá Coverage"]
                ENT_COV["Entity Coverage"]
                ART_COV["Article Coverage"]
                REL_COV["Relationship Coverage"]
                CONF["Confidence Score"]
            end
            
            DIRECT_REQ["Direct Article Requests<br/>(nếu cần điều luật cụ thể)"]
            
            EVAL_OUT[/"ContextEvaluation<br/>• confidence_score<br/>• is_sufficient<br/>• missing_info<br/>• suggestions"/]
        end
        
        subgraph DECIDE_STEP["⚖️ DECIDE Step"]
            CONF_CHECK{confidence >= threshold<br/>(default: 0.7)?}
            ITER_CHECK{iteration >= max_iterations<br/>(default: 2)?}
        end
        
        subgraph REFINE_STEP["🔧 REFINE Step"]
            MISSING[/"missing_info<br/>suggestions"/]
            REFINE_LLM["Gọi Gemini LLM<br/>(KEYWORD_REFINEMENT_PROMPT)"]
            NEW_KW[/"refined_keywords"/]
        end
        
        subgraph DIRECT_FETCH["📄 Direct Article Fetch"]
            REQ_LIST[/"article_requests"/]
            JSON_LOAD["Load từ JSON files<br/>(data/raw/)"]
            ARTICLES[/"Direct Articles"/]
        end
        
        PROCEED((Proceed to<br/>Generate))
        
        START --> P1
        P1 --> KEYWORDS_IN
        KEYWORDS_IN --> ENTITY_CACHE
        ENTITY_CACHE --> LLM_SELECT
        LLM_SELECT --> NEO4J
        NEO4J --> CONTEXT_OUT
        CONTEXT_OUT --> CTX_IN
        CTX_IN --> EVAL_LLM
        EVAL_LLM --> METRICS
        METRICS --> CONF
        EVAL_LLM --> DIRECT_REQ
        DIRECT_REQ --> REQ_LIST
        REQ_LIST --> JSON_LOAD
        JSON_LOAD --> ARTICLES
        ARTICLES --> CONTEXT_OUT
        CONF --> EVAL_OUT
        EVAL_OUT --> CONF_CHECK
        CONF_CHECK -->|Có| PROCEED
        CONF_CHECK -->|Không| ITER_CHECK
        ITER_CHECK -->|Có| PROCEED
        ITER_CHECK -->|Không| MISSING
        MISSING --> REFINE_LLM
        REFINE_LLM --> NEW_KW
        NEW_KW -->|"iteration++"| KEYWORDS_IN
    end

    style REASONING_LOOP fill:#e8f5e9,stroke:#2e7d32
    style RETRIEVE_STEP fill:#e3f2fd,stroke:#1565c0
    style EVALUATE_STEP fill:#fff8e1,stroke:#f57f17
    style DECIDE_STEP fill:#fce4ec,stroke:#c2185b
    style REFINE_STEP fill:#f3e5f5,stroke:#7b1fa2
    style DIRECT_FETCH fill:#e0f2f1,stroke:#00695c
```

---

### Step 3: Response Generation (CitationResponseGenerator)

```mermaid
flowchart TB
    subgraph GENERATOR["✍️ CitationResponseGenerator"]
        direction TB
        
        INPUT_CTX[/"AccumulatedContext<br/>• entities<br/>• articles<br/>• relationships"/]
        QUESTION[/"Question"/]
        
        subgraph PROMPT_BUILD["Build Prompt"]
            FORMAT_ART["Format Articles<br/>với IDs"]
            FORMAT_ENT["Format Entities"]
            FORMAT_REL["Format Relationships"]
            SIMPLE_P["SIMPLE_CITATION_PROMPT<br/>(faster)"]
            COMPLEX_P["CITATION_RESPONSE_PROMPT<br/>(full reasoning)"]
        end
        
        subgraph LLM_CALL["Gemini API Call"]
            NEW_API{Gemini 3 Pro?}
            THINKING["🧠 Native Thinking<br/>(thinking_level: high)"]
            LEGACY["Legacy API<br/>(Gemini 2.x)"]
            STREAMING["Streaming Response<br/>• on_thinking callback<br/>• on_text callback"]
        end
        
        subgraph PARSE_RESP["Parse Response"]
            JSON_PARSE["Parse JSON"]
            EXTRACT_THINK["Extract Thinking"]
            EXTRACT_ANS["Extract Answer"]
            EXTRACT_CIT["Extract Citations"]
        end
        
        subgraph VALIDATE["Validate Citations"]
            MATCH_ART["Match với<br/>Context Articles"]
            FILL_CONTENT["Fill full_content"]
            DEDUP["Deduplicate"]
        end
        
        OUTPUT_DRAFT[/"DraftResponse<br/>• answer_text<br/>• citations[]<br/>• thinking"/]
    end
    
    INPUT_CTX --> FORMAT_ART
    QUESTION --> SIMPLE_P
    FORMAT_ART --> SIMPLE_P
    FORMAT_ENT --> COMPLEX_P
    FORMAT_REL --> COMPLEX_P
    SIMPLE_P --> NEW_API
    COMPLEX_P --> NEW_API
    NEW_API -->|Có| THINKING
    NEW_API -->|Không| LEGACY
    THINKING --> STREAMING
    LEGACY --> STREAMING
    STREAMING --> JSON_PARSE
    JSON_PARSE --> EXTRACT_THINK
    EXTRACT_THINK --> EXTRACT_ANS
    EXTRACT_ANS --> EXTRACT_CIT
    EXTRACT_CIT --> MATCH_ART
    MATCH_ART --> FILL_CONTENT
    FILL_CONTENT --> DEDUP
    DEDUP --> OUTPUT_DRAFT

    style GENERATOR fill:#fce4ec,stroke:#c2185b
    style PROMPT_BUILD fill:#e3f2fd,stroke:#1565c0
    style LLM_CALL fill:#fff3e0,stroke:#e65100
    style PARSE_RESP fill:#e8f5e9,stroke:#2e7d32
    style VALIDATE fill:#f3e5f5,stroke:#7b1fa2
```

---

### Step 4: Self-Reflection (SelfReflector)

```mermaid
flowchart TB
    subgraph REFLECTOR["🔍 SelfReflector"]
        direction TB
        
        INPUT_DRAFT[/"DraftResponse"/]
        INPUT_CTX[/"AccumulatedContext"/]
        
        subgraph PROMPT["Build Verification Prompt"]
            FORMAT_CITED["Format Cited Articles<br/>(full content)"]
            REFLECT_PROMPT["SELF_REFLECTION_PROMPT"]
        end
        
        subgraph LLM_CHECK["LLM Verification"]
            CALL_LLM["Gọi Gemini LLM"]
            PARSE_JSON["Parse JSON Response"]
        end
        
        subgraph ISSUE_TYPES["4 Loại Issue Kiểm Tra"]
            HALL["🚨 HALLUCINATION<br/>Claim bịa đặt không có<br/>trong điều luật"]
            INCOR["⚠️ INCORRECT_CITATION<br/>Trích dẫn sai số điều<br/>hoặc nội dung"]
            WRONG["⚠️ WRONG_NUMBER<br/>Số liệu (ngày, %, tiền)<br/>sai so với điều luật"]
            INCOMP["📋 INCOMPLETE<br/>Thiếu thông tin quan trọng<br/>mà câu hỏi yêu cầu"]
        end
        
        subgraph SEVERITY["Severity Levels"]
            MAJOR["🔴 major<br/>(hallucination, wrong numbers)"]
            MINOR["🟡 minor<br/>(incomplete)"]
        end
        
        subgraph DECISION["Decision"]
            PASSED{passed?}
            REFINE_ANS["Refine Answer<br/>(nếu có issue nhẹ)"]
            KEEP_ANS["Keep Original"]
            FLAG["Flag Issues<br/>(cho user biết)"]
        end
        
        OUTPUT_VER[/"VerificationResult<br/>• passed<br/>• issues[]<br/>• refined_answer<br/>• reflection_reasoning"/]
    end
    
    INPUT_DRAFT --> FORMAT_CITED
    INPUT_CTX --> FORMAT_CITED
    FORMAT_CITED --> REFLECT_PROMPT
    REFLECT_PROMPT --> CALL_LLM
    CALL_LLM --> PARSE_JSON
    PARSE_JSON --> HALL
    PARSE_JSON --> INCOR
    PARSE_JSON --> WRONG
    PARSE_JSON --> INCOMP
    HALL --> MAJOR
    INCOR --> MAJOR
    WRONG --> MAJOR
    INCOMP --> MINOR
    MAJOR --> PASSED
    MINOR --> PASSED
    PASSED -->|true| KEEP_ANS
    PASSED -->|false, minor| REFINE_ANS
    PASSED -->|false, major| FLAG
    KEEP_ANS --> OUTPUT_VER
    REFINE_ANS --> OUTPUT_VER
    FLAG --> OUTPUT_VER

    style REFLECTOR fill:#f3e5f5,stroke:#7b1fa2
    style ISSUE_TYPES fill:#ffebee,stroke:#c62828
    style SEVERITY fill:#fff3e0,stroke:#e65100
    style DECISION fill:#e8f5e9,stroke:#2e7d32
```

---

## Sequence Diagram - Toàn Bộ Flow

```mermaid
sequenceDiagram
    autonumber
    participant User as 👤 User
    participant Engine as 🤖 AgenticQueryEngine
    participant Planner as 🎯 QueryPlanner
    participant Loop as 🔄 ReasoningLoop
    participant Retriever as 🔍 ContextRetriever
    participant Evaluator as 📊 ContextEvaluator
    participant Generator as ✍️ CitationResponseGenerator
    participant Reflector as 🔍 SelfReflector
    participant Neo4j as 🗄️ Neo4j
    participant Gemini as 🧠 Gemini API

    User->>Engine: query(question)
    
    rect rgb(255, 243, 224)
        Note over Engine,Planner: Step 1: Query Analysis & Planning
        Engine->>Planner: plan(question)
        Planner->>Gemini: QUERY_ANALYSIS_PROMPT
        Gemini-->>Planner: QueryPlan (intent, keywords, strategy)
        Planner-->>Engine: QueryPlan
        
        alt Non-Legal Question
            Engine-->>User: Direct Response (1 LLM call)
        end
    end
    
    rect rgb(232, 245, 233)
        Note over Engine,Evaluator: Step 2: Reasoning Loop
        Engine->>Loop: run(question, plan)
        
        loop iteration = 1 to max_iterations
            Loop->>Retriever: retrieve(keywords, strategy)
            Retriever->>Neo4j: Entity Cache Query
            Neo4j-->>Retriever: All Entities
            Retriever->>Gemini: LLM Entity Selection
            Gemini-->>Retriever: Selected Entities
            Retriever->>Neo4j: Get Relationships & Articles
            Neo4j-->>Retriever: Context
            Retriever-->>Loop: AccumulatedContext
            
            Loop->>Evaluator: evaluate(question, context)
            Evaluator->>Gemini: CONTEXT_EVALUATION_PROMPT
            Gemini-->>Evaluator: ContextEvaluation
            Evaluator-->>Loop: confidence, missing_info
            
            alt confidence >= threshold OR max_iterations
                Loop-->>Engine: Final Context
            else Need more context
                Loop->>Gemini: KEYWORD_REFINEMENT_PROMPT
                Gemini-->>Loop: Refined Keywords
                Note over Loop: Continue to next iteration
            end
        end
    end
    
    rect rgb(252, 228, 236)
        Note over Engine,Generator: Step 3: Response Generation
        Engine->>Generator: generate(question, context)
        Generator->>Gemini: CITATION_RESPONSE_PROMPT<br/>(with native thinking)
        Gemini-->>Generator: thinking + answer + citations
        Generator-->>Engine: DraftResponse
    end
    
    rect rgb(243, 229, 245)
        Note over Engine,Reflector: Step 4: Self-Reflection
        Engine->>Reflector: reflect(question, draft, context)
        Reflector->>Gemini: SELF_REFLECTION_PROMPT
        Gemini-->>Reflector: VerificationResult
        
        alt Issues Found
            Reflector-->>Engine: Refined Answer + Issues
        else Passed
            Reflector-->>Engine: Original Answer
        end
    end
    
    Engine-->>User: AgenticQueryResult<br/>(answer, citations, confidence, trace)
```

---

## State Diagram - Trạng Thái Hệ Thống

```mermaid
stateDiagram-v2
    [*] --> Receiving: User gửi câu hỏi
    
    Receiving --> Planning: Bắt đầu xử lý
    
    Planning --> NonLegalRouting: is_legal_question = false
    Planning --> Retrieving: is_legal_question = true
    
    NonLegalRouting --> Done: Direct Response
    
    state ReasoningLoop {
        Retrieving --> Evaluating: Context retrieved
        Evaluating --> Deciding: Evaluation complete
        
        Deciding --> Refining: confidence < threshold<br/>& iteration < max
        Deciding --> Generating: confidence >= threshold<br/>OR iteration >= max
        
        Refining --> Retrieving: New keywords
    }
    
    Generating --> Reflecting: Draft response ready
    Generating --> Done: skip_self_reflection = true
    
    Reflecting --> Done: Verification complete
    
    Done --> [*]: Return AgenticQueryResult
    
    note right of Planning
        QueryPlanner phân tích câu hỏi
        và trích xuất keywords
    end note
    
    note right of ReasoningLoop
        Lặp tối đa 2 iterations
        (configurable via max_iterations)
    end note
    
    note right of Generating
        Sử dụng Gemini 3 Pro
        với native thinking
    end note
```

---

## Component Diagram

```mermaid
graph TB
    subgraph "🤖 AgenticQueryEngine"
        ENGINE[engine.py]
    end
    
    subgraph "📦 Core Components"
        PLANNER[planner.py<br/>QueryPlanner]
        LOOP[reasoning_loop.py<br/>ReasoningLoop]
        EVALUATOR[context_evaluator.py<br/>ContextEvaluator]
        GENERATOR[citation_generator.py<br/>CitationResponseGenerator]
        REFLECTOR[self_reflector.py<br/>SelfReflector]
    end
    
    subgraph "🔍 Retrieval Components"
        RETRIEVER[context_retriever.py<br/>ContextRetriever]
    end
    
    subgraph "📝 Data Types & Prompts"
        TYPES[data_types.py<br/>QueryPlan, Citation,<br/>AccumulatedContext, etc.]
        PROMPTS[prompts.py<br/>QUERY_ANALYSIS_PROMPT,<br/>CONTEXT_EVALUATION_PROMPT,<br/>CITATION_RESPONSE_PROMPT,<br/>SELF_REFLECTION_PROMPT]
    end
    
    subgraph "💾 Storage"
        NEO4J[Neo4jStorage<br/>Graph Database]
        CHROMA[ChromaDBStorage<br/>Vector Database]
        JSON[JSON Files<br/>Article Content]
    end
    
    subgraph "🧠 External APIs"
        GEMINI[Google Gemini API<br/>• gemini-3-pro-preview<br/>• gemini-2.5-flash<br/>• text-embedding-004]
    end
    
    ENGINE --> PLANNER
    ENGINE --> LOOP
    ENGINE --> GENERATOR
    ENGINE --> REFLECTOR
    
    LOOP --> RETRIEVER
    LOOP --> EVALUATOR
    
    PLANNER --> GEMINI
    EVALUATOR --> GEMINI
    GENERATOR --> GEMINI
    REFLECTOR --> GEMINI
    
    RETRIEVER --> NEO4J
    RETRIEVER --> CHROMA
    RETRIEVER --> JSON
    RETRIEVER --> GEMINI
    
    PLANNER --> TYPES
    PLANNER --> PROMPTS
    EVALUATOR --> TYPES
    EVALUATOR --> PROMPTS
    GENERATOR --> TYPES
    GENERATOR --> PROMPTS
    REFLECTOR --> TYPES
    REFLECTOR --> PROMPTS

    style ENGINE fill:#e1f5fe,stroke:#01579b,stroke-width:2px
    style GEMINI fill:#fff3e0,stroke:#e65100,stroke-width:2px
```

---

## Tóm Tắt Luồng Dữ Liệu

| Step | Input | Process | Output |
|------|-------|---------|--------|
| **1. Planning** | `question` | QueryPlanner phân tích intent, complexity, keywords | `QueryPlan` |
| **2a. Retrieve** | `keywords`, `strategy` | ContextRetriever tìm entities, relationships, articles | `AccumulatedContext` |
| **2b. Evaluate** | `question`, `context` | ContextEvaluator đánh giá coverage | `ContextEvaluation` |
| **2c. Decide** | `confidence`, `threshold` | So sánh confidence với threshold | `proceed` / `refine` |
| **2d. Refine** | `missing_info`, `suggestions` | LLM refine keywords | `refined_keywords` |
| **3. Generate** | `question`, `context` | CitationResponseGenerator sinh câu trả lời | `DraftResponse` |
| **4. Reflect** | `question`, `draft`, `context` | SelfReflector kiểm tra hallucination | `VerificationResult` |
| **5. Return** | Tất cả | Combine thành kết quả cuối | `AgenticQueryResult` |

---

## Các Mô Hình LLM Được Sử Dụng

```mermaid
pie title "LLM Model Distribution"
    "gemini-3-pro-preview (Generator)" : 40
    "gemini-2.5-flash (Entity Selector)" : 25
    "gemini-3-pro-preview (Planner)" : 15
    "gemini-3-pro-preview (Evaluator)" : 10
    "gemini-3-pro-preview (Reflector)" : 10
```

| Component | Default Model | Purpose |
|-----------|--------------|---------|
| QueryPlanner | `gemini-3-pro-preview` | Phân tích câu hỏi, routing |
| Entity Selector | `gemini-2.5-flash` | Chọn entities liên quan (fast) |
| ContextEvaluator | `gemini-3-pro-preview` | Đánh giá context |
| CitationResponseGenerator | `gemini-3-pro-preview` | Sinh câu trả lời + thinking |
| SelfReflector | `gemini-3-pro-preview` | Kiểm tra hallucination |
