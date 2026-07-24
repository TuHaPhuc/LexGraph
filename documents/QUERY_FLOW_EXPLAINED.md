# Giải thích chi tiết Query Flow (Hiện tại & Kế hoạch Vector Search)

**Ngày:** 2026-01-18  
**Cập nhật:** 2026-03-04

> **⚠️ LƯU Ý (March 2026):** Document này mô tả flow cũ (text search trực tiếp vào Neo4j).  
> Hệ thống hiện đang sử dụng **Agentic Query Pipeline** với:
> - **Score-based pre-filter** (name=+3, source_ids=+2, desc=+1) thay vì boolean text match  
> - **Law-name shortcut** trong `retrieve_local()` và `retrieve_global()` — bypass entity selection khi keywords khớp tên luật  
> - **Law grouping** trong LLM entity selection — entities grouped by source law  
> - **Score normalization**: `min(raw_score / 20.0, 0.95)` thay vì `score / 10.0`  
> - Xem chi tiết tại `documents/AGENTIC_WORKFLOW_DETAILED.md` (CHANGELOG March 2026)

## 📋 Tóm tắt

Hiện tại query system dùng **Neo4j text search** (exact/substring matching).  
Plan: Tích hợp **ChromaDB vector search** để có semantic matching tốt hơn.

---

## 🔍 CÁCH QUERY HIỆN TẠI (Text Search)

### Bước 1: Extract Keywords từ câu hỏi

**Input:** Câu hỏi của user
```
"Người lao động có hành vi vi phạm kỷ luật lao động nào sau đây thì bị xử lý kỷ luật sa thải?"
```

**Code:** `query/keyword_extractor.py`
```python
# Dùng Gemini LLM để extract 2 loại keywords
def extract(self, query: str) -> ExtractedKeywords:
    prompt = f"""
    Bạn là chuyên gia phân tích văn bản pháp luật Việt Nam.
    
    Nhiệm vụ: Phân tích câu hỏi và trích xuất từ khóa theo 2 cấp độ:
    
    1. **high_level_keywords**: Các khái niệm, chủ đề trừu tượng (concepts)
       - Ví dụ: "quyền lợi", "trách nhiệm pháp lý", "quan hệ lao động"
       
    2. **low_level_keywords**: Các thực thể cụ thể, tên riêng (entities)
       - Ví dụ: "người lao động", "Bộ Công an", "Luật Doanh nghiệp"
    
    Câu hỏi: {query}
    
    Trả lời theo format JSON:
    {{
      "high_level_keywords": ["khái niệm 1", "khái niệm 2"],
      "low_level_keywords": ["thực thể 1", "thực thể 2"]
    }}
    """
    
    # Call Gemini API
    response = self.model.generate_content(prompt)
    
    # Parse JSON
    result = json.loads(response.text)
```

**Output:**
```json
{
  "high_level": ["kỷ luật lao động", "vi phạm kỷ luật", "xử lý kỷ luật", "sa thải"],
  "low_level": ["người lao động"]
}
```

**Giải thích:**
- `high_level`: Các khái niệm trừu tượng → dùng cho GLOBAL mode (search relationships)
- `low_level`: Các entity cụ thể → dùng cho LOCAL mode (search entities)

---

### Bước 2: Retrieve Context theo Mode

#### Mode A: LOCAL (Entity-focused)

**Input:** `low_level_keywords = ["người lao động"]`

**Code:** `context_retriever.retrieve_local()`
```python
def retrieve_local(self, keywords: List[str]) -> RetrievedContext:
    context = RetrievedContext()
    
    # Step 1: Text search entities in Neo4j
    entity_ids = self._neo4j_text_search_entities(keywords)
    
    # Step 2: Get full entity data
    context.entities = self._get_entities_by_ids(entity_ids)
    
    # Step 3: Traverse to get relationships (1-hop)
    entity_names = [e.name for e in context.entities]
    context.relationships = self._get_relationships_for_entities(entity_names)
    
    return context
```

**Neo4j Query thực tế:**
```cypher
// Step 1: Text search entities
MATCH (n:Entity_legal_vn)
WHERE toLower(n.name) CONTAINS toLower("người lao động")
   OR toLower(n.description) CONTAINS toLower("người lao động")
RETURN n.id as id
LIMIT 10

// → Returns: ["bd1f31aafebd", "288eb54b2618", ...]
```

