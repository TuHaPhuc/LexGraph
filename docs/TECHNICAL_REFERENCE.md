# Legal Knowledge Graph & Agentic RAG System

Pipeline trích xuất Knowledge Graph từ văn bản pháp luật Việt Nam + Chatbot pháp luật với Agentic RAG.

---

## Mục lục

- [Tổng quan](#tổng-quan)
- [Kiến trúc hệ thống](#kiến-trúc-hệ-thống)
- [Cấu trúc thư mục chi tiết](#cấu-trúc-thư-mục-chi-tiết)
- [Hướng dẫn thêm file mới](#hướng-dẫn-thêm-file-mới)
- [Cài đặt & Chạy](#cài-đặt--chạy)
- [Data Pipeline: PDF → Neo4j](#data-pipeline-pdf--neo4j-graph)
- [Query System: Agentic RAG](#query-system-agentic-rag)
- [Frontend](#frontend)
- [Configuration](#configuration)
- [Entity & Relationship Types](#entity--relationship-types)
- [API Reference](#api-reference)
- [Troubleshooting](#troubleshooting)
- [References](#references)

---

## Tổng quan

Hệ thống gồm 2 phần chính:

1. **Offline Pipeline** (5 bước): PDF → Metadata → JSON → Batch Extraction → Neo4j Graph  
2. **Online Query** (Agentic RAG): User question → Planning → Retrieval → Reasoning → Streaming Answer

### Đặc điểm chính

- **22 loại Entity** + **25 loại Relationship** đặc thù pháp luật Việt Nam
- **Cấu trúc phân cấp**: VAN_BAN_GOC → CHUONG → DIEU_KHOAN → Entity
- **Dual Storage**: Neo4j Docker Local (graph traversal) + ChromaDB Cloud (vector search)
- **Multi-model Strategy**: Flash-Lite cho planning/evaluation, Gemini 3 Pro cho response generation
- **Streaming UI**: SSE real-time thinking + answer + citations
- **JWT Authentication**: Hỗ trợ user/admin roles
- **PDF Viewer**: Xem trực tiếp điều luật gốc trong PDF khi click citation

### External Services

| Service | Mục đích | Model/Tech |
|---------|----------|------------|
| Vertex AI Batch | Entity extraction (50% discount) | `gemini-2.5-flash` |
| Vertex AI Realtime | Metadata extraction | `gemini-2.0-flash-lite` |
| Google Gemini API | Query system (plan, evaluate, generate) | `flash-lite` + `3-pro-preview` |
| Google Cloud Storage | Batch job I/O staging | Bucket: `vertex-batch-storage-001` |
| Neo4j Docker | Graph database (local) | neo4j:5.26.0 Community |
| ChromaDB Cloud | Vector embeddings | `text-embedding-004` |
| Landing AI | PDF page parsing (cho PDF viewer) | `dpt-1` |

---

## Kiến trúc hệ thống

```
┌─────────────────────────────────────────────────────────────────┐
│                        OFFLINE PIPELINE                         │
│                                                                 │
│  PDF ──→ [Step1] ──→ .meta.json ──→ [Step2] ──→ .json          │
│                                                    │            │
│  [Step3a] ←───── .jsonl ←──────────────────────────┘            │
│      │                                                          │
│      ▼                                                          │
│  [Step3b] ──→ GCS ──→ Vertex AI Batch (gemini-2.5-flash)       │
│                              │                                  │
│                              ▼                                  │
│  [Step4] ←── _parsed.json ←─┘                                  │
│      │                                                          │
│      ▼                                                          │
│  [Step5] ──→ Neo4j Graph + ChromaDB Vectors                    │
└─────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────┐
│                       ONLINE QUERY (Agentic RAG)                │
│                                                                 │
│  User Question                                                  │
│      │                                                          │
│      ▼                                                          │
│  QueryPlanner (flash-lite) → intent, keywords, strategy        │
│      │                                                          │
│      ▼                                                          │
│  ReasoningLoop ×2:                                              │
│    ├─ ContextRetriever (Neo4j + ChromaDB hybrid)                │
│    └─ ContextEvaluator (flash-lite) → confidence ≥ 0.7?        │
│      │                                                          │
│      ▼                                                          │
│  CitationGenerator (gemini-3-pro, thinking: high)               │
│      │  → streaming answer + [1][2] citations                   │
│      ▼                                                          │
│  SelfReflector (flash-lite) → verify accuracy                   │
│      │                                                          │
│      ▼                                                          │
│  SSE Stream → React Frontend                                    │
└─────────────────────────────────────────────────────────────────┘
```

---

## Cấu trúc thư mục chi tiết

```
legal-graph/
│
├── app/                              # ===== WEB BACKEND (FastAPI) =====
│   ├── api.py                        #   Main API: endpoints + SSE streaming (port 8032)
│   ├── auth.py                       #   JWT authentication (user/admin roles)
│   ├── database.py                   #   SQLite: conversations, messages, users, settings
│   ├── pdf_service.py                #   PDF page parsing via Landing AI API
│   ├── pdf_prefetch_service.py       #   Background pre-fetch PDF pages for instant viewing
│   └── static/                       #   Frontend production build (output of `npm run build`)
│
├── frontend/                         # ===== REACT FRONTEND =====
│   ├── src/
│   │   ├── App.jsx                   #   Main app + routing
│   │   ├── api.js                    #   API client (fetch + SSE)
│   │   ├── main.jsx                  #   React entry point
│   │   ├── index.css                 #   Global styles (Tailwind)
│   │   ├── components/
│   │   │   ├── ChatArea.jsx          #   Main chat interface
│   │   │   ├── MessageBubble.jsx     #   Message rendering + citations + thinking display
│   │   │   ├── ReasoningSteps.jsx    #   Agentic reasoning visualization
│   │   │   ├── PdfViewerPanel.jsx    #   PDF citation viewer (split panel)
│   │   │   └── Sidebar.jsx           #   Conversation list + management
│   │   └── pages/
│   │       ├── LoginPage.jsx         #   Login form
│   │       └── AdminPage.jsx         #   Admin settings panel
│   ├── vite.config.js                #   Dev server (port 3032) + proxy → 8032
│   ├── package.json                  #   Dependencies: react, react-markdown, lucide-react
│   ├── tailwind.config.js            #   Tailwind CSS config
│   └── postcss.config.js
│
├── query/                            # ===== QUERY SYSTEM =====
│   ├── agentic/                      #   Agentic RAG pipeline (active system)
│   │   ├── engine.py                 #     Orchestrator: init, run, streaming, save trace
│   │   ├── planner.py                #     Intent/complexity/strategy analysis
│   │   ├── reasoning_loop.py         #     Retrieve → Evaluate → Refine loop (max 2 iterations)
│   │   ├── citation_generator.py     #     Streaming response + [1][2] citation generation
│   │   ├── context_evaluator.py      #     Confidence scoring (threshold: 0.7)
│   │   ├── self_reflector.py         #     Answer verification & fact-checking
│   │   ├── llm_provider.py           #     LLM abstraction (Gemini + Ollama support)
│   │   ├── data_types.py             #     Dataclasses: AgenticQueryResult, QueryPlan, Citation...
│   │   └── prompts.py                #     All LLM prompts for agentic system
│   ├── context_retriever.py          #   Hybrid retrieval (Neo4j graph + ChromaDB vector)
│   ├── keyword_extractor.py          #   Query keyword extraction for search
│   ├── query_engine.py               #   Non-agentic engine (CLI fallback, simpler)
│   ├── prompts.py                    #   Prompts for non-agentic query
│   └── response_generator.py         #   Non-agentic response generation
│
├── storage/                          # ===== STORAGE BACKENDS =====
│   ├── neo4j_storage.py              #   Neo4j CRUD (MERGE semantics, batch UNWIND)
│   ├── chroma_storage.py             #   ChromaDB Cloud vector operations
│   ├── graph_builder.py              #   Graph construction (NetworkX + Neo4j)
│   ├── graph_operations.py           #   Graph traversal utilities
│   ├── pipeline_storage.py           #   Unified storage pipeline (entities + vectors)
│   ├── vector_storage.py             #   Vector storage abstraction
│   ├── summarization.py              #   LLM entity description merging
│   ├── keyed_lock.py                 #   Thread-safe keyed lock for concurrent ops
│   └── base.py                       #   Base storage interface
│
├── extractors/                       # ===== ENTITY EXTRACTION =====
│   ├── entity_extractor.py           #   Gemini-based entity extraction (realtime)
│   └── reference_extractor.py        #   Cross-reference extraction between articles
│
├── utils/                            # ===== UTILITIES =====
│   ├── pdf_parser.py                 #   PyMuPDF text extraction + structure parsing
│   ├── metadata_extractor.py         #   PDF metadata extraction via Gemini
│   ├── batch_extractor.py            #   Vertex AI batch job creation & management
│   ├── batch_parser.py               #   Parse batch JSONL output (delimiter-based)
│   ├── semantic_chunker.py           #   Semantic chunking for long articles
│   ├── gemini_wrapper.py             #   Gemini API wrappers (legacy + new SDK)
│   ├── vertex_client.py              #   Vertex AI client initialization
│   ├── text_utils.py                 #   Vietnamese text normalization
│   └── docx_converter.py             #   DOCX → PDF conversion
│
├── prompts/                          # ===== EXTRACTION PROMPTS =====
│   └── legal_extraction_prompts.py   #   System + user prompts for entity extraction
│                                     #   (delimiter format: <|#|>, <|RECORD|>, <|COMPLETE|>)
│
├── config/                           # ===== CONFIGURATION =====
│   ├── settings.yaml                 #   Agentic RAG config (models, thresholds, streaming)
│   ├── settings.py                   #   Python paths, dataclasses (Gemini, VertexAI, Neo4j...)
│   ├── entity_types.py               #   22 entity types (enum + metadata)
│   ├── relationship_types.py         #   25 relationship types (enum + metadata)
│   ├── dynamic_entity_types.json     #   Runtime entity type extensions
│   └── application_default_credentials.json  # GCP service account (gitignored)
│
├── core/                             # ===== CORE MODULES =====
│   └── document_registry.py          #   Deduplication & processing tracker
│                                     #   (tracks: PARSED → EXTRACTED → GRAPHED phases)
│
├── scripts/                          # ===== SCRIPTS =====
│   ├── pipeline/                     #   5-step extraction pipeline
│   │   ├── step1_extract_metadata.py #     PDF → .meta.json (Gemini flash-lite)
│   │   ├── step2_pdf_to_json.py      #     PDF → structured JSON (PyMuPDF regex)
│   │   ├── step3_create_batch.py     #     Combined: prepare + submit batch
│   │   ├── step3a_prepare_batch.py   #     JSON → JSONL (với cost estimation)
│   │   ├── step3b_submit_batch.py    #     Upload JSONL → GCS → Vertex AI batch
│   │   ├── step4_download_parse.py   #     Download batch output → parsed entities
│   │   └── step5_load_neo4j.py       #     Load entities/relationships → Neo4j (10 phases)
│   ├── tools/                        #   Supporting scripts
│   │   ├── backup_neo4j.py           #     Export Neo4j → JSON backup
│   │   ├── process_uploads.py        #     Master upload pipeline (all steps)
│   │   ├── build_pdf_page_index.py   #     Build article→PDF page mapping
│   │   ├── convert_docx_to_json.py   #     DOCX → JSON conversion
│   │   ├── import_to_neo4j.py        #     Direct import to Neo4j
│   │   ├── load_batch_to_neo4j.py    #     Load batch results to Neo4j
│   │   ├── load_existing_graph.py    #     Load previously exported graph
│   │   ├── parse_pdfs_with_landingai.py  # Parse PDFs via Landing AI
│   │   ├── reparse_all_docx.py       #     Re-parse all DOCX files
│   │   ├── semantic_search_demo.py   #     Demo: ChromaDB semantic search
│   │   ├── verify_pipeline.py        #     Verify pipeline integrity
│   │   └── visualize_graph.py        #     Graph visualization (pyvis/matplotlib)
│   ├── diagnostics/                  #   Quick DB checks
│   │   ├── check_neo4j_stats.py      #     Count nodes/relationships
│   │   ├── check_neo4j_structure.py  #     Verify graph structure
│   │   └── test_neo4j_structure.py   #     Test graph queries
│   ├── deploy/                       #   Deployment files
│   │   ├── legal-graph.service       #     Systemd service file
│   │   └── service.sh                #     Service management script
│   └── docx_parser/                  #   DOCX parser module
│       ├── parser.py                 #     Main DOCX parser
│       ├── extractors.py             #     Content extractors
│       └── patterns.py               #     Regex patterns for DOCX
│
├── data/                             # ===== DATA (Pipeline I/O) =====
│   ├── uploads/                      #   INPUT: Drop files here
│   │   ├── pdf/                      #     Drop PDF files here ← BẮT ĐẦU TỪ ĐÂY
│   │   └── docx/                     #     Drop DOCX files here
│   ├── metadata/                     #   Step 1 output: *.meta.json
│   ├── inputs-append/                #   Step 2 output: structured JSON
│   ├── batch_inputs/                 #   Step 3 output: JSONL + stats
│   ├── batch_outputs/                #   Step 4 output: parsed entities/relationships
│   ├── pdf-cache/                    #   Cache: Landing AI parsed PDF pages
│   ├── pdf-page-index.json           #   Index: article → PDF page mapping
│   └── chat_history.db              #   SQLite: conversations, users, settings
│
├── tests/                            # ===== TESTS =====
│   ├── test_connections.py           #   Test Neo4j/ChromaDB connections
│   ├── test_integrated_pipeline.py   #   End-to-end pipeline test
│   ├── test_neo4j_queries.py         #   Test Neo4j queries
│   ├── test_vertex_batch.py          #   Test Vertex AI batch
│   └── test_vertex_realtime.py       #   Test Vertex AI realtime
│
├── outputs/                          # ===== OUTPUT =====
│   └── traces/                       #   Agentic reasoning traces (JSON)
│
├── logs/                             # ===== LOGS =====
│   ├── backend.log                   #   Backend server logs
│   └── frontend.log                  #   Frontend dev server logs
│
├── backups/                          # ===== BACKUPS =====
│   └── neo4j_backup_*/               #   Neo4j JSON backups
│
├── documents/                        # ===== DOCUMENTATION =====
│   ├── AGENTIC_QUERY_DESIGN.md       #   Agentic RAG architecture design
│   ├── CHROMADB_SETUP.md             #   ChromaDB setup guide
│   ├── PDF_VIEWER_FEATURE.md         #   PDF viewer implementation
│   └── ...                           #   Various design docs & diagrams
│
│── data_evaluation/                  # ===== EVALUATION DATA =====
│   └── all_questions_with_answers_802_sentences.json  # QA test dataset
│
├── main.py                           # Realtime extraction entry point (legacy)
├── run_chat.py                       # Start backend server (port 8032)
├── query_cli.py                      # CLI: non-agentic query
├── query_agentic_cli.py              # CLI: agentic query (with streaming)
├── docker-compose.neo4j.yml          # Neo4j Docker (5.26.0 Community)
├── requirements.txt                  # Python dependencies
├── .env.example                      # Environment variables template
├── .env                              # Actual env vars (gitignored)
├── QUICKSTART.md                     # Deployment guide
└── WORKFLOW.md                       # Pipeline workflow chi tiết
```

---

## Hướng dẫn thêm file mới

### Thêm văn bản pháp luật mới (PDF/DOCX)

Bỏ file vào thư mục tương ứng rồi chạy pipeline:

```bash
# 1. Bỏ file PDF vào:
cp luat-moi.pdf data/uploads/pdf/

# 2. Hoặc bỏ file DOCX vào:
cp luat-moi.docx data/uploads/docx/

# 3. Chạy pipeline 5 bước (xem phần Pipeline bên dưới)
```

### Thêm Entity Type mới

Sửa file `config/entity_types.py`:
1. Thêm enum mới vào class `EntityType`
2. Thêm metadata (description, examples) vào `ENTITY_TYPE_DESCRIPTIONS`
3. Hoặc thêm vào `config/dynamic_entity_types.json` (runtime, không cần restart)

### Thêm Relationship Type mới

Sửa file `config/relationship_types.py`:
1. Thêm enum mới vào class `RelationshipType`
2. Thêm metadata vào `RELATIONSHIP_TYPE_DESCRIPTIONS`

### Thêm API endpoint mới

Sửa file `app/api.py`:
1. Thêm route function (FastAPI decorator)
2. Nếu cần model mới → thêm Pydantic model ở đầu file

### Thêm component Frontend mới

```
frontend/src/components/MyComponent.jsx   ← Component mới
frontend/src/pages/MyPage.jsx             ← Page mới (thêm route trong App.jsx)
```

### Thêm Extraction Prompt mới

Sửa file `prompts/legal_extraction_prompts.py` — chứa system/user prompt templates.

### Thêm script hỗ trợ mới

```
scripts/tools/my_script.py       ← Script tool mới
scripts/diagnostics/my_check.py  ← Script kiểm tra DB mới
```

### Thêm utility function mới

Thêm vào file phù hợp trong `utils/`, hoặc tạo file mới nếu là module độc lập.

### Thêm storage backend mới

Tạo file trong `storage/`, implement interface tương tự `neo4j_storage.py`.

### Tóm tắt nhanh: File nào → Thư mục nào

| Loại file | Thư mục |
|-----------|---------|
| PDF/DOCX văn bản pháp luật | `data/uploads/pdf/` hoặc `data/uploads/docx/` |
| Entity/Relationship type mới | `config/entity_types.py` / `config/relationship_types.py` |
| API endpoint mới | `app/api.py` |
| React component mới | `frontend/src/components/` |
| React page mới | `frontend/src/pages/` (+ route trong `App.jsx`) |
| Extraction prompt | `prompts/legal_extraction_prompts.py` |
| Agentic query logic | `query/agentic/` |
| Pipeline script mới | `scripts/pipeline/` |
| Tool/utility script | `scripts/tools/` |
| Storage backend mới | `storage/` |
| Utility function | `utils/` |
| Test mới | `tests/` |
| Config mới | `config/` |
| Documentation | `documents/` |

---

## Cài đặt & Chạy

### Yêu cầu hệ thống

- Python 3.10+
- Node.js 18+
- Docker (cho Neo4j local)

### 1. Cấu hình lần đầu

```bash
cd /home/anhcuong/legal-graph

# Tạo .env từ template
cp .env.example .env
# Sửa .env:
#   GEMINI_API_KEY=...
#   CHROMA_API_KEY=...
#   CHROMA_TENANT=...
#   NEO4J_URI=bolt://localhost:7687
#   NEO4J_USERNAME=neo4j
#   NEO4J_PASSWORD=legal_graph_2026!

# Cài đặt Python dependencies
source legal-graph/bin/activate
pip install -r requirements.txt

# Cài đặt Frontend dependencies
cd frontend && npm install && cd ..
```

### 2. Khởi động Neo4j Docker

```bash
docker compose -f docker-compose.neo4j.yml up -d

# Kiểm tra Neo4j
curl -s http://localhost:7474 | head -1
# Truy cập Neo4j Browser: http://localhost:7474
```

### 3. Chạy Backend + Frontend

```bash
source legal-graph/bin/activate

# Backend (port 8032)
nohup uvicorn app.api:app --host 0.0.0.0 --port 8032 > logs/backend.log 2>&1 &

# Frontend dev (port 3032)
cd frontend && nohup npm run dev > ../logs/frontend.log 2>&1 &

# Hoặc dùng run_chat.py (tự mở browser)
python run_chat.py
```

### 4. Build Frontend cho Production

```bash
cd frontend && npm run build
# Output → app/static/ → Backend serve trực tiếp tại port 8032
```

### Ports

| Service | Port | Mô tả |
|---------|------|--------|
| Backend (FastAPI) | 8032 | API + static files |
| Frontend (Vite dev) | 3032 | Dev server, proxy `/api` → 8032 |
| Neo4j Browser | 7474 | Graph visualization |
| Neo4j Bolt | 7687 | Database connection |

---

## Data Pipeline: PDF → Neo4j Graph

Xem chi tiết: **[WORKFLOW.md](WORKFLOW.md)**

```
PDF ──→ [Step1] ──→ .meta.json ──→ [Step2] ──→ .json ──→ [Step3a] ──→ .jsonl
                                                                         │
              GCS ←── [Step3b] ←─────────────────────────────────────────┘
               │
        Vertex AI Batch (gemini-2.5-flash)
               │
               ▼
          [Step4] ──→ _parsed.json ──→ [Step5] ──→ Neo4j + ChromaDB
```

### Quick Pipeline

```bash
source legal-graph/bin/activate

# Bước 1: Trích xuất metadata từ PDF (Gemini flash-lite)
python scripts/pipeline/step1_extract_metadata.py

# Bước 2: Parse PDF → JSON cấu trúc (PyMuPDF regex, không dùng LLM)
python scripts/pipeline/step2_pdf_to_json.py

# Bước 3: Tạo & gửi batch job lên Vertex AI (hiện cost estimate)
python scripts/pipeline/step3_create_batch.py --confirm

# Bước 4: Download kết quả khi job xong
python scripts/pipeline/step4_download_parse.py --list          # Xem danh sách jobs
python scripts/pipeline/step4_download_parse.py --job <NAME>    # Download

# Bước 5: Load vào Neo4j (10 phases, idempotent)
python scripts/pipeline/step5_load_neo4j.py --input data/batch_outputs/<job>_parsed.json
```

### Step-by-Step Details

| Step | Script | Input → Output | Model |
|------|--------|----------------|-------|
| 1 | `step1_extract_metadata.py` | `data/uploads/pdf/` → `data/metadata/*.meta.json` | gemini-2.0-flash-lite |
| 2 | `step2_pdf_to_json.py` | PDF + metadata → `data/inputs-append/*.json` | — (regex) |
| 3a | `step3a_prepare_batch.py` | JSON → `data/batch_inputs/*.jsonl` | — |
| 3b | `step3b_submit_batch.py` | JSONL → GCS → Vertex AI | gemini-2.5-flash |
| 4 | `step4_download_parse.py` | GCS → `data/batch_outputs/*_parsed.json` | — |
| 5 | `step5_load_neo4j.py` | parsed JSON → Neo4j graph | — |

### Neo4j Graph Schema

```
(VAN_BAN_GOC) ─[HAS_CHAPTER]→ (CHUONG) ─[HAS_ARTICLE]→ (DIEU_KHOAN)
                                                              ↑
                                                     [EXTRACTED_FROM]
                                                              │
              (Entity_legal_vn:TYPE) ─[RELATION_TYPE]→ (Entity_legal_vn:TYPE)
```

**MERGE semantics**: Chạy lại bao nhiêu lần cũng an toàn — descriptions/source_ids được merge, không duplicate.

---

## Query System: Agentic RAG

### Pipeline

```
User Question
      │
      ▼
┌─────────────┐  gemini-2.5-flash-lite
│ QueryPlanner │  → intent, complexity, keywords, strategy
└──────┬──────┘
       ▼
┌──────────────────────┐
│  ReasoningLoop (×2)  │
│  ├─ ContextRetriever │  Neo4j + ChromaDB hybrid search
│  └─ ContextEvaluator │  confidence ≥ 0.7 → exit loop
└──────────┬───────────┘
           ▼
┌──────────────────────┐  gemini-3-pro-preview (thinking: high)
│ CitationGenerator    │  → streaming answer + [1][2] citations
└──────────┬───────────┘
           ▼
┌──────────────────────┐  gemini-2.5-flash-lite
│ SelfReflector        │  → verify accuracy
└──────────┬───────────┘
           ▼
     AgenticQueryResult
```

### Model Allocation

| Component | Model | Lý do |
|-----------|-------|-------|
| Planner | `gemini-2.5-flash-lite` | Nhanh, rẻ — chỉ analyze intent |
| Evaluator | `gemini-2.5-flash-lite` | Check sufficiency — simple task |
| Entity Selector | `gemini-2.5-flash-lite` | Filter entities — simple task |
| **Generator** | **`gemini-3-pro-preview`** | **Quality answer + thinking** |
| Reflector | `gemini-2.5-flash-lite` | Quick verification |

Thay đổi model: sửa `config/settings.yaml` → `agentic.models`

### Retrieval Strategies

| Strategy | Cách hoạt động | Khi nào dùng |
|----------|----------------|--------------|
| `local` | Vector search entities → traverse relationships | Câu hỏi cụ thể |
| `global` | Vector search relationships → get entities | Câu hỏi về mối quan hệ |
| `hybrid` | Cả local + global | Default, tổng hợp |
| `article_direct` | Truy vấn trực tiếp DIEU_KHOAN | "Điều 22 BLDS" |

### CLI Query

```bash
# Agentic query (streaming, with trace)
python query_agentic_cli.py "Thời gian thử việc tối đa?"
python query_agentic_cli.py --trace "Quyền của người lao động?"
python query_agentic_cli.py --interactive   # Chế độ hỏi đáp liên tục

# Non-agentic query (simpler, faster)
python query_cli.py "Điều 22 Bộ luật Lao động?"
```

---

## Frontend

React + Vite + Tailwind CSS

### Components

| Component | Vai trò |
|-----------|---------|
| `ChatArea.jsx` | Giao diện chat chính |
| `MessageBubble.jsx` | Render message + citations + thinking display |
| `ReasoningSteps.jsx` | Visualization quá trình suy luận agentic |
| `PdfViewerPanel.jsx` | Xem PDF gốc khi click citation (split panel) |
| `Sidebar.jsx` | Danh sách conversation + quản lý |
| `LoginPage.jsx` | Form đăng nhập |
| `AdminPage.jsx` | Panel quản trị (model settings, users) |

### SSE Events (Frontend ← Backend)

`POST /api/chat/stream` trả về SSE:

| Event | Data | Mô tả |
|-------|------|-------|
| `step` | Step object | Pipeline progress |
| `thinking_chunk` | String | Real-time thinking tokens |
| `text_chunk` | String | Streaming answer |
| `result` | Full result | Final answer + citations |
| `done` | — | Stream complete |

---

## Configuration

### File cấu hình

| File | Mô tả |
|------|--------|
| `.env` | API keys: Gemini, ChromaDB, Neo4j, Landing AI |
| `config/settings.yaml` | Agentic RAG: models, thresholds, streaming, trace |
| `config/settings.py` | Python dataclasses: paths, rate limits, connection settings |
| `config/entity_types.py` | 22 entity types (enum + Vietnamese descriptions) |
| `config/relationship_types.py` | 25 relationship types (enum + descriptions) |
| `frontend/vite.config.js` | Port 3032, proxy → 8032, allowedHosts |

### Environment Variables (`.env`)

```bash
GEMINI_API_KEY=...              # Google AI Studio API key
CHROMA_API_KEY=...              # ChromaDB Cloud API key
CHROMA_TENANT=...               # ChromaDB tenant ID
NEO4J_URI=bolt://localhost:7687 # Neo4j connection
NEO4J_USERNAME=neo4j
NEO4J_PASSWORD=...
LANDING_AI_API_KEY=...          # Landing AI (PDF viewer)
```

### Model Settings (`config/settings.yaml`)

```yaml
agentic:
  models:
    planner: "gemini-2.5-flash-lite"     # Fast, cheap
    evaluator: "gemini-2.5-flash-lite"
    generator: "gemini-3-pro-preview"    # Quality answer
    reflector: "gemini-2.5-flash-lite"
    entity_selector: "gemini-2.5-flash-lite"
  max_iterations: 2
  confidence_threshold: 0.7
  thinking:
    level: "high"   # minimal | low | medium | high
```

---

## Entity & Relationship Types

### Entity Types (22 loại)

| # | Type | Mô tả | Ví dụ |
|---|------|--------|-------|
| 1 | `CA_NHAN` | Cá nhân, công dân | người lao động |
| 2 | `TO_CHUC` | Tổ chức, doanh nghiệp | công ty |
| 3 | `CO_QUAN_NHA_NUOC` | Cơ quan nhà nước | Bộ Công an, UBND |
| 4 | `HO_GIA_DINH` | Hộ gia đình | hộ nghèo |
| 5 | `VAN_BAN_QUY_PHAM` | Văn bản pháp luật | Luật, Nghị định |
| 6 | `GIAY_TO_PHAP_LY` | Giấy tờ pháp lý | giấy phép kinh doanh |
| 7 | `DIEU_KHOAN` | Điều khoản cụ thể | Điều 5, Khoản 2 |
| 8 | `HANH_VI_HOP_PHAP` | Hành vi được phép | đăng ký kinh doanh |
| 9 | `HANH_VI_VI_PHAM` | Hành vi vi phạm | vượt đèn đỏ |
| 10 | `QUYEN` | Quyền | quyền sở hữu |
| 11 | `NGHIA_VU` | Nghĩa vụ | nghĩa vụ nộp thuế |
| 12 | `HINH_PHAT` | Hình phạt | phạt tiền, phạt tù |
| 13 | `BIEN_PHAP_XU_LY` | Biện pháp xử lý | đình chỉ hoạt động |
| 14 | `TAI_SAN` | Tài sản | bất động sản |
| 15 | `LINH_VUC` | Lĩnh vực | lao động, thuế |
| 16 | `DIEU_KIEN` | Điều kiện | đủ 18 tuổi |
| 17 | `THOI_HAN` | Thời hạn | 30 ngày |
| 18 | `THOI_DIEM` | Thời điểm | từ 01/01/2025 |
| 19 | `SU_KIEN` | Sự kiện | phá sản |
| 20 | `TIEU_CHUAN` | Tiêu chuẩn | TCVN |
| 21 | `DIA_DIEM` | Địa điểm | Hà Nội, TPHCM |
| 22 | `CHINH_SACH` | Chính sách | chính sách ưu đãi |

Đầy đủ: `config/entity_types.py`

### Relationship Types (25 loại)

Chia thành 5 nhóm:
1. **Cấu trúc** (5): THUOC_VAN_BAN, THUOC_CHUONG, THUOC_MUC, CO_KHOAN, CO_DIEM
2. **Tham chiếu** (6): THAM_CHIEU, HUONG_DAN, SUA_DOI, BO_SUNG, THAY_THE, BAI_BO
3. **Chủ thể-Hành vi** (7): THUC_HIEN, CO_QUYEN, CO_NGHIA_VU, CHIU_TRACH_NHIEM, QUAN_LY, BAN_HANH, CAP_PHEP
4. **Điều kiện-Kết quả** (4): YEU_CAU_DIEU_KIEN, TRONG_THOI_HAN, AP_DUNG_TRONG, DOI_VOI
5. **Chế tài** (3): XU_PHAT, KHAC_PHUC, BAO_VE

Đầy đủ: `config/relationship_types.py`

---

## API Reference

### Chat Endpoints

| Method | Path | Mô tả |
|--------|------|-------|
| POST | `/api/chat/stream` | Streaming chat (SSE) |
| GET | `/api/conversations` | List conversations |
| POST | `/api/conversations` | Create conversation |
| DELETE | `/api/conversations/{id}` | Delete conversation |
| GET | `/api/conversations/{id}/messages` | Get messages |

### PDF Endpoints

| Method | Path | Mô tả |
|--------|------|-------|
| GET | `/api/pdf/page` | Get parsed PDF page |
| GET | `/api/pdf/articles/{article}` | Get article PDF location |

### Admin Endpoints

| Method | Path | Mô tả |
|--------|------|-------|
| POST | `/api/auth/login` | Login |
| GET | `/api/admin/settings` | Get admin settings |
| PUT | `/api/admin/settings` | Update settings |

---

## Troubleshooting

### Neo4j không kết nối

```bash
# Kiểm tra Docker
docker compose -f docker-compose.neo4j.yml ps
docker compose -f docker-compose.neo4j.yml logs --tail=20

# Restart
docker compose -f docker-compose.neo4j.yml restart
```

### Frontend bị chặn allowedHosts

Thêm domain vào `frontend/vite.config.js` → `server.allowedHosts`.

### Backend port 8032 bị chiếm

```bash
lsof -i :8032
kill <PID>
```

### Batch job stuck

```bash
# Xem status
python scripts/pipeline/step4_download_parse.py --list

# Kiểm tra Vertex AI quotas trên Cloud Console
```

### Kiểm tra Neo4j stats

```bash
python scripts/diagnostics/check_neo4j_stats.py
python scripts/diagnostics/check_neo4j_structure.py
```

---

## References

| Doc | Mô tả |
|-----|--------|
| [QUICKSTART.md](QUICKSTART.md) | Deployment: Neo4j Docker, nohup, systemd, Nginx |
| [WORKFLOW.md](WORKFLOW.md) | Pipeline step-by-step chi tiết |
| [docs/NEO4J_BROWSER_STYLING.md](docs/NEO4J_BROWSER_STYLING.md) | Neo4j Browser color styling |
| [documents/AGENTIC_QUERY_DESIGN.md](documents/AGENTIC_QUERY_DESIGN.md) | Agentic RAG architecture |
| [documents/CHROMADB_SETUP.md](documents/CHROMADB_SETUP.md) | ChromaDB Cloud setup |
| [documents/PDF_VIEWER_FEATURE.md](documents/PDF_VIEWER_FEATURE.md) | PDF viewer implementation |

---

**Version**: 3.4.0  
**Last Updated**: March 9, 2026
