# Quick Start Guide - Legal Knowledge Graph & Chat System

Hướng dẫn chi tiết từng bước để sử dụng hệ thống chatbot pháp luật và extract knowledge graph.

---

## 🌟 Quick Start: Web Chat Interface

### Cách nhanh nhất để bắt đầu (1 phút)

```bash
# 1. Cài đặt dependencies
pip install -r requirements.txt

# 2. Khởi động server
python -m uvicorn app.api:app --reload --port 8000

# 3. Mở trình duyệt
# Truy cập: http://localhost:8000
```

### Sử dụng Chat Interface

1. **Nhập câu hỏi** vào ô chat, ví dụ:
   - "Thời gian thử việc tối đa là bao lâu?"
   - "Điều kiện để kết hôn theo pháp luật Việt Nam?"
   - "Quy định về nghỉ phép năm?"

2. **Chọn Strategy** (optional):
   - **Local**: Entity-focused, tốt cho câu hỏi cụ thể
   - **Hybrid**: Kết hợp (default, recommended)
   - **Global**: Relationship-focused

3. **Xem quá trình suy luận**:
   - **Thinking section** (tím): Quá trình suy nghĩ của AI
   - **Reasoning steps**: Các bước xử lý chi tiết
   - Click để expand xem entities, articles cụ thể

4. **Xem trích dẫn**:
   - Click vào `[1]`, `[2]` trong câu trả lời
   - Scroll đến điều luật và highlight
   - Expand để xem full content

---

## 💻 CLI Query Mode

```bash
# Interactive mode
python query_cli.py

# Single question
python query_cli.py --query "Tuổi nghỉ hưu của nam giới?"

# With strategy
python query_cli.py --query "..." --strategy local
```

---

## 📋 Bước 1: Cài đặt Dependencies

```bash
# Trong thư mục project
pip install -r requirements.txt
```

**Kiểm tra cài đặt thành công:**
```bash
python -c "import chromadb, networkx, google.generativeai; print('✓ All packages installed')"
```

---

## 🔑 Bước 2: Cấu hình Credentials

### 2.1 Tạo file .env

Copy file template:
```bash
copy .env.example .env
```

### 2.2 Điền thông tin vào .env

Mở file `.env` và điền credentials:

```env
# Gemini API Key (bắt buộc)
GEMINI_API_KEY=your_gemini_api_key_here

# ChromaDB Cloud Credentials (bắt buộc)
CHROMA_API_KEY=your_chroma_api_key_here
CHROMA_TENANT=your_chroma_tenant_id_here
CHROMA_DATABASE=Dev

# Neo4j AuraDB (bắt buộc)
NEO4J_URI=neo4j+s://your-instance.databases.neo4j.io
NEO4J_USER=neo4j
NEO4J_PASSWORD=your_neo4j_password_here
```

**⚠️ Quan trọng:** Thay các giá trị `your_..._here` bằng credentials thật của bạn.

### 2.3 Test Connection

```bash
# Test ChromaDB connection
python scripts/load_existing_graph.py --test
```

**Kết quả mong đợi:**
```
✓ ChromaDB connection successful!
✓ Existing collections: [...]
```

---

## 🚀 Bước 3: Extract Knowledge Graph (Nếu cần rebuild data)

### 3.1 Test với 1 document (nhanh - 1-2 phút)

```bash
python main.py --limit 1 --verbose
```

**Lưu ý:** Pipeline sẽ tự động:
- Trích xuất entities/relationships từ JSON
- Sync real-time đến Neo4j AuraDB
- Sync real-time đến ChromaDB Cloud

**Kết quả:**
- File: `outputs/legal_kg_YYYYMMDD_HHMMSS.graphml`
- File: `outputs/legal_kg_YYYYMMDD_HHMMSS.json`
- File: `outputs/extraction_stats_YYYYMMDD_HHMMSS.json`
- Neo4j: Nodes với dual labels (`Entity_legal_vn:TYPE`)
- ChromaDB: Vector embeddings cho semantic search

### 3.2 Kiểm tra kết quả

```bash
# Xem statistics
type outputs\extraction_stats_*.json
```

