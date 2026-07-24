# Hệ thống Truy vấn Knowledge Graph Pháp luật Việt Nam

## Tổng quan

Hệ thống truy vấn Knowledge Graph pháp luật Việt Nam, được thiết kế dựa trên kiến trúc LightRAG với 3 chế độ truy vấn: LOCAL, GLOBAL, và HYBRID.

**Ngày cập nhật:** 2026-01-18

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                         Query Engine                             │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────────────┐   │
│  │   Keyword    │  │   Context    │  │     Response         │   │
│  │  Extractor   │──│  Retriever   │──│    Generator         │   │
│  │  (Gemini)    │  │ (Neo4j+VDB)  │  │    (Gemini)          │   │
│  └──────────────┘  └──────────────┘  └──────────────────────┘   │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
                      ┌───────────────┐
                      │    Neo4j      │
                      │  AuraDB       │
                      │ (Knowledge    │
                      │   Graph)      │
                      └───────────────┘
```

**Lưu ý:** Hiện tại chỉ sử dụng Neo4j text search (không dùng ChromaDB vector search).

## Query Pipeline

### Bước 1: Keyword Extraction (KeywordExtractor)

Sử dụng Gemini LLM (`gemini-2.0-flash`) để trích xuất 2 loại keywords từ câu hỏi:

| Loại | Mô tả | Ví dụ |
|------|-------|-------|
| **high_level_keywords** | Khái niệm, chủ đề trừu tượng | "quyền lợi", "việc làm", "người lao động" |
| **low_level_keywords** | Thực thể cụ thể, tên riêng | "Luật Việc làm", "Điều 15", "Bộ luật Lao động" |

**Prompt template (xem `query/prompts.py`):**
```
Bạn là chuyên gia phân tích văn bản pháp luật Việt Nam.

Nhiệm vụ: Phân tích câu hỏi và trích xuất từ khóa theo 2 cấp độ:

1. **high_level_keywords**: Các khái niệm, chủ đề trừu tượng (concepts)
2. **low_level_keywords**: Các thực thể cụ thể, tên riêng (entities)

Câu hỏi: {query}

Trả lời theo format JSON:
{
  "high_level_keywords": ["khái niệm 1", "khái niệm 2"],
  "low_level_keywords": ["thực thể 1", "thực thể 2"]
}
```

### Bước 2: Context Retrieval (ContextRetriever)

Tùy theo mode, retriever sẽ tìm kiếm khác nhau:

#### LOCAL Mode
```
low_level_keywords → Neo4j Text Search Entities → Get Entities → Traverse Relationships (1-hop)
```
- Phù hợp cho câu hỏi về thực thể cụ thể
- Ví dụ: "Người sử dụng lao động có nghĩa vụ gì?"

#### GLOBAL Mode  
```
high_level_keywords → Neo4j Search Relationships → Get Relationships → Get Connected Entities
```
- Phù hợp cho câu hỏi về khái niệm, mối quan hệ
- Ví dụ: "Mối quan hệ giữa quyền và nghĩa vụ trong hợp đồng lao động?"

#### HYBRID Mode (Recommended)
```
LOCAL retrieval + GLOBAL retrieval → Merge & Deduplicate
```
- Kết hợp cả hai, phù hợp cho hầu hết câu hỏi
- **Recommended** cho production

### Bước 3: Response Generation (ResponseGenerator)

Đưa context (entities, relationships, chunks) vào prompt và dùng Gemini để sinh câu trả lời.

## CLI Usage

### Single Query
```bash
cd leagal_graph_rag

# Default HYBRID mode
python query_cli.py "Người lao động có những quyền gì theo Luật Việc làm?"

