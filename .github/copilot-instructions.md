# Copilot Instructions — Legal Knowledge Graph

## Architecture

Two-part system: **offline batch pipeline** (PDF → Neo4j graph) + **online agentic query** (FastAPI + React chat).

- **Backend**: FastAPI on port 8032, serves API + static frontend build
- **Frontend**: React + Vite dev server on port 3032, proxies `/api` → 8032
- **Graph DB**: Neo4j AuraDB (cloud, `neo4j+s://` protocol). Uses `MERGE` semantics everywhere — pipeline is idempotent
- **Vector DB**: ChromaDB Cloud for semantic search
- **LLM**: Google Gemini via two APIs:
  - `google-genai` (new SDK) for Vertex AI batch + Gemini 3 models
  - `google-generativeai` (legacy SDK) for embeddings + some wrappers

## Key Conventions

- **Vietnamese domain**: All entity types, relationship types, and prompts are in Vietnamese legal terminology. Entity type constants are in `config/entity_types.py`, relationships in `config/relationship_types.py`.
- **Delimiter-based extraction format**: Batch extraction uses custom delimiters (`<|#|>`, `<|RECORD|>`, `<|COMPLETE|>`) instead of JSON for reliable LLM output parsing. See `prompts/legal_extraction_prompts.py` and `utils/batch_parser.py`.
- **Deterministic entity IDs**: `md5(name + "_" + entity_type)[:12]` — enables safe deduplication across runs.
- **source_ids format**: `"Điều X. Title - Law Name"` — always includes law name to avoid ambiguity.
- **Neo4j workspace isolation**: All entities have label `Entity_{workspace}` (default: `Entity_legal_vn`). Configured in `storage/neo4j_storage.py`.
- **Mixed model strategy**: Cheap models (`gemini-2.5-flash-lite`) for planning/evaluation, premium (`gemini-3-pro-preview`) only for final response. Configured in `config/settings.yaml` under `agentic.models`.

## Project Layout

```
scripts/pipeline/step{1-5}*.py  — 5-step extraction pipeline (see WORKFLOW.md)
scripts/tools/                  — supporting scripts (backup, verify, convert)
scripts/diagnostics/            — quick Neo4j checks
query/agentic/                  — agentic RAG system (engine → planner → reasoning_loop → citation_generator)
query/context_retriever.py      — hybrid retrieval (Neo4j graph traversal + ChromaDB vector search)
storage/neo4j_storage.py        — all Neo4j CRUD (MERGE-based, batch UNWIND)
app/api.py                      — FastAPI endpoints, SSE streaming via queue.Queue bridge
frontend/src/components/        — React components (ChatArea, MessageBubble, ReasoningSteps, PdfViewerPanel)
```

## Data Flow

1. Drop PDFs in `data/uploads/pdf/`
2. `step1` → `data/metadata/*.meta.json` (Gemini extracts law_type/number/name)
3. `step2` → `data/inputs-append/*.json` (PyMuPDF regex-parses chapters/articles)
4. `step3` → `data/batch_inputs/*.jsonl` uploaded to GCS → Vertex AI batch job
5. `step4` → `data/batch_outputs/*_parsed.json` (entities + relationships)
6. `step5` → Neo4j graph (10-phase: validate → dedup → structure → entities → relationships → EXTRACTED_FROM links)

## Development Commands

```bash
# Activate venv (ALWAYS do this first)
source /home/anhcuong/legal-graph/legal-graph/bin/activate

# Run backend
uvicorn app.api:app --host 0.0.0.0 --port 8032

# Run frontend dev
cd frontend && npm run dev

# Run pipeline step (example)
python scripts/pipeline/step1_extract_metadata.py

# Neo4j backup
python scripts/tools/backup_neo4j.py

# CLI query (agentic)
python query_agentic_cli.py --query "Thời gian thử việc tối đa?"
```

## Common Pitfalls

- **vite allowedHosts**: When adding a new domain, must add to `frontend/vite.config.js` → `server.allowedHosts` or Vite blocks the request.
- **Port 8032**: Backend always runs on 8032. `run_chat.py` and `legal-graph.service` are aligned to this. Don't use 8030.
- **Neo4j is cloud (AuraDB)**: Cannot use `neo4j-admin dump`. Use `scripts/tools/backup_neo4j.py` for JSON export.
- **GCP credentials**: `GOOGLE_APPLICATION_CREDENTIALS=config/application_default_credentials.json` needed for Vertex AI batch.
- **Relationship type sanitization**: Commas/spaces removed, converted to UPPER_SNAKE_CASE via `Neo4jStorage.sanitize_relationship_type()`.
- **SSE streaming pattern**: Query runs in `threading.Thread`, pushes events to `queue.Queue`, async generator reads queue and yields SSE events. See `app/api.py` `chat_stream` endpoint.