**Ví dụ output:**
```json
{
  "total_documents": 1,
  "processed_articles": 6,
  "total_entities": 115,
  "total_relationships": 91,
  "processing_time_seconds": 50.98
}
```

### 3.3 Extract với 3 documents (đầy đủ hơn - 5-10 phút)

```bash
python main.py --limit 3 --verbose
```

### 3.4 Extract toàn bộ 31 documents (production - 6-10 giờ)

⚠️ **Chỉ chạy khi đã test thành công với 1-3 documents!**

```bash
python main.py --verbose
```

### 3.5 Các options mới (v2.1)

```bash
# Xóa Neo4j database trước khi import
python main.py --clean-neo4j --limit 1

# Xóa ChromaDB collections trước khi sync
python main.py --clean-chromadb --limit 1

# Process một file duy nhất
python main.py --single "data/inputs/Luat-38-2013-QH13-Viec-lam-2013.json"

# Tắt ChromaDB sync (chỉ dùng Neo4j)
python main.py --no-chromadb --limit 1

# Tắt LLM summarization
python main.py --no-summarizer --limit 1
```

**Tips:**
- Chạy overnight hoặc khi không cần dùng máy
- Monitor bằng: `tail -f outputs\extraction_*.log`
- Chi phí ước tính: $1-2 (Gemini API)

---

## 📊 Bước 4: Visualize Graph

### 4.1 Tạo HTML visualization

```bash
python scripts/visualize_graph.py
```

**Kết quả:**
- File: `outputs/graph_visualization.html`
- Tự động mở trong browser

**Tính năng:**
- 🔵 Nodes màu theo loại entity
- 🔍 Hover để xem chi tiết
- ⚡ Interactive zoom/pan
- 🎨 Physics simulation

### 4.2 Filter visualization (optional)

```bash
# Chỉ hiện entities quan trọng
python scripts/visualize_graph.py --filter CA_NHAN TO_CHUC CO_QUAN_NHA_NUOC

# Custom output
python scripts/visualize_graph.py --output my_custom_graph.html
```

---

## 🔍 Bước 5: Upload to ChromaDB & Semantic Search

### 5.1 Upload graph to ChromaDB

```bash
python scripts/load_existing_graph.py
```

**Quá trình:**
1. Load GraphML file
2. Extract entities và relationships
3. Generate embeddings với **gemini-embedding-001**
4. Upload to ChromaDB Cloud

**Thời gian:** 2-5 phút (tùy số lượng entities)

**Kết quả:**
```
✓ Entities uploaded: 115
✓ Relationships uploaded: 91
✓ ChromaDB Database: Dev
✓ Collections:
  - legal_entities_collection
  - legal_relationships_collection
```

### 5.2 Test Semantic Search

#### Demo Mode (tự động chạy queries)

```bash
python scripts/semantic_search_demo.py --demo
```

#### Interactive Mode

```bash
python scripts/semantic_search_demo.py --interactive
```

**Ví dụ queries:**
```
💬 Your query: Ai có quyền ban hành nghị định?
💬 Your query: entity Bộ trưởng
💬 Your query: rel trách nhiệm hình sự
💬 Your query: quit
```

#### Single Query

```bash
# Search entities
python scripts/semantic_search_demo.py -q "Ai có quyền ban hành nghị định?"

# Search relationships
python scripts/semantic_search_demo.py -q "trách nhiệm hình sự" -t relationship

# Top 10 results
python scripts/semantic_search_demo.py -q "Người vi phạm giao thông" -k 10
```

---

## 📁 Kết quả Output

Sau khi hoàn tất, bạn sẽ có:

```
outputs/
├── legal_kg_20260115_150432.json              # Graph data (JSON)
├── legal_kg_20260115_150432.graphml           # Graph cho visualization
├── extraction_stats_20260115_150432.json      # Statistics
├── extraction_20260115_150341.log             # Processing logs
├── graph_visualization.html                   # Interactive visualization
└── chromadb_upload_summary.json               # Upload summary

ChromaDB Cloud:
├── legal_entities_collection                  # 115 entities with embeddings
└── legal_relationships_collection             # 91 relationships with embeddings
```

