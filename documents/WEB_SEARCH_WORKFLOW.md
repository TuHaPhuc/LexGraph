# Web Search Workflow (Tavily Integration)

## Tổng quan

Hệ thống hỗ trợ **chế độ tìm kiếm web bổ trợ** (integrated — chạy song song với đồ thị):

| Chế độ | Nguồn dữ liệu | Mô tả |
|--------|---------------|-------|
| **Đồ thị pháp luật** (mặc định) | Neo4j + ChromaDB | Agentic pipeline: Planner → ReasoningLoop → Generator → Reflector |
| **Đồ thị + Web** (khi bật) | Neo4j + ChromaDB + Tavily | Cùng pipeline, thêm web search ở iteration 1 của ReasoningLoop |

Khi admin bật "Tìm kiếm Web" trong Admin Panel → web search **chạy song song** với graph retrieval ở iteration 1 của ReasoningLoop. Kết quả web được truyền vào prompt của Generator cùng với điều luật. **Điều luật luôn được ưu tiên**, web chỉ bổ sung.

---

## Kiến trúc

```
┌─────────────┐
│  User Query  │
└──────┬──────┘
       │
       ▼
┌──────────────────┐
│    app/api.py     │  get_engine() → kiểm tra web_search_enabled
│  run_query_thread │  → tạo TavilySearchService nếu bật
└──────┬───────────┘
       │
       ▼
┌──────────────────────────────────────────────────────┐
│              AgenticQueryEngine                       │
│                                                      │
│  1. QueryPlanner → phân tích câu hỏi                │
│  2. ReasoningLoop (iteration 1):                     │
│     ├── Graph Retrieve (Neo4j + ChromaDB)            │
│     ├── Web Search (Tavily) ← chỉ khi enabled       │
│     └── Evaluate (LLM đánh giá đủ context?)         │
│  3. CitationResponseGenerator:                       │
│     ├── articles_context [1], [2]... ← from graph   │
│     └── web_context [W1], [W2]... ← from Tavily     │
│  4. SelfReflector → verify câu trả lời              │
└──────────────────────────────────────────────────────┘
```

---

## Luồng xử lý chi tiết

### Step 1: Engine khởi tạo với TavilySearchService

**File:** `app/api.py` → `get_engine()`

1. Đọc `web_search_settings` từ database
2. Nếu `enabled=true`, tạo `TavilySearchService` với tất cả tham số cấu hình
3. Truyền `tavily_service` vào `AgenticQueryEngine.from_config()`
4. Engine truyền tiếp vào `ReasoningLoop(tavily_service=...)`

### Step 2: ReasoningLoop — Graph Retrieve + Web Search

**File:** `query/agentic/reasoning_loop.py` → `run()`, `_execute_web_search()`

Ở **iteration 1** (và chỉ iteration 1):

1. Graph retrieve chạy trước: entities, articles, relationships từ Neo4j/ChromaDB
2. Nếu `self.tavily_service` tồn tại → gọi `_execute_web_search(question, accumulated)`
3. Web search:
   - Gọi `tavily_service.search(query=question)` → Tavily API
   - `select_top_results(top_n=3)` → chọn 3 nguồn tốt nhất
   - `format_results_for_llm(max_content_length=3000)` → format context
   - Build `WebCitation` objects: `[W1]`, `[W2]`, `[W3]`
   - Lưu vào `accumulated.web_search_context`, `accumulated.web_citations`, `accumulated.web_search_results_raw`
   - Emit `StepType.WEB_SEARCH` reasoning step
4. Web search failure là **non-blocking** — pipeline tiếp tục với graph context

### Step 3: CitationResponseGenerator — Kết hợp context

**File:** `query/agentic/citation_generator.py`, `query/agentic/prompts.py`

1. `_format_web_context(context)` → tạo section "THÔNG TIN BỔ SUNG TỪ WEB" từ `context.web_search_context`
2. Prompt format:
   ```
   ## ĐIỀU LUẬT LIÊN QUAN
   [1] Điều X. Title - Law Name ...
   [2] ...
   
   ## THÔNG TIN BỔ SUNG TỪ WEB (nếu có)
   [W1] Title - URL ...
   [W2] ...
   ```
3. LLM trả về JSON với 2 loại citations:
   - `citations[]`: `[1]`, `[2]`... cho điều luật
   - `web_citations[]`: `[W1]`, `[W2]`... cho nguồn web
