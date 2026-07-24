# Project Status - March 4, 2026

## ✅ Version 3.2.0 - Query Pipeline Bug Fixes & Enhancements

### Current Configuration
- **Models**: Gemini 3 Flash/Pro Preview (native thinking support)
- **Extraction Model**: gemini-2.5-flash (entity extraction)
- **Neo4j**: AuraDB Cloud with workspace `legal_vn`
- **ChromaDB**: Cloud with real-time sync enabled
- **Frontend**: React + Vite + Tailwind CSS
- **Backend**: FastAPI with SSE streaming
- **Status**: ✅ Fully functional with 35 văn bản pháp luật

---

## 🆕 Bug Fixes & Enhancements (March 2026) ⭐ NEW

### 1. ⭐ 241-Article Bug — 3-Layer Direct Article Cap
- **Issue**: LLM liệt kê 241 `direct_article_requests` trong 1 evaluation (toàn bộ điều luật 1 văn bản)
- **Root Cause**: Prompt không giới hạn + code không cap
- **Fix**: 3-layer defense: Prompt cap (10) → `_dict_to_evaluation()` cap (10) → `_fetch_direct_articles()` safety cap (15)
- **Files**: `prompts.py`, `context_evaluator.py`, `reasoning_loop.py`

### 2. ⭐ RETRIEVE Failure for Luật GDĐH — Law-Name Shortcut + Score Pre-filter
- **Issue**: Câu hỏi về Luật Giáo dục đại học không tìm được điều luật do entity name collision
- **Root Cause**: Boolean pre-filter không phân biệt entities cùng tên từ các luật khác nhau
- **Fix**:
  - Score-based pre-filter (name=+3, source_ids=+2, desc=+1) thay boolean match
  - Law grouping trong LLM entity selection prompt (`### Từ văn bản: X`)
  - Law-name shortcut trong `retrieve_local()` và `retrieve_global()` — bypass entity selection
- **Files**: `context_retriever.py`

### 3. Score Normalization Bug
- **Issue**: `search_articles_by_law_name()` trả về scores 20-40+, chia cho 10 → scores > 1.0
- **Fix**: `min(raw_score / 20.0, 0.95)` thay vì `score / 10.0`
- **File**: `context_retriever.py`

### 4. Evaluator Crash → Graceful Fallback
- **Issue**: `evaluate()` throw `RuntimeError` khi LLM fail, crash pipeline
- **Fix**: Graceful fallback với `_fallback_evaluation()` + `_fallback_step()`
- **File**: `context_evaluator.py`

### 5. `article_direct` Strategy Handler
- **Issue**: Strategy `article_direct` fall-through sang hybrid default (missing handler)
- **Fix**: Explicit handler trong `reasoning_loop.py _retrieve()`
- **File**: `reasoning_loop.py`

### 6. Frontend Example Questions Updated
- **Change**: 3 ví dụ mới về Luật GDĐH (học phí, trường tư thục, quyền tự chủ)
- **File**: `frontend/src/components/ChatArea.jsx`

---

## 📊 Data Statistics (Updated February 10, 2026)

### Knowledge Graph
| Metric | Value |
|--------|-------|
| **Total Legal Documents** | 35 văn bản |
| **Total Articles (Điều)** | ~1,200+ điều |
| **Total Entities** | 12,553 entities |
| **Total Relationships** | 7,307 relationships |
| **Avg Entities/Article** | ~17.4 |
| **Avg Relationships/Article** | ~10.1 |

### Document Breakdown

#### Original Documents (data/inputs/) - 15 văn bản
| STT | Văn bản | Loại |
|-----|---------|------|
| 1 | Bộ-luật-100-2015-QH13 (Hình sự) | Bộ luật |
| 2 | Bộ-luật-45-2019-QH14 (Lao động) | Bộ luật |
| 3 | Bộ-luật-91-2015-QH13 (Dân sự) | Bộ luật |
| 4 | Bộ-luật-92-2015-QH13 (Tố tụng dân sự) | Bộ luật |
| 5 | Luật-22-2023-QH15 (Đấu thầu) | Luật |
| 6 | Luật-23-2008-QH12 (GTĐB) | Luật |
| 7 | Luật-31-2024-QH15 (Đất đai) | Luật |
| 8 | Luật-36-2005-QH11 (Thương mại) | Luật |
| 9 | Luật-36-2018-QH14 (Phòng chống tham nhũng) | Luật |
| 10 | Luật-36-2024-QH15 (Trật tự ATGT đường bộ) | Luật |
| 11 | Luật-38-2013-QH13 (Việc làm) | Luật |
| 12 | Luật-38-2019-QH14 (Quản lý thuế) | Luật |
| 13 | Luật-52-2014-QH13 (Hôn nhân gia đình) | Luật |
| 14 | Luật-54-2019-QH14 (Chứng khoán) | Luật |
| 15 | Luật-59-2020-QH14 (Doanh nghiệp) | Luật |