---

## 🔧 Troubleshooting

### ❌ "GEMINI_API_KEY not found"

**Giải pháp:**
1. Kiểm tra file `.env` có trong thư mục project
2. Mở `.env` và verify `GEMINI_API_KEY=...` có giá trị
3. Restart terminal sau khi edit `.env`

### ❌ "ChromaDB credentials not found"

**Giải pháp:**
1. Mở `.env` và verify:
```env
CHROMA_API_KEY=your_chroma_api_key_here
CHROMA_TENANT=your_chroma_tenant_id_here
CHROMA_DATABASE=Dev
```
2. Chạy test: `python scripts/load_existing_graph.py --test`

### ❌ "No GraphML files found"

**Giải pháp:**
1. Chạy extraction trước: `python main.py --limit 1`
2. Kiểm tra folder `outputs/` có file `.graphml`

### ❌ Rate limit errors

**Giải pháp:**
- Script đã có rate limiting built-in
- Đợi 1-2 phút và thử lại
- Giảm `--limit` nếu test

---

## 🎯 Workflow Khuyến nghị

### Lần đầu (Test):

```bash
# 1. Cài đặt
pip install -r requirements.txt

# 2. Cấu hình .env
copy .env.example .env
# (Edit .env với credentials)

# 3. Test connection
python scripts/load_existing_graph.py --test

# 4. Extract 1 document (test)
python main.py --limit 1 --verbose

# 5. Visualize
python scripts/visualize_graph.py

# 6. Upload to ChromaDB
python scripts/load_existing_graph.py

# 7. Test search
python scripts/semantic_search_demo.py --demo
```

### Production (Full extraction):

```bash
# 1. Extract all 31 documents (overnight)
python main.py --verbose

# 2. Upload to ChromaDB
python scripts/load_existing_graph.py

# 3. Create visualization
python scripts/visualize_graph.py

# 4. Start querying!
python scripts/semantic_search_demo.py --interactive
```

---

## 📊 Expected Performance

| Task | Time | Cost | Output |
|------|------|------|--------|
| Extract 1 doc | 1-2 min | ~$0.02 | ~115 entities, ~91 relationships |
| Extract 3 docs | 5-10 min | ~$0.10 | ~300-400 entities |
| Extract 31 docs | 6-10 hours | $1-2 | ~1,500-3,500 entities |
| Upload ChromaDB | 2-5 min | Free | Vector embeddings |
| Visualization | 10-30 sec | Free | HTML file |
| Semantic Search | <1 sec | Free | Top-K results |

---

## 🎉 Next Steps

Sau khi hoàn tất setup:

1. ✅ **Use Web Chat** - Mở http://localhost:8000 và hỏi đáp
2. ✅ **Try CLI Query** - `python query_cli.py` cho interactive mode
3. ✅ **Explore Reasoning** - Xem chi tiết entities/articles trong reasoning steps
4. ✅ **Check Citations** - Click vào trích dẫn để xem điều luật đầy đủ
5. 🔜 **Add more data** - Extract thêm văn bản pháp luật vào graph

---

## 📚 Tài liệu bổ sung

- [CURRENT_STATUS.md](CURRENT_STATUS.md) - Trạng thái hiện tại
- [AGENTIC_QUERY_PIPELINE.md](AGENTIC_QUERY_PIPELINE.md) - Chi tiết hệ thống Agentic RAG
- [CHROMADB_SETUP.md](CHROMADB_SETUP.md) - Chi tiết về ChromaDB setup
- [ADVANCED_FEATURES.md](ADVANCED_FEATURES.md) - Advanced features
- [README.md](../README.md) - Project overview

---

## 💬 Support

Nếu gặp vấn đề, check:
1. ✅ Dependencies installed: `pip list`
2. ✅ `.env` file configured correctly
3. ✅ ChromaDB connection test passed
4. ✅ Gemini API key valid
5. ✅ Neo4j connection working

---

**Happy Querying! 🚀**

**Version**: 3.0.0  
**Last Updated**: February 9, 2026