4. `_parse_web_citations()` → parse/fallback web citations
5. Nếu LLM không trả `web_citations` trong JSON → fallback dùng web citations từ `context.web_citations`

### Step 4: Kết quả cuối cùng

**File:** `query/agentic/engine.py` → `query_with_callback()`

`AgenticQueryResult` chứa:
- `citations` → danh sách `Citation` (điều luật graph)
- `web_citations` → danh sách `WebCitation` (nguồn web)
- `web_search_results_raw` → raw Tavily results
- `metadata.has_web_search` → boolean

---

## Tavily API

### Tham số

| Tham số | Kiểu | Mô tả |
|---------|------|-------|
| `query` | string | Câu hỏi tìm kiếm |
| `search_depth` | "basic" \| "advanced" | Độ sâu tìm kiếm |
| `topic` | "general" \| "news" \| "finance" | Chủ đề tìm kiếm |
| `max_results` | int (1-20) | Số kết quả tối đa |
| `time_range` | string \| null | Giới hạn thời gian (d/w/m/y) |
| `include_answer` | bool | Bao gồm câu trả lời tóm tắt của Tavily |
| `include_raw_content` | "markdown" \| true \| false | Bao gồm nội dung trang đầy đủ |
| `include_images` | bool | Bao gồm hình ảnh liên quan |
| `include_domains` | list[string] | Chỉ tìm trong các domain này |
| `exclude_domains` | list[string] | Loại trừ các domain này |

---

## Cấu hình

### Admin Panel → Tab "Tìm kiếm Web"

- **Bật/tắt web search** — bổ trợ cho graph query (không thay thế)
- **Độ sâu tìm kiếm** — basic (nhanh) / advanced (chi tiết)
- **Chủ đề** — general / news / finance
- **Số kết quả tối đa** — 1-20
- **Giới hạn thời gian** — không giới hạn / ngày / tuần / tháng / năm
- **Bao gồm nội dung trang** — markdown / boolean
- **Bao gồm hình ảnh** — có/không
- **Bao gồm câu trả lời Tavily** — có/không
- **Domain whitelist** — chỉ tìm trong các website chỉ định
- **Domain blacklist** — loại trừ các website chỉ định

### Engine Reset

Khi thay đổi bất kỳ cấu hình web search nào, engine sẽ tự động reset để áp dụng cấu hình mới.

---

## Citation Types

| Loại | Format | Nguồn | Màu UI |
|------|--------|-------|--------|
| Điều luật | `[1]`, `[2]`... | Neo4j graph | Xanh dương (blue) |
| Web | `[W1]`, `[W2]`... | Tavily search | Xanh lá (green) |

Frontend hiển thị 2 section riêng biệt:
1. **"Căn cứ pháp lý"** — citations điều luật (blue header)
2. **"Nguồn web bổ trợ"** — web citations (green header)

---

## SSE Streaming

| Callback | Mô tả |
|----------|-------|
| `on_step(step_dict)` | Reasoning step (bao gồm StepType.WEB_SEARCH) |
| `on_thinking(text)` | Thinking stream từ LLM |
| `on_text(text)` | Response text stream |

SSE events:
- `step` — reasoning steps (bao gồm web search step)
- `thinking_chunk` — thinking tokens
- `text_chunk` — response tokens  
- `result` — kết quả cuối cùng (bao gồm `web_citations[]`, `has_web_search`)

---

## Files liên quan

| File | Vai trò |
|------|---------|
| `query/tavily_search.py` | Tavily API service layer |
| `query/agentic/reasoning_loop.py` | `_execute_web_search()` — tích hợp Tavily vào ReasoningLoop |
| `query/agentic/citation_generator.py` | Format web context, parse web citations |
| `query/agentic/prompts.py` | `{web_context}` section trong SIMPLE/CITATION prompts |
| `query/agentic/data_types.py` | WebCitation, AccumulatedContext (web fields) |
| `query/agentic/engine.py` | Truyền tavily_service, copy web_citations vào result |
| `app/api.py` | Tạo TavilySearchService nếu enabled, unified SSE handler |
| `app/database.py` | Settings storage, get_web_search_settings() |
| `frontend/src/pages/AdminPage.jsx` | Admin config UI |
| `frontend/src/components/MessageBubble.jsx` | Dual citation sections (graph + web) |
| `frontend/src/components/ChatArea.jsx` | "Web bổ trợ" indicator badge |
| `frontend/src/App.jsx` | Handle web_citations from unified result |