# Specify mode
python query_cli.py "Người lao động có những quyền gì?" --mode local
python query_cli.py "Quan hệ lao động được quy định như thế nào?" --mode global
python query_cli.py "Điều kiện để được hưởng trợ cấp thất nghiệp?" --mode hybrid
```

### Interactive Mode
```bash
python query_cli.py --interactive
```

Commands trong interactive mode:
- `/local` - Chuyển sang LOCAL mode
- `/global` - Chuyển sang GLOBAL mode  
- `/hybrid` - Chuyển sang HYBRID mode
- `/quit` hoặc `/exit` - Thoát

## Kết quả Query

### Output JSON Structure

Mỗi query được lưu vào `query/ket_qua/` với format:
```
query_YYYYMMDD_HHMMSS_{query_slug}.json
```

**Ví dụ file:** `query_20260118_171056_Người_lao_động_có_những_quyền_.json`

```json
{
  "timestamp": "2026-01-18T17:10:56.421302",
  "query": "Người lao động có những quyền gì theo Luật Việc làm?",
  "mode": "hybrid",
  "keywords": {
    "high_level": ["quyền lợi", "việc làm", "người lao động"],
    "low_level": ["Luật Việc làm"],
    "extraction_prompt": "..."
  },
  "context": {
    "entities": [...],
    "relationships": [...],
    "chunks": [],
    "summary": {
      "num_entities": 19,
      "num_relationships": 24,
      "num_chunks": 0
    }
  },
  "response_generation": {
    "prompt": "...",
    "formatted_context": "...",
    "answer": "..."
  },
  "references": [...],
  "metadata": {
    "top_k": 10,
    "mode": "hybrid"
  }
}
```

### Entity Format trong Context

> ⚠️ **v2.2+**: `source_ids` phải có format: `"Điều X. Title - Law Name"`

```json
{
  "id": "bd1f31aafebd",
  "name": "Người Lao Động",
  "entity_type": "CA_NHAN",
  "description": "Cá nhân làm việc theo hợp đồng lao động",
  "source_ids": ["Điều 17. Hành vi người sử dụng lao động không được làm - Bộ luật Lao động 2019"],
  "similarity": 0.0
}
```

### Relationship Format trong Context
```json
{
  "source_entity": "Luật Việc Làm 2013",
  "target_entity": "Người Lao Động",
  "relation_type": "ÁP_DỤNG_ĐỐI_VỚI",
  "description": "Luật Việc làm 2013 áp dụng đối với người lao động",
  "source_ids": ["Điều 2. Đối tượng áp dụng - Luật Việc làm 2013"],
  "similarity": 0.0
}
```

## Data Classes

### ExtractedKeywords
```python
@dataclass
class ExtractedKeywords:
    high_level: List[str]  # Concepts (khái niệm trừu tượng)
    low_level: List[str]   # Entities (thực thể cụ thể)
```

### RetrievedEntity
```python
@dataclass
class RetrievedEntity:
    id: str
    name: str
    entity_type: str
    description: str
    source_ids: List[str]  # Điều khoản nguồn
    similarity: float = 0.0
```

### RetrievedRelationship
```python
@dataclass
class RetrievedRelationship:
    source_entity: str
    target_entity: str
    relation_type: str
    description: str
    source_ids: List[str]
    similarity: float = 0.0
```

### RetrievedContext
```python
@dataclass
class RetrievedContext:
    entities: List[RetrievedEntity]
    relationships: List[RetrievedRelationship]
    chunks: List[Dict[str, Any]]
```

### QueryResult
```python
@dataclass
class QueryResult:
    query: str
    mode: QueryMode
    answer: str
    keywords: ExtractedKeywords
    context: RetrievedContext
    references: List[Dict[str, Any]]
    metadata: Dict[str, Any]
```

## Programmatic API

### Basic Usage
```python
from query import LegalQueryEngine, QueryMode

# Initialize
engine = LegalQueryEngine(
    gemini_api_key="...",
    neo4j_uri="neo4j+s://xxx.databases.neo4j.io",
    neo4j_user="neo4j",
    neo4j_password="...",
    neo4j_workspace="legal_vn"
)

# Query
result = engine.query(
    "Người lao động có những quyền gì theo Luật Việc làm?",
    mode=QueryMode.HYBRID
)

print(result.answer)
print(f"Found {len(result.context.entities)} entities")
print(f"Found {len(result.context.relationships)} relationships")

# Cleanup
engine.close()
```

### Convenience Methods
```python
# LOCAL mode
result = engine.query_local("Người sử dụng lao động là gì?")

# GLOBAL mode
result = engine.query_global("Quyền và nghĩa vụ trong quan hệ lao động")

# HYBRID mode (default)
result = engine.query_hybrid("Điều kiện để được hưởng trợ cấp thất nghiệp")
```

## Configuration

Query system đọc config từ `config/settings.yaml` với hỗ trợ environment variables (`${VAR_NAME}`):

```yaml
# config/settings.yaml
gemini:
  api_key: ${GEMINI_API_KEY}
  model: gemini-2.0-flash
  temperature: 0.3