```cypher
// Step 2: Get full entity data
MATCH (n:Entity_legal_vn)
WHERE n.id IN ["bd1f31aafebd", "288eb54b2618", ...]
RETURN n.id, n.name, n.entity_type, n.description, n.source_ids

// → Returns:
// {
//   id: "bd1f31aafebd",
//   name: "Người Lao Động",
//   entity_type: "CA_NHAN",
//   description: "Cá nhân làm việc theo hợp đồng lao động",
//   source_ids: ["Điều 17. Hành vi người sử dụng lao động không được làm - Bộ luật Lao động 2019"]
// }
```

```cypher
// Step 3: Get relationships (1-hop from entities)
MATCH (s:Entity_legal_vn)-[r]->(t:Entity_legal_vn)
WHERE s.name IN ["Người Lao Động", "Bảo Hiểm Thất Nghiệp", ...]
RETURN s.name, type(r), t.name, r.description, r.source_ids
LIMIT 20

// → Returns relationships like:
// Người Lao Động -[THỰC_HIỆN]-> Bảo Hiểm Thất Nghiệp
```

**Output:**
```json
{
  "entities": [
    {
      "id": "bd1f31aafebd",
      "name": "Người Lao Động",
      "entity_type": "CA_NHAN",
      "description": "Cá nhân làm việc theo hợp đồng lao động",
      "source_ids": ["Điều 17. Hành vi - Bộ luật Lao động 2019"]
    },
    // ... 9 more entities
  ],
  "relationships": [
    {
      "source_entity": "Người Lao Động",
      "target_entity": "Bảo Hiểm Thất Nghiệp",
      "relation_type": "THỰC_HIỆN",
      "description": "Người lao động có nghĩa vụ thực hiện...",
      "source_ids": ["Điều 5. Quyền và nghĩa vụ - Bộ luật Lao động 2019"]
    },
    // ... 19 more relationships
  ],
  "chunks": []  // Always empty for now
}
```

---

#### Mode B: GLOBAL (Relationship-focused)

**Input:** `high_level_keywords = ["kỷ luật lao động", "vi phạm kỷ luật", "sa thải"]`

**Code:** `context_retriever.retrieve_global()`
```python
def retrieve_global(self, keywords: List[str]) -> RetrievedContext:
    context = RetrievedContext()
    
    # Step 1: Search relationships by keywords
    context.relationships = self._neo4j_search_relationships(keywords)
    
    # Step 2: Get connected entities
    entity_names = set()
    for rel in context.relationships:
        entity_names.add(rel.source_entity)
        entity_names.add(rel.target_entity)
    context.entities = self._get_entities_by_names(list(entity_names))
    
    return context
```

**Neo4j Query:**
```cypher
// Step 1: Search relationships by keywords
MATCH (s:Entity_legal_vn)-[r]->(t:Entity_legal_vn)
WHERE any(k IN ["kỷ luật lao động", "vi phạm kỷ luật", "sa thải"] WHERE 
    toLower(type(r)) CONTAINS toLower(k)
    OR toLower(s.name) CONTAINS toLower(k)
    OR toLower(t.name) CONTAINS toLower(k)
    OR toLower(coalesce(r.description, '')) CONTAINS toLower(k)
)
RETURN s.name, type(r), t.name, r.description, r.source_ids
LIMIT 10

// → Returns relationships containing these keywords
```

```cypher
// Step 2: Get connected entities
MATCH (n:Entity_legal_vn)
WHERE n.name IN ["Người Lao Động", "Xử Lý Kỷ Luật", ...]
RETURN n.id, n.name, n.entity_type, n.description, n.source_ids
```

**Output:** Similar to LOCAL but starts from relationships instead of entities

---

#### Mode C: HYBRID (Recommended)

**Input:** Both `high_level` and `low_level` keywords

**Code:** `context_retriever.retrieve_hybrid()`
```python
def retrieve_hybrid(self, high_keywords, low_keywords) -> RetrievedContext:
    # Run both LOCAL and GLOBAL
    local_context = self.retrieve_local(low_keywords)
    global_context = self.retrieve_global(high_keywords)
    
    # Merge and deduplicate
    merged = self._merge_contexts(local_context, global_context)
    
    return merged
```

**Process:**
1. Run LOCAL with `["người lao động"]` → 10 entities + 20 relationships
2. Run GLOBAL with `["kỷ luật lao động", ...]` → 20 entities + 10 relationships
3. Merge:
   - Deduplicate entities by `id`
   - Deduplicate relationships by `(source, relation_type, target)` tuple
   - → Final: 30 entities + 30 relationships

