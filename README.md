<div align="center">

# ⚖️ LexGraph

### Agentic GraphRAG for Vietnamese Law
**Citation-grounded legal Q&A over a knowledge graph of 710 statutes, 9,554 articles and 875K legal entities.**

*Ask a legal question in natural Vietnamese → get an answer grounded in the exact article of the exact statute, with a transparent, step-by-step reasoning trace and a link to the source PDF.*

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-async%20%2B%20SSE-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-18%20%2B%20Vite-61DAFB?logo=react&logoColor=black)
![Neo4j](https://img.shields.io/badge/Neo4j-Knowledge%20Graph-4581C3?logo=neo4j&logoColor=white)
![ChromaDB](https://img.shields.io/badge/ChromaDB-Vector%20Search-FF6B6B)
![LLM](https://img.shields.io/badge/LLM-Gemini%20·%20GPT%20·%20Ollama-412991?logo=openai&logoColor=white)

🏆 *Outstanding Paper Award — Global Capstone Design Performance Exchange Conference*

</div>

---

## 🌟 Highlights

- 🕸️ **Real GraphRAG, not just vector RAG** — fuses semantic search with a **Neo4j knowledge graph (22 entity types · 25 relation types)** so answers respect legal structure, cross-references and amendments that embeddings alone miss.
- 🧠 **Agentic reasoning loop** — a 5-role pipeline that *plans → retrieves → evaluates → generates → self-verifies*, and **re-retrieves when context is insufficient** instead of guessing.
- 🛡️ **Built-in hallucination control** — a self-reflection stage that catches *wrong article numbers, fabricated citations and outdated law* before the answer reaches the user.
- 📌 **Every answer is citation-grounded** — cites the exact `Điều`/`Khoản` and opens the source PDF at the right place.
- 🏗️ **Engineered at scale** — **875,111 entities** extracted from **710 statutes** via the **Vertex AI Batch API**, served through a streaming FastAPI backend on Google Cloud.
- 🔌 **Provider-agnostic** — run any step on **Gemini, OpenAI GPT, or a local Ollama** model; switch per step from the admin UI.

---

## 📊 By the numbers

<div align="center">

| 📚 Documents | 📑 Articles | 🕸️ Entities | 🔍 Vectors | 🏛️ Authorities |
|:---:|:---:|:---:|:---:|:---:|
| **710** | **9,554** | **875,111** | **89,915** | **38** |
| statutes ingested | hierarchically indexed | 22 types · 25 relations | 768-dim (Chroma Cloud) | ministries & bodies |

</div>

*Corpus spans 8 document types — 22 Laws, 36 Decrees, 93 Circulars, 24 Resolutions, 530 Decisions and more — issued by **38 authorities** including the National Assembly, the Government and the Ministry of Education.*

---

## 💬 Example

> **Q — "Độ tuổi kết hôn hợp pháp ở Việt Nam là bao nhiêu?"**
> *(What is the legal marriage age in Vietnam?)*
>
> **A —** Theo **Điều 8 Luật Hôn nhân và Gia đình năm 2014**, điều kiện về độ tuổi kết hôn là **nam từ đủ 20 tuổi trở lên, nữ từ đủ 18 tuổi trở lên**.
>
> 📎 **Citation:** Điều 8 · *Luật Hôn nhân và Gia đình 2014* → [open source PDF]
> 🧭 *Reasoning trace: intent = factual · strategy = article_direct · hybrid retrieval · self-reflection passed*

The model never answers from memory — if the graph has no supporting article, it says so rather than fabricating one.

---

## 🖼️ Screenshots

### Conversational interface — ask in natural Vietnamese
![Chat interface](assets/screenshots/01-chat-interface.png)

### Transparent agentic reasoning — every step is visible and streamed live
![Agentic reasoning pipeline](assets/screenshots/02-agentic-reasoning.png)

### Document management — the ingested legal corpus at a glance
![Document management dashboard](assets/screenshots/03-document-management.png)

### Modular multi-model pipeline — swap the LLM per reasoning step
![Per-step model configuration](assets/screenshots/04-multi-model-config.png)

---

## ✨ Key features

- **🧠 Agentic reasoning loop** — a 5-role pipeline (Planner → Retriever → Evaluator → Generator → Self-Reflector) that iterates: if retrieved context is insufficient, it refines keywords and retrieves again before answering.
- **🕸️ GraphRAG (hybrid retrieval)** — fuses semantic **vector search** (ChromaDB) with **knowledge-graph traversal** (Neo4j) so answers respect legal structure and cross-references, not just text similarity.
- **✅ Hallucination control** — a dedicated self-reflection step verifies the draft answer for *hallucination*, *wrong article numbers*, *incorrect citations* and *outdated law*, and flags or repairs issues before the user sees them.
- **📌 Citation-grounded answers** — responses cite the exact article/clause and open the source PDF at the right page via an integrated viewer (with background prefetch).
- **🔌 Provider-agnostic, multi-model** — each pipeline step can independently run on **Google Gemini**, **OpenAI GPT**, or a **local Ollama** model — tune the speed/cost/quality trade-off per role from the admin UI.
- **⚡ Real-time SSE streaming** — the reasoning steps, "thinking" tokens and final answer stream to the browser live over Server-Sent Events.
- **🌐 Web-search augmentation** — optional Tavily integration to supplement the graph with fresh web context.
- **🛠️ Full ingestion pipeline** — automated crawling, PDF text extraction (PyMuPDF) with OCR fallback (Landing AI), hierarchical segmentation, and large-scale entity/relation extraction via the **Vertex AI Batch API**.

---

## 🏗️ Architecture

### Offline — ingestion pipeline (PDF → Knowledge Graph)

```mermaid
flowchart LR
    A["📄 Legal PDFs<br/>710 documents"] --> B["Extraction<br/>PyMuPDF + Landing AI OCR"]
    B --> C["Hierarchical Segmentation<br/>Part / Chapter / Article / Clause"]
    C --> D["Entity & Relation Extraction<br/>Gemini · Vertex AI Batch API"]
    D --> E[("ChromaDB Cloud<br/>vector store")]
    D --> F[("Neo4j<br/>knowledge graph")]
```

### Online — agentic query engine

```mermaid
flowchart TD
    Q["🙋 User question<br/>(natural Vietnamese)"] --> P["🧭 Query Planner<br/>intent · complexity · strategy · keywords"]
    P --> R["🔍 Hybrid Retrieval<br/>vector (Chroma) + graph (Neo4j)"]
    R --> EV{"⚖️ Context Evaluator<br/>sufficient?"}
    EV -->|no| KR["🔁 Keyword Refinement"] --> R
    EV -->|yes| G["✍️ Citation Generator<br/>grounded answer + article citations"]
    G --> SR["🛡️ Self-Reflector<br/>hallucination / wrong-number / citation checks"]
    SR --> ANS["✅ Answer + citations + source PDF"]
```

---

## 🧰 Tech stack

| Layer | Technologies |
|---|---|
| **Backend** | Python, FastAPI, Uvicorn, Server-Sent Events (SSE), JWT auth |
| **LLMs** | Google Gemini (3 Pro / 2.5 Flash), OpenAI GPT, Ollama (local) — pluggable per step |
| **Retrieval** | ChromaDB Cloud (vector), Neo4j / Neo4j Aura (knowledge graph), hybrid ranking |
| **Embeddings** | Google `text-embedding-004` (768-dim) |
| **Ingestion** | PyMuPDF, Landing AI OCR, Selenium crawling, Vertex AI Batch API, Google Cloud Storage |
| **Frontend** | React 18, Vite, Tailwind CSS, React Router, streaming reasoning UI, in-app PDF viewer |
| **Augmentation** | Tavily web search |
| **Infra** | Docker, Google Cloud, `.env`-driven config |

---

## 🚀 Getting started

> Full setup (services, ports, environment variables) is documented in **[QUICKSTART.md](QUICKSTART.md)**.

```bash
# clone
git clone https://github.com/TuHaPhuc/lexgraph.git && cd lexgraph

# 1) Backend (FastAPI, port 8032)
python -m venv .venv && .venv/Scripts/activate      # Windows
pip install -r requirements.txt
cp .env.example .env                                 # fill in API keys
python run_chat.py --no-browser

# 2) Frontend (Vite dev server, port 3032)
cd frontend && npm install && npm run dev
# open http://localhost:3032
```

**Required services:** a Gemini API key (embeddings), a ChromaDB Cloud database, and a Neo4j instance (local Docker via `docker-compose.neo4j.yml`, or Neo4j Aura). LLM generation can run on Gemini, OpenAI, or Ollama.

---

## 📂 Project structure

```
lexgraph/
├── app/                 # FastAPI backend — API, SSE streaming, auth, document service
├── query/               # Agentic query engine
│   └── agentic/         #   planner · evaluator · generator · self-reflector · llm_provider
├── storage/             # ChromaDB + Neo4j storage layers, graph builder
├── extractors/          # PDF → text → entity/relation extraction pipeline
├── frontend/            # React + Vite SPA (chat UI, reasoning viz, admin, PDF viewer)
├── config/              # settings.yaml, entity/relationship type definitions
├── prompts/             # Prompt templates per pipeline step
├── data/                # Ingested documents, batch inputs/outputs (git-ignored)
└── docs/                # Technical reference & workflow docs
```

---

## 👤 Author

**Phuc-Ha Tu (Từ Hà Phúc)** — AI Engineer
📧 tuhaphuc04@gmail.com · 🎓 [Google Scholar](https://scholar.google.com/citations?user=-F7RKlsAAAAJ)

Focus: end-to-end RAG systems, agentic LLM pipelines, and NLP across legal, financial, and educational domains.

---

<div align="center">
<sub><b>LexGraph</b> — making legal information genuinely accessible: accurate, cited, and verifiable.</sub>
</div>