neo4j:
  uri: ${NEO4J_URI}           # neo4j+s://xxx.databases.neo4j.io
  user: ${NEO4J_USER}         # neo4j
  password: ${NEO4J_PASSWORD}
  workspace: legal_vn

query:
  top_k: 10        # Số entities/relationships tối đa
  max_hops: 1      # Số bước traverse trong graph
```

## Graph Structure

Query system truy vấn Knowledge Graph với cấu trúc sau:

```
VAN_BAN_GOC (Luật gốc)
    │
    └──[CHUA_CHUONG]──► CHUONG (Chương)
                            │
                            └──[CHUA_DIEU]──► DIEU_KHOAN (Điều)
                                                  │
                                                  └──[EXTRACTED_FROM]◄── Entity_legal_vn
                                                                              │
                                                                              └──[*]──► Entity_legal_vn
```

### Node Labels
- `VAN_BAN_GOC`: Văn bản pháp luật gốc (Luật, Bộ luật)
- `VAN_BAN_QUY_PHAM`: Văn bản được tham chiếu trong entities
- `CHUONG`: Chương trong văn bản
- `DIEU_KHOAN`: Điều khoản cụ thể (có `content` đầy đủ)
- `Entity_legal_vn`: Entities được extract (người, tổ chức, khái niệm...)

### Entity Types (trong Entity_legal_vn)
- `CA_NHAN`: Cá nhân, người (người lao động, người sử dụng lao động)
- `TO_CHUC`: Tổ chức (công ty, doanh nghiệp, cơ quan)
- `CO_QUAN_NHA_NUOC`: Cơ quan nhà nước (Bộ, Sở, UBND)
- `VAN_BAN_QUY_PHAM`: Văn bản pháp luật được tham chiếu
- `DIEU_KHOAN`: Điều khoản cụ thể
- `LINH_VUC`: Lĩnh vực pháp lý
- `HANH_VI_HOP_PHAP`: Hành vi được phép
- `TAI_SAN`: Tài sản, quyền tài sản

### Relationships
- `CHUA_CHUONG`: VAN_BAN_GOC → CHUONG
- `CHUA_DIEU`: CHUONG → DIEU_KHOAN
- `EXTRACTED_FROM`: Entity → DIEU_KHOAN (truy xuất nguồn)
- Semantic relationships: Entity ↔ Entity (extracted by LLM)
  - `QUY_ĐỊNH`, `ÁP_DỤNG_ĐỐI_VỚI`, `THÔNG_QUA`
  - `ĐƯỢC_VAY_VỐN_TỪ`, `PHẢI_CÓ`, `THU_THẬP`, `CUNG_CẤP`

## Files Structure

```
leagal_graph_rag/
├── query_cli.py              # Command-line interface
├── config/
│   └── settings.yaml         # Configuration với env vars
└── query/
    ├── __init__.py           # Module exports
    ├── keyword_extractor.py  # Gemini keyword extraction
    ├── context_retriever.py  # Neo4j text search retrieval
    ├── response_generator.py # Gemini answer generation
    ├── prompts.py            # Prompt templates
    ├── query_engine.py       # Main orchestrator
    ├── result_logger.py      # Save query results to JSON
    └── ket_qua/              # Query results folder
        └── query_*.json
```

## Troubleshooting

### Không tìm thấy entities
- Kiểm tra Neo4j workspace đúng (`legal_vn`)
- Thử keywords cụ thể hơn (tên Luật, tên Entity)
- Kiểm tra entities đã được extract và upload chưa

### Context quá ngắn/dài
- Điều chỉnh `top_k` trong config (mặc định 10)
- Thử mode khác (LOCAL thường ít context hơn HYBRID)

### Câu trả lời không chính xác
- Context hiện tại chỉ có entity/relationship descriptions, chưa có nội dung điều luật đầy đủ
- Thử mode khác (LOCAL vs GLOBAL vs HYBRID)
- Kiểm tra prompts trong `prompts.py`

### Lỗi kết nối
- Kiểm tra environment variables (`NEO4J_URI`, `NEO4J_PASSWORD`, `GEMINI_API_KEY`)
- Kiểm tra Neo4j AuraDB instance đang chạy