---

### Bước 3: Generate Response

**Input:** 
- Query: Original question
- Context: Retrieved entities + relationships

**Code:** `response_generator.generate()`
```python
def generate(self, query: str, context: RetrievedContext) -> str:
    # Format context into readable text
    formatted_context = self._format_context(context)
    
    # Build prompt
    prompt = f"""
    Bạn là trợ lý pháp lý AI chuyên về luật Việt Nam.
    
    ## Ngữ cảnh
    {formatted_context}
    
    ## Câu hỏi
    {query}
    
    ## Hướng dẫn
    1. Phân tích câu hỏi để hiểu intent của người dùng
    2. Trích xuất thông tin liên quan từ Context
    3. Tổng hợp câu trả lời rõ ràng, có cấu trúc
    4. Trích dẫn nguồn (Điều X, Luật Y) khi có thể
    
    ## Trả lời
    """
    
    # Call Gemini
    response = self.model.generate_content(prompt)
    return response.text
```

**Formatted Context example:**
```markdown
## Thực thể liên quan

### Thực thể: Người Lao Động
- Loại: CA_NHAN
- Mô tả: Cá nhân làm việc theo hợp đồng lao động
- Nguồn: Điều 17. Hành vi người sử dụng lao động không được làm...

### Thực thể: Bảo Hiểm Thất Nghiệp
- Loại: LINH_VUC
- Mô tả: Chế độ bảo hiểm bắt buộc đối với người lao động
- Nguồn: Điều 16. Nghĩa vụ cung cấp thông tin...

## Quan hệ trong Knowledge Graph

### Quan hệ: Người Lao Động → [THỰC_HIỆN] → Bảo Hiểm Thất Nghiệp
- Mô tả: Người lao động có nghĩa vụ thực hiện quy định về BHTN
- Nguồn: Điều 5. Quyền và nghĩa vụ của người lao động
```

**Output:**
```
Tôi rất tiếc, tôi không có đủ thông tin để trả lời câu hỏi này. 
Để trả lời câu hỏi của bạn, tôi cần thêm thông tin về các hành vi 
vi phạm kỷ luật lao động và các hình thức xử lý kỷ luật tương ứng...
```

**⚠️ Vấn đề:** Context chỉ có entity descriptions, KHÔNG có nội dung điều luật đầy đủ!

---

## ⚠️ VẤN ĐỀ CỦA TEXT SEARCH HIỆN TẠI

### 1. Không Semantic

**Example:**
```python
# Query với keyword "nhà tuyển dụng"
WHERE toLower(n.name) CONTAINS toLower("nhà tuyển dụng")

# ❌ KHÔNG match "Người Sử Dụng Lao Động" (mặc dù cùng nghĩa!)
# ❌ KHÔNG match "Công Ty" (related concept)
# ❌ KHÔNG match "Doanh Nghiệp" (related concept)

# ✅ CHỈ match exact substring "nhà tuyển dụng"
```

### 2. Không có Similarity Score

Text search chỉ trả về **match/not match**, không có score để rank theo độ liên quan.

### 3. Keyword Dependency

Phải match exact keywords từ câu hỏi → Nếu user dùng từ khác, sẽ miss results.

---

## 🎯 KẾ HOẠCH: TÍCH HỢP CHROMADB VECTOR SEARCH

### Architecture mới

```
Query → Keywords → [Vector Search + Text Search] → Context → Response
                    (semantic)     (fallback)
```

### Step 1: Setup ChromaDB Storage

**File mới:** `storage/chroma_storage.py`