#### New Documents (data/inputs-append/) - 16 văn bản (đã xử lý 9-10/02/2026)
| STT | Văn bản | Entities | Processing Time |
|-----|---------|----------|----------------|
| 1 | Nghị-định-70-2023-NĐ-CP | 70 | 13 phút |
| 2 | Thông-tư-26-2025-TT-BNV | 119 | 42 phút |
| 3 | Nghị-định-83-2022-NĐ-CP | 177 | 3 phút |
| 4 | Nghị-định-135-2020-NĐ-CP | 319 | 5 phút |
| 5 | Thông-tư-10-2020-TT-BLĐTBXH | 603 | 8 phút |
| 6 | Thông-tư-09-2020-TT-BLĐTBXH | 770 | 8 phút |
| 7 | Nghị-định-128-2025-NĐ-CP | 1,064 | 12 phút |
| 8 | Luật-113-2025-QH15 | 1,552 | 18 phút |
| 9 | Nghị-định-337-2025-NĐ-CP | 2,016 | 19 phút |
| 10 | Nghị-định-44-2025-NĐ-CP | 2,846 | 30 phút |
| 11 | Nghị-định-219-2025-NĐ-CP | 3,522 | 23 phút |
| 12 | Luật-71-2025-QH15 | 4,432 | 30 phút |
| 13 | Nghị-định-12-2022-NĐ-CP | 5,697 | 63 phút |
| 14 | Nghị-định-129-2025-NĐ-CP | 6,931 | 42 phút |
| 15 | Nghị-định-145-2020-NĐ-CP | 9,060 | 77 phút |
| 16 | Văn-bản-hợp-nhất-125-VBHN-VPQH | 12,553 | 117 phút |

#### Previously Processed (data/inputs-append-done/) - 3 văn bản
| STT | Văn bản | Status |
|-----|---------|--------|
| 1 | Nghị-định-74-2024-NĐ-CP | ✅ Đã xử lý |
| 2 | Nghị-định-293-2025-NĐ-CP | ✅ Đã xử lý |
| 3 | Nghị-định-99-2024-NĐ-CP | ✅ Đã xử lý |

#### Skipped Documents - 1 văn bản
| Văn bản | Lý do |
|---------|-------|
| Thông-tư-11-2020-TT-BLĐTBXH | Điều 3 có 272,077 ký tự (42 bảng dữ liệu) |

---

## 🆕 New Features (February 2026)

### 1. ✅ Agentic RAG System
- **Multi-iteration Reasoning Loop**: Retrieve → Evaluate → Refine → Decide
- **Query Planning**: Automatic complexity analysis and strategy selection
- **Self-Reflection**: Answer verification and refinement
- **Confidence Threshold**: 0.7 minimum for sufficient context

### 2. ✅ Native Gemini Thinking
- **Model Support**: `gemini-3-flash-preview`, `gemini-3-pro-preview`, `gemini-2.5-pro`
- **Thinking Levels**: minimal, low, medium, high
- **Real-time Streaming**: Thinking tokens streamed to frontend
- **Capture Method**: `response.candidates[0].content.parts[].thought`

### 3. ✅ Web Chat Interface
- **React + Tailwind**: Modern responsive UI
- **Strategy Selector**: Local/Hybrid/Global retrieval strategies
- **Thinking Section**: Purple gradient with auto-scroll
- **Reasoning Steps**: 4-phase display with expandable details
  - Chi tiết entities, articles, keywords cho mỗi bước
  - Input/Output cho từng sub-step
- **Interactive Citations**: Click `[1]`, `[2]` to scroll and highlight article
- **Full Article Content**: Expandable citation display

### 4. ✅ FastAPI Backend
- **SSE Streaming**: `/api/query/{conv_id}/stream`
- **Event Types**: `step`, `thinking_chunk`, `text_chunk`, `result`
- **Conversation Management**: SQLite storage with history
- **CORS Support**: Cross-origin requests enabled

### 5. ✅ Non-Legal Question Routing ⭐ NEW
- **Single LLM Call**: Planner phân loại và trả lời trong 1 call duy nhất
- **Categories**: greeting, general_knowledge, chitchat, coding, personal, other
- **Optimized Flow**: Non-legal questions bypass RAG pipeline (~1s latency)
- **Examples**: 
  - "Xin chào" → Greeting response (no RAG)
  - "1 + 1 = ?" → Math answer (no RAG)
  - "Quy định nghỉ thai sản?" → RAG pipeline (legal question)

