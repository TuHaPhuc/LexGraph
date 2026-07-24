# Legal Knowledge Graph - Documentation Index

Welcome to the Legal Knowledge Graph documentation! This directory contains comprehensive guides for using the integrated Agentic RAG system and Knowledge Graph extraction.

## 📚 Documentation Overview

### 🚀 Getting Started
- **[../README.md](../README.md)** ⭐ **UPDATED v3.1** - Main overview, Agentic RAG, Web Chat
- **[QUICKSTART.md](QUICKSTART.md)** ⭐ **UPDATED** - Web Chat + CLI query usage
- **[CURRENT_STATUS.md](CURRENT_STATUS.md)** ⭐ **UPDATED v3.1** - Current project status (35 docs, 12,553 entities)
- **[EXTRACTION_PROGRESS.md](EXTRACTION_PROGRESS.md)** ⭐ **NEW** - Complete extraction history
- **[PROCESSING_IMPROVEMENTS.md](PROCESSING_IMPROVEMENTS.md)** ⭐ **NEW** - Pipeline improvements documentation

### 🧠 Agentic Query System (v3.0)

1. **[AGENTIC_QUERY_PIPELINE.md](AGENTIC_QUERY_PIPELINE.md)** ⭐ **COMPREHENSIVE**
   - Complete Agentic RAG system documentation
   - Architecture: Planner → Reasoning Loop → Generator → Reflector
   - Retrieval strategies (Local/Hybrid/Global)
   - Multi-iteration reasoning with confidence threshold
   - Native Gemini thinking capture
   - **1063 lines** of detailed documentation

2. **[QUERY_SYSTEM.md](QUERY_SYSTEM.md)**
   - Basic RAG query system (pre-agentic)
   - Context retrieval from Neo4j + ChromaDB
   - Keyword extraction

### 🌐 Web Interface & API

- **Web Chat**: React + Vite frontend at [../frontend/](../frontend/)
  - Real-time streaming with SSE
  - Reasoning steps visualization
  - Interactive citations
  - Thinking section display

- **FastAPI Backend**: [../app/api.py](../app/api.py)
  - `/api/query/{conv_id}/stream` - SSE streaming endpoint
  - Conversation management with SQLite
  - Event types: step, thinking_chunk, text_chunk, result

### 🔥 Advanced Features (Knowledge Graph)

#### Core Documentation
1. **[ADVANCED_FEATURES.md](ADVANCED_FEATURES.md)** ⭐
   - Entity Deduplication (by content hash)
   - LLM-based Summarization (map-reduce)
   - Entity Type Voting (democratic consensus)
   - Keyword Aggregation (dedup + merge)
   - Missing Entity Auto-Creation
   - Concurrent Safety (keyed locks)
   - Vector DB Integration (automatic sync)
   - ChromaDB Real-time Sync
   - Neo4j Dual Labels

2. **[GRAPH_BUILDING_COMPARISON.md](GRAPH_BUILDING_COMPARISON.md)**
   - Detailed pipeline comparison with LightRAG
   - Implementation status: ✅ ALL GAPS RESOLVED

3. **[MIGRATION_GUIDE.md](MIGRATION_GUIDE.md)**
   - Upgrade guides for version migrations

4. **[COMPARISON_WITH_LIGHTRAG.md](COMPARISON_WITH_LIGHTRAG.md)**
   - Feature comparison with LightRAG
   - Performance benchmarks

### 🗄️ Storage & Database

- **[CHROMADB_SETUP.md](CHROMADB_SETUP.md)** - Vector database setup and real-time sync
- **[SOURCE_IDS_FORMAT.md](SOURCE_IDS_FORMAT.md)** - Critical data format for source_ids

## 📖 Quick Navigation by Topic