```python
import chromadb
from chromadb.config import Settings
from typing import List, Dict, Any

class ChromaDBStorage:
    """ChromaDB storage for entity/relationship embeddings"""
    
    def __init__(
        self,
        api_key: str,
        tenant: str,
        database: str,
        host: str = "api.trychroma.com"
    ):
        # Connect to ChromaDB Cloud
        self.client = chromadb.HttpClient(
            host=host,
            ssl=True,
            headers={"X-Chroma-Token": api_key},
            tenant=tenant,
            database=database
        )
        
        # Get or create collections
        self.entity_collection = self.client.get_or_create_collection(
            name="legal_entities",
            metadata={"description": "Entity embeddings for legal knowledge graph"}
        )
        
        self.relationship_collection = self.client.get_or_create_collection(
            name="legal_relationships",
            metadata={"description": "Relationship embeddings"}
        )
    
    def add_entities(self, entities: List[Dict[str, Any]]):
        """Add entities with embeddings to ChromaDB"""
        ids = [e['id'] for e in entities]
        documents = [e['description'] for e in entities]
        metadatas = [{
            'name': e['name'],
            'entity_type': e['entity_type'],
            'source_ids': str(e.get('source_ids', []))
        } for e in entities]
        
        self.entity_collection.add(
            ids=ids,
            documents=documents,
            metadatas=metadatas
        )
    
    def query_entities(self, query_text: str, top_k: int = 10) -> List[Dict]:
        """Vector search entities by semantic similarity"""
        results = self.entity_collection.query(
            query_texts=[query_text],
            n_results=top_k
        )
        
        # Format results
        entities = []
        for i in range(len(results['ids'][0])):
            entities.append({
                'id': results['ids'][0][i],
                'document': results['documents'][0][i],
                'metadata': results['metadatas'][0][i],
                'distance': results['distances'][0][i]
            })
        
        return entities
    
    def add_relationships(self, relationships: List[Dict[str, Any]]):
        """Add relationships with embeddings"""
        ids = [f"{r['source']}_{r['relation_type']}_{r['target']}" 
               for r in relationships]
        documents = [r['description'] for r in relationships]
        metadatas = [{
            'source_entity': r['source'],
            'target_entity': r['target'],
            'relation_type': r['relation_type']
        } for r in relationships]
        
        self.relationship_collection.add(
            ids=ids,
            documents=documents,
            metadatas=metadatas
        )
    
    def query_relationships(self, query_text: str, top_k: int = 10) -> List[Dict]:
        """Vector search relationships by semantic similarity"""
        results = self.relationship_collection.query(
            query_texts=[query_text],
            n_results=top_k
        )
        
        relationships = []
        for i in range(len(results['ids'][0])):
            metadata = results['metadatas'][0][i]
            relationships.append({
                'source_entity': metadata['source_entity'],
                'target_entity': metadata['target_entity'],
                'relation_type': metadata['relation_type'],
                'description': results['documents'][0][i],
                'distance': results['distances'][0][i],
                'similarity': 1 - results['distances'][0][i]  # Convert distance to similarity
            })
        
        return relationships
```

---

### Step 2: Generate Embeddings Script

**File mới:** `scripts/generate_embeddings.py`

```python
"""
Script to generate embeddings for entities and relationships,
then upload to ChromaDB.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import logging
from storage.neo4j_storage import Neo4jStorage, Neo4jConfig
from storage.chroma_storage import ChromaDBStorage
import os
from tqdm import tqdm

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def main():
    # Load config from environment
    neo4j_config = Neo4jConfig(
        uri=os.getenv("NEO4J_URI"),
        user=os.getenv("NEO4J_USER"),
        password=os.getenv("NEO4J_PASSWORD"),
        database="neo4j",
        workspace="legal_vn"
    )
    
    # Connect to Neo4j
    logger.info("Connecting to Neo4j...")
    neo4j = Neo4jStorage(neo4j_config)
    
    # Connect to ChromaDB
    logger.info("Connecting to ChromaDB...")
    chroma = ChromaDBStorage(
        api_key=os.getenv("CHROMA_API_KEY"),
        tenant=os.getenv("CHROMA_TENANT"),
        database=os.getenv("CHROMA_DATABASE"),
        host="api.trychroma.com"
    )
    
    # Step 1: Upload entities
    logger.info("Fetching entities from Neo4j...")
    with neo4j.driver.session() as session:
        result = session.run("""
            MATCH (e:Entity_legal_vn)
            RETURN e.id as id, e.name as name, e.entity_type as entity_type,
                   e.description as description, e.source_ids as source_ids
        """)
        
        entities = []
        for record in result:
            entities.append({
                'id': record['id'],
                'name': record['name'],
                'entity_type': record['entity_type'] or 'UNKNOWN',
                'description': record['description'] or '',
                'source_ids': record['source_ids'] or []
            })
    
    logger.info(f"Uploading {len(entities)} entities to ChromaDB...")
    # Batch upload (ChromaDB has limit ~5000 per batch)
    batch_size = 1000
    for i in tqdm(range(0, len(entities), batch_size)):
        batch = entities[i:i+batch_size]
        chroma.add_entities(batch)
    
    logger.info("✓ Entities uploaded successfully")
    
    # Step 2: Upload relationships
    logger.info("Fetching relationships from Neo4j...")
    with neo4j.driver.session() as session:
        result = session.run("""
            MATCH (s:Entity_legal_vn)-[r]->(t:Entity_legal_vn)
            RETURN s.name as source, type(r) as relation_type, t.name as target,
                   coalesce(r.description, '') as description
        """)
        
        relationships = []
        for record in result:
            relationships.append({
                'source': record['source'],
                'target': record['target'],
                'relation_type': record['relation_type'],
                'description': record['description']
            })
    
    logger.info(f"Uploading {len(relationships)} relationships to ChromaDB...")
    for i in tqdm(range(0, len(relationships), batch_size)):
        batch = relationships[i:i+batch_size]
        chroma.add_relationships(batch)
    
    logger.info("✓ Relationships uploaded successfully")
    
    # Close connections
    neo4j.close()
    logger.info("✅ Embeddings generation complete!")

if __name__ == "__main__":
    main()
```

