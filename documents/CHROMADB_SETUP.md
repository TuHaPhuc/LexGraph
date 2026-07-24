# ChromaDB + Graph Visualization Setup

Hướng dẫn sử dụng ChromaDB Cloud và visualization cho Legal Knowledge Graph.

## 🆕 Real-time Sync (v2.1)

Từ version 2.1, ChromaDB được **tự động sync** sau mỗi điều được xử lý (giống Neo4j).

### Config trong `storage_config.yaml`:
```yaml
storage_pipeline:
  use_chromadb: true
  chromadb_realtime_sync: true  # Tự động sync sau mỗi điều
```

### Lợi ích:
- ✅ Không cần chạy `load_existing_graph.py` riêng
- ✅ Data luôn đồng bộ giữa Neo4j và ChromaDB
- ✅ Incremental updates - chỉ thêm entities mới

## 🚀 Quick Start

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Set up Environment

Copy `.env.example` to `.env` và điền thông tin:

```bash
cp .env.example .env
```

Sau đó edit `.env`:

```env
# Gemini API (required)
GEMINI_API_KEY=your_gemini_api_key_here

# ChromaDB Cloud (required)
CHROMA_API_KEY=your_chroma_api_key_here
CHROMA_TENANT=your_chroma_tenant_id_here
CHROMA_DATABASE=Dev
```

### 3. Test ChromaDB Connection

```bash
python scripts/load_existing_graph.py --test
```

## 📊 Step-by-Step Workflow

### Step 1: Extract Graph (with Real-time Sync)

```bash
# Extract từ 3 documents (test) - Tự động sync Neo4j + ChromaDB
python main.py --limit 3 --verbose

# This will:
# - Create outputs/legal_kg_YYYYMMDD_HHMMSS.graphml
# - Sync entities to Neo4j (real-time)
# - Sync embeddings to ChromaDB (real-time)
```

### Step 2: Load Graph to ChromaDB (Manual - Nếu cần)

**Lưu ý:** Bước này chỉ cần nếu:
- Bạn đã tắt `chromadb_realtime_sync`
- Bạn muốn re-upload từ GraphML file cũ

```bash
python scripts/load_existing_graph.py
```

**Output:**
- Uploads entities to ChromaDB collection: `legal_entities_collection`
- Uploads relationships to ChromaDB collection: `legal_relationships_collection`
- Uses **gemini-embedding-001** for embeddings
- Saves summary to `outputs/chromadb_upload_summary.json`

**Expected time:** ~2-5 minutes depending on graph size

### Step 3: Visualize Graph

```bash
python scripts/visualize_graph.py
```

**Output:**
- Creates interactive HTML visualization
- Saves to `outputs/graph_visualization.html`
- Opens automatically in browser

**Options:**
```bash
# Filter by node types
python scripts/visualize_graph.py --filter CA_NHAN TO_CHUC

# Custom output file
python scripts/visualize_graph.py --output my_graph.html

# Custom dimensions
python scripts/visualize_graph.py --height 1200px --width 100%
```

### Step 4: Semantic Search Demo

```bash
# Run demo queries
python scripts/semantic_search_demo.py --demo

# Interactive mode
python scripts/semantic_search_demo.py --interactive

# Single query
python scripts/semantic_search_demo.py --query "Ai có quyền ban hành nghị định?"

# Search specific type
python scripts/semantic_search_demo.py --query "trách nhiệm hình sự" --type relationship
```

## 📁 Files Created

```
leagal_graph_rag/
├── storage/
│   └── chroma_storage.py          # ChromaDB adapter (NEW)
├── scripts/
│   ├── load_existing_graph.py     # Load GraphML → ChromaDB (NEW)
│   ├── visualize_graph.py         # Graph visualization (NEW)
│   └── semantic_search_demo.py    # Search demo (NEW)
├── outputs/
│   ├── legal_kg_*.graphml         # Graph data
│   ├── graph_visualization.html   # Interactive visualization (NEW)
│   └── chromadb_upload_summary.json  # Upload stats (NEW)
└── requirements.txt               # Updated dependencies
```

## � Batch Upload vs Real-time Sync

| Feature | Batch Upload | Real-time Sync |
|---------|--------------|----------------|
| **When** | After extraction | During extraction |
| **Command** | `load_existing_graph.py` | Automatic |
| **Speed** | Fast (batch) | Slightly slower |
| **Data freshness** | Manual refresh | Always current |
| **Config** | N/A | `chromadb_realtime_sync: true` |
| **Best for** | Re-uploading old graphs | New extractions |

## �🔧 Configuration

### Environment Variables (.env)

All sensitive credentials are stored in `.env` file (not committed to git):

```env
GEMINI_API_KEY=your_gemini_api_key_here
CHROMA_API_KEY=your_chroma_api_key_here
CHROMA_TENANT=your_chroma_tenant_id_here
CHROMA_DATABASE=Dev
```

⚠️ **Security Note:** Never commit `.env` file to version control!