### Agentic Query System
- **Architecture**: [AGENTIC_QUERY_PIPELINE.md#architecture-overview](AGENTIC_QUERY_PIPELINE.md)
- **Reasoning Loop**: [AGENTIC_QUERY_PIPELINE.md#reasoning-loop](AGENTIC_QUERY_PIPELINE.md)
- **Retrieval Strategies**: [AGENTIC_QUERY_PIPELINE.md#retrieval-strategies](AGENTIC_QUERY_PIPELINE.md)
- **Native Thinking**: [AGENTIC_QUERY_PIPELINE.md#native-thinking](AGENTIC_QUERY_PIPELINE.md)

### Web Interface
- **Frontend Components**: [../frontend/src/components/](../frontend/src/components/)
  - `ChatArea.jsx` - Main chat interface
  - `MessageBubble.jsx` - Message with citations
  - `ReasoningSteps.jsx` - Step visualization
- **API Endpoints**: [../app/api.py](../app/api.py)

### Entity Processing
- **Extraction**: [ADVANCED_FEATURES.md#entity-deduplication](ADVANCED_FEATURES.md)
- **Deduplication**: [ADVANCED_FEATURES.md#map-reduce-summarization](ADVANCED_FEATURES.md)
- **Summarization**: [ADVANCED_FEATURES.md#llm-based-summarization](ADVANCED_FEATURES.md)

### Semantic Search
- **Vector Database**: [ADVANCED_FEATURES.md#vector-database](ADVANCED_FEATURES.md)
- **Embeddings**: [CHROMADB_SETUP.md](CHROMADB_SETUP.md)
- **Hybrid Retrieval**: [AGENTIC_QUERY_PIPELINE.md#hybrid-strategy](AGENTIC_QUERY_PIPELINE.md)

## 🎯 Documentation by Use Case

### For New Users
1. Start with [../README.md](../README.md) - Installation and basic usage
2. Read [ADVANCED_FEATURES.md](ADVANCED_FEATURES.md) - Understanding new features
### For New Users
1. Start with [QUICKSTART.md](QUICKSTART.md) - Web Chat quick start
2. Read [../README.md](../README.md) - Full project overview
3. Explore [AGENTIC_QUERY_PIPELINE.md](AGENTIC_QUERY_PIPELINE.md) - Understand the Agentic system

### For Existing Users (v2.x → v3.0)
1. Read [CURRENT_STATUS.md](CURRENT_STATUS.md) - See what's new in v3.0
2. Review [AGENTIC_QUERY_PIPELINE.md](AGENTIC_QUERY_PIPELINE.md) - Learn Agentic RAG
3. Try the Web Chat at http://localhost:8000

### For Developers
1. Study [AGENTIC_QUERY_PIPELINE.md](AGENTIC_QUERY_PIPELINE.md) - System architecture
2. Review implementation files:
   - `query/agentic/engine.py` - Main query engine
   - `query/agentic/reasoning_loop.py` - Multi-iteration reasoning
   - `query/agentic/planner.py` - Query planning
   - `app/api.py` - FastAPI backend
   - `frontend/src/components/` - React components

### For Researchers
1. Read [COMPARISON_WITH_LIGHTRAG.md](COMPARISON_WITH_LIGHTRAG.md) - RAG comparison
2. Check [AGENTIC_QUERY_PIPELINE.md](AGENTIC_QUERY_PIPELINE.md) - Agentic approach
3. Review native thinking capture implementation

## 🔧 Implementation Reference

### Core Modules

| Module | Description | Documentation |
|--------|-------------|---------------|
| `storage/vector_storage.py` | Vector database with semantic search | [ADVANCED_FEATURES.md](ADVANCED_FEATURES.md#2-vector-database-for-semantic-search) |
| `storage/keyed_lock.py` | Fine-grained locking mechanism | [ADVANCED_FEATURES.md](ADVANCED_FEATURES.md#3-concurrent-access-control-with-keyed-locking) |
| `storage/summarization.py` | LLM-based map-reduce summarization | [ADVANCED_FEATURES.md](ADVANCED_FEATURES.md#1-llm-based-entity-deduplication--summarization) |
| `storage/graph_operations.py` | Advanced entity/relationship ops | [ADVANCED_FEATURES.md](ADVANCED_FEATURES.md#4-advanced-relationship-merging) |
| `storage/base.py` | Base classes and interfaces | All above |

### Examples

| Example | Description | Location |
|---------|-------------|----------|
| Basic Usage | Simple extraction pipeline | [../README.md](../README.md#-sử-dụng) |
| Advanced Features | All v2.0 features demonstrated | [../examples/advanced_features_demo.py](../examples/advanced_features_demo.py) |
| Entity Summarization | LLM-based deduplication | [ADVANCED_FEATURES.md](ADVANCED_FEATURES.md#-example-1-full-pipeline-with-all-features) |
| Vector Search | Semantic entity search | [ADVANCED_FEATURES.md](ADVANCED_FEATURES.md#-example-1-full-pipeline-with-all-features) |
| Concurrent Updates | Thread-safe operations | [ADVANCED_FEATURES.md](ADVANCED_FEATURES.md#-example-3-concurrent-updates) |

## 📊 Feature Matrix

| Feature | Status | Documentation | Example |
|---------|--------|---------------|--------|
| LLM Summarization | ✅ Complete | [ADVANCED_FEATURES.md](ADVANCED_FEATURES.md#1-llm-based-entity-deduplication--summarization) | [demo.py](../examples/advanced_features_demo.py) |
| Vector Database | ✅ Complete | [ADVANCED_FEATURES.md](ADVANCED_FEATURES.md#2-vector-database-for-semantic-search) | [demo.py](../examples/advanced_features_demo.py) |
| Keyed Locking | ✅ Complete | [ADVANCED_FEATURES.md](ADVANCED_FEATURES.md#3-concurrent-access-control-with-keyed-locking) | [demo.py](../examples/advanced_features_demo.py) |
| Relationship Merging | ✅ Complete | [ADVANCED_FEATURES.md](ADVANCED_FEATURES.md#4-advanced-relationship-merging) | [demo.py](../examples/advanced_features_demo.py) |
| ChromaDB Real-time Sync | ✅ v2.1 | [CHROMADB_SETUP.md](CHROMADB_SETUP.md) | N/A |
| Neo4j Dual Labels | ✅ v2.1 | [CURRENT_STATUS.md](CURRENT_STATUS.md) | N/A |
| Parallel Processing | ⏸️ Intentionally disabled | [COMPARISON_WITH_LIGHTRAG.md](COMPARISON_WITH_LIGHTRAG.md#-intentionally-not-implemented-15) | N/A |

## 🆘 Troubleshooting

### Common Issues
- **API Rate Limits**: See [MIGRATION_GUIDE.md](MIGRATION_GUIDE.md#issue-1-nano-vectordb-not-found)
- **Slow Embeddings**: See [MIGRATION_GUIDE.md](MIGRATION_GUIDE.md#issue-2-embeddings-are-slow)
- **Deadlocks**: See [MIGRATION_GUIDE.md](MIGRATION_GUIDE.md#issue-3-deadlocks-with-keyed-locking)
- **Migration Issues**: See [MIGRATION_GUIDE.md](MIGRATION_GUIDE.md#-troubleshooting)

## 📞 Support

- **Issues**: Open an issue in the repository
- **Questions**: Check [ADVANCED_FEATURES.md](ADVANCED_FEATURES.md) first
- **Migration Help**: See [MIGRATION_GUIDE.md](MIGRATION_GUIDE.md)

## 🔄 Version History

### v3.0.0 (February 9, 2026)
- ✅ **Agentic RAG System** with multi-iteration reasoning loop
- ✅ **Native Gemini Thinking** capture and display
- ✅ **Web Chat Interface** with React + Tailwind CSS
- ✅ **FastAPI Backend** with SSE streaming
- ✅ **Detailed Reasoning Steps** display with expandable entities/articles
- ✅ **Interactive Citations** with click-to-scroll
- ✅ **Gemini 3 Flash/Pro** support
- ✅ **Query Planning** with complexity analysis
- ✅ **Self-Reflection** for answer verification
- 🐛 Fixed full content display in citations
- 🐛 Fixed API config consistency

### v2.1.0 (January 18, 2026)
- ✅ ChromaDB real-time sync (after each article)
- ✅ Neo4j dual labels (`Entity_legal_vn:TYPE`)
- ✅ Relationship naming without prefix
- ✅ DOCX parser improvements for chapter names
- 🐛 Fixed Gemini embedding nested list bug
- 🐛 Fixed CHUONG/DIEU name duplication

### v2.0.0 (January 15, 2026)
- ✅ Added LLM-based entity summarization
- ✅ Added vector database for semantic search
- ✅ Added keyed locking for thread safety
- ✅ Added advanced relationship merging

---

**Last Updated**: February 9, 2026  
**Version**: 3.0.0
- ✅ Added keyed locking for concurrent safety
- ✅ Added advanced relationship merging
- 📚 Added comprehensive documentation

### v1.0.0 (Previous)
- Basic entity extraction
- Simple graph building
- NetworkX and Neo4j support

---

**Last Updated**: January 18, 2026  
**Version**: 2.1.0  
**Maintained by**: Legal Graph RAG Team