**Chạy:**
```bash
cd leagal_graph_rag
python scripts/generate_embeddings.py
```

---

### Step 3: Update Context Retriever

**File:** `query/context_retriever.py`

**Thay đổi:**

```python
# OLD: Vector search không hoạt động
def _vector_search_entities(self, keywords: List[str]) -> List[str]:
    try:
        import asyncio
        query_text = " ".join(keywords)
        async def search():
            results = await self.entity_vdb.query(query_text, top_k=self.top_k)
            return results
        results = asyncio.run(search())
        entity_ids = [r['id'] for r in results if 'id' in r]
        return entity_ids
    except Exception as e:
        logger.warning(f"Vector search entities failed: {e}")
        return []

# NEW: Use ChromaDB directly (synchronous)
def _vector_search_entities(self, keywords: List[str]) -> List[str]:
    """Vector search entities using ChromaDB"""
    if not self.entity_vdb:
        logger.debug("No entity VDB configured, skipping vector search")
        return []
    
    try:
        query_text = " ".join(keywords)
        logger.debug(f"Vector search entities: '{query_text}'")
        
        # ChromaDB query (synchronous)
        results = self.entity_vdb.query_entities(query_text, top_k=self.top_k)
        
        # Extract entity IDs
        entity_ids = [r['id'] for r in results]
        
        logger.info(f"Vector search found {len(entity_ids)} entities")
        return entity_ids
        
    except Exception as e:
        logger.warning(f"Vector search entities failed: {e}")
        return []
```

**Similar for relationships:**
```python
def _vector_search_relationships(self, keywords: List[str]) -> List[RetrievedRelationship]:
    """Vector search relationships using ChromaDB"""
    if not self.relationship_vdb:
        return []
    
    try:
        query_text = " ".join(keywords)
        results = self.relationship_vdb.query_relationships(query_text, top_k=self.top_k)
        
        # Convert to RetrievedRelationship
        relationships = []
        for r in results:
            relationships.append(RetrievedRelationship(
                source_entity=r['source_entity'],
                target_entity=r['target_entity'],
                relation_type=r['relation_type'],
                description=r['description'],
                source_ids=[],  # Not stored in ChromaDB
                similarity=r['similarity']
            ))
        
        logger.info(f"Vector search found {len(relationships)} relationships")
        return relationships
        
    except Exception as e:
        logger.warning(f"Vector search relationships failed: {e}")
        return []
```

---

### Step 4: Update Query Engine Initialization

**File:** `query/query_engine.py`

```python
def __init__(
    self,
    gemini_api_key: str,
    neo4j_uri: str,
    neo4j_user: str,
    neo4j_password: str,
    chromadb_api_key: str,
    chromadb_tenant: str,
    chromadb_database: str,
    # ... other params
):
    # ... existing code ...
    
    # NEW: Initialize ChromaDB storage
    from storage.chroma_storage import ChromaDBStorage
    chroma_storage = ChromaDBStorage(
        api_key=chromadb_api_key,
        tenant=chromadb_tenant,
        database=chromadb_database
    )
    
    # NEW: Pass ChromaDB to context retriever
    self.context_retriever = ContextRetriever(
        neo4j_storage=self._neo4j_storage,
        entity_vdb=chroma_storage,        # Now has VDB!
        relationship_vdb=chroma_storage,  # Now has VDB!
        top_k=top_k
    )
```

---

### Step 5: Update Retrieval Flow

**Flow mới trong `retrieve_local()`:**