---

## ⚙️ Model Configuration

```yaml
# config/settings.yaml
agentic:
  models:
    planner: "gemini-2.5-flash-lite"
    evaluator: "gemini-2.5-flash-lite"
    generator: "gemini-3-pro-preview"
    reflector: "gemini-2.5-flash-lite"
    entity_selector: "gemini-2.5-flash-lite"
    
  thinking:
    show_thinking: true
    level: "high"
    
  retrieval:
    max_iterations: 2
    confidence_threshold: 0.7
    
  streaming:
    enabled: true
```

---

## 🔧 Bug Fixes (January-February 2026)

### 1. ✅ Full Content Display in Citations
- **Issue**: Citations showing `content_snippet` instead of full article
- **Fix**: API reads from trace file to get `full_content`

### 2. ✅ API Config Consistency
- **Issue**: API using hardcoded defaults instead of settings.yaml
- **Fix**: Changed to `AgenticQueryEngine.from_config()`

### 3. ✅ Reasoning Steps Full Output
- **Issue**: Completed messages missing detailed step info
- **Fix**: API now includes `full_output` and `status` in reasoning_steps

### 4. ✅ Gemini Embedding Nested List Bug
- **Issue**: `text-embedding-004` returned nested lists
- **Fix**: Updated `gemini_wrapper.py` to handle nested response

---

## 📊 Frontend Components

### ChatArea.jsx
- Strategy selector (Local/Hybrid/Global)
- Auto-scroll for thinking content
- Streaming message display

### MessageBubble.jsx
- ThinkingSection with collapse/expand
- Clickable citation references
- ReasoningSteps integration for completed messages

### ReasoningSteps.jsx
- 4-phase consolidation: Planning → Research → Generate → Verify
- DetailedFullOutput component for expandable data
- ArticleDetail with full content display
- Sub-step Input/Output display (purple/green)

---

## 📁 Processing Pipeline Improvements

### 1. ✅ Unused Table Extraction (February 9, 2026)
- **Issue**: Tables without trigger keywords were not being extracted
- **Solution**: Modified `scripts/docx_parser/parser.py` to convert unused tables to text
- **Result**: Tables are now included in article content for query responses

### 2. ✅ Large Article Handling (February 9, 2026)
- **Issue**: Điều 3 of Thông-tư-11-2020 had 272,077 characters (42 tables)
- **Solution**: Added `MAX_CONTENT_FOR_EXTRACTION = 50000` threshold in `main.py`
- **Behavior**: Articles > 50KB have table content stripped during extraction only
- **Note**: Tables remain in JSON for query responses

### 3. ✅ Manifest-based Processing
- **Feature**: `outputs/processed_manifest.json` tracks processed files
- **Benefit**: Resume processing without re-processing completed files
- **Auto-skip**: Files with unchanged mtime are skipped

### 4. ✅ Incremental Neo4j Import
- **Feature**: Process documents one-by-one with real-time sync
- **Benefit**: No data loss if processing is interrupted
- **Stats tracking**: Cumulative entity/relationship counts in manifest

---

## 📝 Known Warnings (Non-Critical)

- ⚠️ FutureWarning: `google.generativeai` deprecated → migrate to `google.genai` later
- ⚠️ nano-vectordb not installed (optional dependency - not used)
- ⚠️ ChromaDB embedding errors (model text-embedding-004) - silently ignored

---

## 📂 File Organization

```
data/
├── inputs/              # Original 15 documents (already processed)
├── inputs-append/       # New 16 documents (processed 09-10/02/2026)
├── inputs-append-done/  # Previously processed + skipped files
│   ├── Nghị-định-74-2024-NĐ-CP.json    ✅ Processed
│   ├── Nghị-định-293-2025-NĐ-CP.json   ✅ Processed
│   ├── Nghị-định-99-2024-NĐ-CP.json    ✅ Processed
│   └── Thông-tư-11-2020-TT-BLĐTBXH.json ⚠️ Skipped (Điều 3 quá dài)
└── raw-append/          # Raw DOCX files

outputs/
├── processed_manifest.json    # Processing status tracker
├── extraction_*.log           # Processing logs
├── extraction_stats_*.json    # Extraction statistics
└── storage_stats_*.json       # Neo4j storage statistics
```

---

**Last Updated**: March 4, 2026  
**Version**: 3.2.0