### Embedding Model

- **Model:** gemini-embedding-001
- **Dimension:** 768
- **Task Type:** 
  - `retrieval_document` for indexing
  - `retrieval_query` for search

### Extraction Model

- **Model:** gemini-2.0-flash
- **Configuration:** See `config/settings.py`

## 🎨 Visualization Features

### Node Colors by Type

- 🔴 Red: Documents (VAN_BAN)
- 🔵 Blue: Articles (DIEU_LUAT)
- 🟢 Green: Person (CA_NHAN)
- 🟡 Yellow: Organization (TO_CHUC)
- 🟣 Purple: State Agency (CO_QUAN_NHA_NUOC)
- 🔶 Orange: Punishment (HINH_PHAT)
- And more...

### Interactive Features

- **Zoom:** Mouse wheel
- **Pan:** Click and drag
- **Node details:** Hover over nodes
- **Edge details:** Hover over edges
- **Physics simulation:** Automatic layout

## 🔍 Semantic Search Examples

### Entity Search

```bash
# Find who can issue decrees
python scripts/semantic_search_demo.py -q "Ai có quyền ban hành nghị định?"

# Find traffic violations
python scripts/semantic_search_demo.py -q "Người vi phạm giao thông"

# Find ministers
python scripts/semantic_search_demo.py -q "Bộ trưởng"
```

### Relationship Search

```bash
# Find criminal responsibilities
python scripts/semantic_search_demo.py -q "trách nhiệm hình sự" -t relationship

# Find rights and obligations
python scripts/semantic_search_demo.py -q "quyền và nghĩa vụ" -t relationship
```

### Interactive Mode

```bash
python scripts/semantic_search_demo.py --interactive
```

Then use commands:
- `entity <query>` - Search entities
- `rel <query>` - Search relationships
- `quit` - Exit

## 📈 Statistics

After loading to ChromaDB, check statistics:

```python
from storage.chroma_storage import EntityVectorStorage, RelationshipVectorStorage

# Get stats
entity_stats = entity_vdb.storage.get_statistics()
print(entity_stats)
# {
#   "namespace": "legal_entities",
#   "total_vectors": 115,
#   "collection_name": "legal_entities_collection",
#   "database": "Dev"
# }
```

## hromaDB credentials not found in environment variables
```

**Solution:** 
1. Make sure `.env` file exists in project root
2. Verify credentials are correct:
```env
CHROMA_API_KEY=your_actual_key
CHROMA_TENANT=your_actual_tenant
CHROMA_DATABASE=Dev
```
3. Run test: `python scripts/load_existing_graph.py --test`
```
❌ Connection failed: Authentication error
```

**Solution:** Verify credentials in scripts or contact ChromaDB admin.

### Issue 2: No GraphML File Found

```
❌ No GraphML API Keys Not Found

```
❌ GEMINI_API_KEY not found
❌ ChromaDB credentials not found
```

**Solution:** Verify all required keys in `.env` file:
```env
GEMINI_API_KEY=your_key_here
CHROMA_API_KEY=your_chroma_key
CHROMA_TENANT=your_tenant_id
CHROMA_DATABASE=DevNot Found

```
❌ GEMINI_API_KEY not found
```

**Solution:** Add to `.env` file:
```env
GEMINI_API_KEY=your_key_here
```

### Issue 4: Rate Limit Errors

If you hit Gemini API rate limits during embedding:

**Solution:** The script includes delays between batches. Wait and retry.

## 🔄 Update Workflow

If you re-run extraction with more documents:

```bash
# 1. Extract with more documents
python main.py --limit 10

# 2. Re-upload to ChromaDB (will update existing vectors)
python scripts/load_existing_graph.py

# 3. Re-visualize
python scripts/visualize_graph.py
```

## 📚 Next Steps

1. ✅ **Extract full graph:** Run `python main.py` for all 31 documents
2. ✅ **Upload to ChromaDB:** Run load script
3. ✅ **Explore visually:** Open HTML visualization
4. ✅ **Test semantic search:** Try various queries
5. 🔜 **Build RAG system:** Integrate ChromaDB with query engine
6. 🔜 **Deploy API:** Create FastAPI endpoints for search
7. 🔜 **Build UI:** Streamlit/React interface

## 💡 Tips

- **Visualization:** For large graphs (>500 nodes), use filtering or Gephi desktop tool
- **Search quality:** More diverse queries → better understanding of coverage
- **Performance:** ChromaDB Cloud handles 10K+ vectors efficiently
- **Cost:** Gemini embeddings are very affordable (~$0.0001 per 1K tokens)

## 📞 Support

Issues? Check:
1. Dependencies installed: `pip list | grep chroma`
2. Environment variables set: Check `.env`
3. ChromaDB accessible: Run connection test
4. Graph file exists: Check `outputs/` folder

---

**Created:** January 15, 2026  
**Model Configuration:**
- Embedding: gemini-embedding-001
- Extraction: gemini-2.0-flash