```python
def retrieve_local(self, keywords: List[str]) -> RetrievedContext:
    context = RetrievedContext()
    
    if not keywords:
        return context
    
    # Step 1: TRY vector search first (semantic)
    entity_ids = []
    if self.entity_vdb:
        entity_ids = self._vector_search_entities(keywords)
        logger.info(f"✓ Vector search: {len(entity_ids)} entities")
    
    # Step 2: FALLBACK to text search if vector fails
    if not entity_ids:
        entity_ids = self._neo4j_text_search_entities(keywords)
        logger.info(f"✓ Text search fallback: {len(entity_ids)} entities")
    
    # Step 3: Get full entity data from Neo4j
    if entity_ids:
        context.entities = self._get_entities_by_ids(entity_ids)
    
    # Step 4: Traverse relationships (1-hop)
    if context.entities:
        entity_names = [e.name for e in context.entities]
        context.relationships = self._get_relationships_for_entities(entity_names)
    
    return context
```

---

## 📊 SO SÁNH KẾT QUẢ

### Text Search (Hiện tại)

**Query:** "Người lao động có quyền gì?"

**Keywords extracted:**
- high: `["quyền lợi", "người lao động"]`
- low: `["người lao động"]`

**Neo4j text search:**
```cypher
WHERE toLower(n.name) CONTAINS toLower("người lao động")
```

**Results:**
- ✅ "Người Lao Động" (exact match)
- ❌ Miss "Công Nhân" (cùng concept)
- ❌ Miss "Lao Động Nữ" (related)
- ❌ Miss "Người Làm Thuê" (synonym)

**Total: 5-8 entities**

---

### Vector Search (Sau khi integrate)

**Query:** "Người lao động có quyền gì?"

**ChromaDB vector search:**
```python
query_embedding = embed("người lao động")
similar = vdb.query(query_embedding, top_k=10)
```

**Results (with similarity scores):**
- ✅ "Người Lao Động" (similarity: 1.00)
- ✅ "Công Nhân" (similarity: 0.92) ← SEMANTIC!
- ✅ "Lao Động Nữ" (similarity: 0.88) ← SEMANTIC!
- ✅ "Người Làm Thuê" (similarity: 0.85) ← SEMANTIC!
- ✅ "Người Sử Dụng Lao Động" (similarity: 0.82) ← Related!
- ✅ "Nhân Viên" (similarity: 0.80)
- ✅ "Thực Tập Sinh" (similarity: 0.75)

**Total: 10+ entities with ranked relevance**

---

## 🚀 IMPLEMENTATION PLAN

### Phase 1: Setup (1 day)
1. ✅ Create `storage/chroma_storage.py`
2. ✅ Create `scripts/generate_embeddings.py`
3. ⏳ Run embedding generation script
4. ⏳ Verify ChromaDB collections created

### Phase 2: Integration (1 day)
1. ⏳ Update `context_retriever.py` với vector search methods
2. ⏳ Update `query_engine.py` initialization
3. ⏳ Update `query_cli.py` để pass ChromaDB config

### Phase 3: Testing (1 day)
1. ⏳ Test vector search với sample queries
2. ⏳ Compare results: text search vs vector search
3. ⏳ Measure performance improvement

### Phase 4: Optimization (optional)
1. ⏳ Add hybrid scoring (vector + text search combined)
2. ⏳ Add reranking
3. ⏳ Add caching

---

## 📝 TODO CHECKLIST

- [ ] Create `storage/chroma_storage.py`
- [ ] Create `scripts/generate_embeddings.py`
- [ ] Add ChromaDB credentials to `.env`
- [ ] Run embedding generation (can take 10-30 mins for full graph)
- [ ] Update `context_retriever.py` vector search methods
- [ ] Update `query_engine.py` initialization
- [ ] Update `query_cli.py` config loading
- [ ] Test query: "Người lao động có quyền gì?"
- [ ] Compare results before/after
- [ ] Update documentation

---

## ⚡ Quick Start (Sau khi implement)

```bash
# 1. Generate embeddings (one-time setup)
python scripts/generate_embeddings.py

# 2. Query với vector search
python query_cli.py "Người lao động có quyền gì theo Luật Việc làm?"

# → Giờ sẽ dùng semantic search thay vì text search!
```

---

**Status:** 🟡 Ready to implement  
**Estimated time:** 2-3 days  
**Priority:** 🔴 HIGH (significantly improves query quality)
