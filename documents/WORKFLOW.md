# WORKFLOW - Legal Knowledge Graph Extraction
# =============================================
# Tài liệu mô tả chi tiết workflow và quy trình xử lý

## 📖 Mục lục

1. [Tổng quan Workflow](#1-tổng-quan-workflow)
2. [Chi tiết từng bước](#2-chi-tiết-từng-bước)
3. [Data Flow](#3-data-flow)
4. [Extraction Pipeline](#4-extraction-pipeline)
5. [Graph Building Pipeline](#5-graph-building-pipeline)
6. [Error Handling & Recovery](#6-error-handling--recovery)
7. [Caching Strategy](#7-caching-strategy)
8. [Performance Optimization](#8-performance-optimization)

---

## 1. Tổng quan Workflow

### 1.1 High-Level Architecture

```
┌─────────────────┐
│  Input JSON     │
│  Legal Docs     │
└────────┬────────┘
         │
         v
┌─────────────────────────┐
│  Document Parser        │
│  - Load JSON            │
│  - Normalize Text       │
│  - Extract Hierarchy    │
└────────┬────────────────┘
         │
         v
┌─────────────────────────┐
│  Entity Extraction      │
│  (Gemini 2.0 Flash)     │
│  - Extract Entities     │
│  - Extract Relations    │
│  - Gleaning (optional)  │
└────────┬────────────────┘
         │
         v
┌─────────────────────────┐
│  Reference Extraction   │
│  (Rule-based)           │
│  - Pattern Matching     │
│  - Cross-reference      │
└────────┬────────────────┘
         │
         v
┌─────────────────────────┐
│  Graph Builder          │
│  - Create Nodes         │
│  - Create Edges         │
│  - Add Metadata         │
└────────┬────────────────┘
         │
         v
┌─────────────────────────┐
│  Export & Storage       │
│  - JSON Format          │
│  - GraphML (Gephi)      │
│  - Neo4j (optional)     │
└─────────────────────────┘
```

### 1.2 Pipeline Stages Overview

| Stage | Module | Input | Output | Duration |
|-------|--------|-------|--------|----------|
| 1. Load | `main.py` | JSON files | Document objects | ~1s/file |
| 2. Parse | `main.py` | Document objects | Articles list | ~1s/file |
| 3. Extract | `entity_extractor.py` | Articles | Entities + Relations | ~5s/article |
| 4. Reference | `reference_extractor.py` | Articles | Cross-references | ~0.5s/article |
| 5. Build | `graph_builder.py` | All data | Graph structure | ~10s total |
| 6. Export | `graph_builder.py` | Graph | Files (JSON/GraphML) | ~5s |

**Tổng thời gian ước tính**: ~6-10 giờ cho 31 văn bản với ~450 điều luật (do API rate limits và LLM summarization)

---

## 2. Chi tiết từng bước

### 2.1 Document Loading & Parsing

**File**: `main.py` - Function `load_legal_document()`

#### Input Format
```json
{
  "ten_van_ban": "Nghị định 100/2019/NĐ-CP",
  "so_hieu": "100/2019/NĐ-CP",
  "loai_van_ban": "Nghị định",
  "ngay_ban_hanh": "24/12/2019",
  "co_quan_ban_hanh": "Chính phủ",
  "chuong": [
    {
      "so_chuong": "I",
      "ten_chuong": "Quy định chung",
      "dieu": [
        {
          "so_dieu": "1",
          "ten_dieu": "Phạm vi điều chỉnh",
          "noi_dung": "Nghị định này quy định..."
        }
      ]
    }
  ]
}
```

#### Processing Steps
1. **Load JSON**: Đọc file từ `data/inputs/`
2. **Validate Structure**: Check required fields (ten_van_ban, so_hieu, chuong)
3. **Normalize Text**: 
   - Remove extra whitespaces
   - Standardize Vietnamese characters (à → à)
   - Clean HTML entities
4. **Extract Hierarchy**:
   - Document level: `VAN_BAN` node
   - Chapter level: `CHUONG` nodes
   - Article level: `DIEU_LUAT` nodes

#### Output
```python
@dataclass
class LegalDocument:
    van_ban_id: str           # e.g., "ND_100_2019_NĐ_CP"
    ten_van_ban: str
    so_hieu: str
    loai_van_ban: str
    metadata: Dict[str, Any]
    articles: List[LegalArticle]
```

---

### 2.2 Entity Extraction (LLM-based)

**File**: `extractors/entity_extractor.py` - Class `EntityExtractor`

#### 2.2.1 Chuẩn bị Prompt

**System Prompt** (`prompts/legal_extraction_prompts.py`):
```
Bạn là chuyên gia trích xuất Knowledge Graph cho văn bản pháp luật Việt Nam.

Nhiệm vụ:
- Trích xuất 18 loại ENTITY từ văn bản
- Trích xuất 25 loại RELATIONSHIP giữa các entity
- Tuân thủ format output chuẩn

Entity Types:
1. CA_NHAN: Cá nhân, công dân
2. TO_CHUC: Tổ chức, doanh nghiệp
...
```

**User Prompt**:
```
Input Text:
----------
[Article Content]

Source Context:
- Văn bản: Nghị định 100/2019/NĐ-CP
- Điều: Điều 5 - Quy định về xử phạt

Output Format:
--------------
(entity<TUPLE_DELIM>entity_type<TUPLE_DELIM>description)
<RECORD_DELIM>
(source_entity<TUPLE_DELIM>relationship_type<TUPLE_DELIM>target_entity<TUPLE_DELIM>description)
<COMPLETION_DELIM>
```

#### 2.2.2 Call Gemini API

```python
async def extract_entities_from_article(
    self, 
    article: LegalArticle
) -> ExtractionResult:
    """
    Trích xuất entities và relationships từ một điều luật
    """
    # 1. Build prompt
    prompt = get_entity_extraction_user_prompt(
        article_content=article.noi_dung,
        article_title=article.ten_dieu,
        law_name=article.source_law,
    )
    
    # 2. Check cache (if enabled)
    cache_key = self._compute_cache_key(article)
    if cached := self._load_from_cache(cache_key):
        return cached
    
    # 3. Call Gemini API
    response = await self.model.generate_content_async(prompt)
    
    # 4. Parse response
    entities, relationships = self._parse_extraction_response(
        response.text
    )
    
    # 5. Cache result
    self._save_to_cache(cache_key, result)
    
    return ExtractionResult(
        entities=entities,
        relationships=relationships,
        source_article=article.article_id,
    )
```

#### 2.2.3 Response Parsing

**Expected Format**:
```
(người lao động<|>CA_NHAN<|>Người làm việc theo hợp đồng lao động)
<|RECORD|>
(doanh nghiệp<|>TO_CHUC<|>Tổ chức kinh tế hoạt động theo Luật Doanh nghiệp)
<|RECORD|>
(người lao động<|>CO_QUYEN<|>quyền được nghỉ phép<|>Người lao động có quyền được nghỉ phép năm theo quy định)
<|COMPLETE|>
```

**Parsing Steps**:
1. Split by `<|COMPLETE|>` để tách entities và relationships
2. Split section đầu tiên (entities) bởi `<|RECORD|>`
3. Split mỗi record bởi `<|>` để lấy (name, type, description)
4. Validate entity type nằm trong `LEGAL_ENTITY_TYPES`
5. Validate relationship type nằm trong `LEGAL_RELATIONSHIP_TYPES`

#### 2.2.4 Gleaning (Re-extraction)

**Mục đích**: Tăng chất lượng extraction bằng cách yêu cầu LLM "nhìn lại"

```python
async def gleaning_extraction(
    self,
    article: LegalArticle,
    initial_result: ExtractionResult,
) -> ExtractionResult:
    """
    Bước gleaning: Yêu cầu LLM review và bổ sung
    """
    gleaning_prompt = get_gleaning_prompt(
        article_content=article.noi_dung,
        already_extracted=initial_result,
    )
    
    response = await self.model.generate_content_async(gleaning_prompt)
    new_entities, new_relationships = self._parse_extraction_response(
        response.text
    )
    
    # Merge với kết quả ban đầu
    merged = self._merge_extraction_results(
        initial_result,
        ExtractionResult(new_entities, new_relationships)
    )
    
    return merged
```

**Khi nào dùng Gleaning**:
- Điều luật dài (>1500 ký tự)
- Điều luật phức tạp (nhiều khoản, điểm)
- Setting `EXTRACTION_SETTINGS["gleaning_iterations"] > 0`

---

### 2.3 Reference Extraction (Rule-based)

**File**: `extractors/reference_extractor.py` - Class `ReferenceExtractor`

#### 2.3.1 Pattern Matching

**Các pattern tham chiếu phổ biến**:

```python
REFERENCE_PATTERNS = [
    # "theo quy định tại Điều 5"
    r"theo quy định tại Điều (\d+)",
    
    # "quy định tại khoản 2 Điều 10"
    r"quy định tại khoản (\d+) Điều (\d+)",
    
    # "nêu tại điểm a khoản 1 Điều 15"
    r"tại điểm ([a-z]) khoản (\d+) Điều (\d+)",
    
    # "áp dụng Điều 20 của Luật Lao động"
    r"áp dụng Điều (\d+) của (.+?)(?:\s|$|,)",
    
    # "trừ trường hợp quy định tại Điều 8"
    r"trừ trường hợp.*?Điều (\d+)",
    
    # "được hướng dẫn tại Thông tư số 10/2020"
    r"hướng dẫn tại (Thông tư|Nghị định) số (\S+)",
]
```

#### 2.3.2 Reference Types

```python
class ReferenceType(Enum):
    DAN_CHIEU = "DAN_CHIEU"      # Dẫn chiếu chung
    AP_DUNG = "AP_DUNG"          # Áp dụng
    NGOAI_TRU = "NGOAI_TRU"      # Ngoại trừ
    HUONG_DAN = "HUONG_DAN"      # Hướng dẫn
    SUA_DOI = "SUA_DOI"          # Sửa đổi
    THAY_THE = "THAY_THE"        # Thay thế
```

#### 2.3.3 Extraction Process

```python
def extract_references_from_article(
    self,
    article: LegalArticle,
) -> List[LegalReference]:
    """
    Trích xuất tất cả tham chiếu từ một điều luật
    """
    references = []
    content = article.noi_dung
    
    # 1. Internal references (trong cùng văn bản)
    for pattern, ref_type in INTERNAL_PATTERNS:
        matches = re.finditer(pattern, content, re.IGNORECASE)
        for match in matches:
            ref = LegalReference(
                source_article=article.article_id,
                source_law=article.source_law,
                target_article=f"Dieu_{match.group(1)}",
                target_law=article.source_law,  # Same document
                reference_type=ref_type,
                context=self._extract_context(content, match),
                raw_text=match.group(0),
            )
            references.append(ref)
    
    # 2. External references (tham chiếu ra ngoài)
    for pattern in EXTERNAL_PATTERNS:
        matches = re.finditer(pattern, content, re.IGNORECASE)
        for match in matches:
            target_law = self._standardize_law_name(match.group(2))
            ref = LegalReference(
                source_article=article.article_id,
                source_law=article.source_law,
                target_article=f"Dieu_{match.group(1)}",
                target_law=target_law,
                reference_type=ReferenceType.DAN_CHIEU,
                context=self._extract_context(content, match),
                raw_text=match.group(0),
            )
            references.append(ref)
    
    # 3. Deduplication
    references = self._deduplicate_references(references)
    
    return references
```

#### 2.3.4 Context Extraction

Lấy ngữ cảnh xung quanh tham chiếu (±50 ký tự):

```python
def _extract_context(
    self, 
    full_text: str, 
    match: re.Match,
    context_window: int = 50
) -> str:
    """Extract surrounding context of a reference"""
    start = max(0, match.start() - context_window)
    end = min(len(full_text), match.end() + context_window)
    return full_text[start:end].strip()
```

---

### 2.4 Graph Building

**File**: `storage/graph_builder.py` - Class `LegalKnowledgeGraphBuilder`

#### 2.4.1 Node Creation

**3 loại nodes chính**:

1. **Structural Nodes** (Cấu trúc văn bản):
```python
# Document node
van_ban_node = GraphNode(
    node_id=f"VB_{doc.so_hieu}",
    name=doc.ten_van_ban,
    node_type="VAN_BAN",
    properties={
        "so_hieu": doc.so_hieu,
        "loai_van_ban": doc.loai_van_ban,
        "ngay_ban_hanh": doc.ngay_ban_hanh,
        "co_quan_ban_hanh": doc.co_quan_ban_hanh,
    }
)

# Chapter node
chuong_node = GraphNode(
    node_id=f"CH_{doc.so_hieu}_{chapter.so_chuong}",
    name=chapter.ten_chuong,
    node_type="CHUONG",
    properties={
        "so_chuong": chapter.so_chuong,
    }
)

# Article node
dieu_node = GraphNode(
    node_id=f"Dieu_{doc.so_hieu}_{article.so_dieu}",
    name=article.ten_dieu,
    node_type="DIEU_LUAT",
    properties={
        "so_dieu": article.so_dieu,
        "noi_dung": article.noi_dung[:500],  # Truncated
    }
)
```

2. **Entity Nodes** (Entities đã trích xuất):

> ⚠️ **QUAN TRỌNG (v2.2+)**: `source_ids` PHẢI bao gồm tên luật để tránh nhầm lẫn!
> 
> Format: `"Điều X. Tiêu đề - Tên Luật"`
> 
> Xem chi tiết: [SOURCE_IDS_FORMAT.md](SOURCE_IDS_FORMAT.md)

```python
entity_node = GraphNode(
    node_id=f"ENT_{hash(entity.name + entity.entity_type)}",
    name=entity.name,
    node_type=entity.entity_type,  # CA_NHAN, TO_CHUC, etc.
    properties={
        "description": entity.description,
        # ⚠️ source_ids phải có format: "Điều X. Title - Law Name"
        "source_ids": ["Điều 64. Xử lý vi phạm - Luật Phòng chống tham nhũng 2018"],
        "confidence": entity.confidence,
    }
)
```

#### 2.4.2 Edge Creation

**4 nhóm edges chính**:

1. **Structural Edges**:
```python
# Document → Chapter
builder.add_edge(GraphEdge(
    source_id=van_ban_node.node_id,
    target_id=chuong_node.node_id,
    edge_type="CO_CHUONG",
    properties={"order": chapter_index}
))

# Chapter → Article
builder.add_edge(GraphEdge(
    source_id=chuong_node.node_id,
    target_id=dieu_node.node_id,
    edge_type="CO_DIEU",
    properties={"order": article_index}
))
```

2. **Content Edges**:
```python
# Article → Entity (mentioned in)
builder.add_edge(GraphEdge(
    source_id=dieu_node.node_id,
    target_id=entity_node.node_id,
    edge_type="DE_CAP_DEN",  # Mentions
    properties={"context": "..."}
))
```

3. **Relationship Edges** (từ extraction):
```python
# Entity → Entity (relationship)
builder.add_edge(GraphEdge(
    source_id=source_entity_node.node_id,
    target_id=target_entity_node.node_id,
    edge_type=relationship.relationship_type,  # CO_QUYEN, VI_PHAM_BI_PHAT, etc.
    properties={
        "description": relationship.description,
        "source_article": relationship.source_article,
    }
))
```

4. **Reference Edges**:
```python
# Article → Article (cross-reference)
builder.add_edge(GraphEdge(
    source_id=source_article_node.node_id,
    target_id=target_article_node.node_id,
    edge_type="THAM_CHIEU",
    properties={
        "reference_type": reference.reference_type.value,
        "context": reference.context,
    }
))
```

#### 2.4.3 Entity Deduplication

**Strategy**: Merge duplicate entities based on normalized name

```python
def _deduplicate_entities(self, entities: List[ExtractedEntity]) -> List[ExtractedEntity]:
    """
    Gộp các entity trùng lặp (cùng tên, cùng type)
    """
    entity_map = {}
    
    for entity in entities:
        # Normalize name for matching
        key = (
            self._normalize_entity_name(entity.name),
            entity.entity_type
        )
        
        if key in entity_map:
            # Merge: combine descriptions, sources
            existing = entity_map[key]
            existing.description += f" | {entity.description}"
            existing.source_articles.append(entity.source_article)
            # Update confidence (average)
            existing.confidence = (existing.confidence + entity.confidence) / 2
        else:
            entity_map[key] = entity
    
    return list(entity_map.values())
```

---

### 2.5 Export & Storage

#### 2.5.1 JSON Export

**Format**:
```json
{
  "metadata": {
    "created_at": "2025-01-15T15:04:32",
    "total_nodes": 1250,
    "total_edges": 2450,
    "documents_processed": 31,
    "entity_types": {...},
    "relationship_types": {...}
  },
  "nodes": [
    {
      "node_id": "VB_100_2019_ND_CP",
      "name": "Nghị định 100/2019/NĐ-CP",
      "node_type": "VAN_BAN",
      "so_hieu": "100/2019/NĐ-CP",
      "loai_van_ban": "Nghị định"
    },
    {
      "node_id": "ENT_CA_NHAN_nguoi_lao_dong",
      "name": "người lao động",
      "node_type": "CA_NHAN",
      "description": "Người làm việc theo hợp đồng lao động",
      "source_articles": ["Dieu_5", "Dieu_10"],
      "confidence": 0.95
    }
  ],
  "edges": [
    {
      "source_id": "ENT_CA_NHAN_nguoi_lao_dong",
      "target_id": "ENT_QUYEN_nghi_phep",
      "edge_type": "CO_QUYEN",
      "description": "Người lao động có quyền được nghỉ phép",
      "source_article": "Dieu_5"
    }
  ]
}
```

#### 2.5.2 GraphML Export (cho Gephi)

```python
def export_graphml(self, output_path: Path) -> None:
    """Export graph to GraphML format for Gephi"""
    # NetworkX có built-in GraphML writer
    nx.write_graphml(
        self.graph,
        output_path,
        encoding='utf-8',
        prettyprint=True
    )
```

**Visualization trong Gephi**:
- Nodes: Màu theo `node_type`
- Edges: Độ dày theo `weight`
- Layout: ForceAtlas2 hoặc Fruchterman-Reingold

#### 2.5.3 Neo4j Export (Optional)

```python
class Neo4jBuilder(GraphBuilder):
    """Export to Neo4j AuraDB"""
    
    def __init__(self):
        self.driver = GraphDatabase.driver(
            NEO4J_URI,
            auth=(NEO4J_USER, NEO4J_PASSWORD)
        )
    
    def add_node(self, node: GraphNode) -> None:
        """Create node in Neo4j"""
        with self.driver.session() as session:
            session.run(
                f"""
                MERGE (n:{node.node_type} {{node_id: $node_id}})
                SET n.name = $name,
                    n += $properties
                """,
                node_id=node.node_id,
                name=node.name,
                properties=node.properties
            )
    
    def add_edge(self, edge: GraphEdge) -> None:
        """Create relationship in Neo4j"""
        with self.driver.session() as session:
            session.run(
                f"""
                MATCH (source {{node_id: $source_id}})
                MATCH (target {{node_id: $target_id}})
                MERGE (source)-[r:{edge.edge_type}]->(target)
                SET r += $properties,
                    r.weight = $weight
                """,
                source_id=edge.source_id,
                target_id=edge.target_id,
                properties=edge.properties,
                weight=edge.weight
            )
```

---

## 3. Data Flow

### 3.1 Complete Data Flow Diagram

```
┌──────────────────────────────────────────────────────────────┐
│  1. INPUT STAGE                                              │
├──────────────────────────────────────────────────────────────┤
│                                                              │
│  data/inputs/*.json                                          │
│       ↓                                                      │
│  load_legal_document()                                       │
│       ↓                                                      │
│  [LegalDocument objects]                                     │
│       ↓                                                      │
│  flatten_to_articles()                                       │
│       ↓                                                      │
│  [List of LegalArticle]                                      │
│                                                              │
└──────────────────────────────────────────────────────────────┘
                       ↓
┌──────────────────────────────────────────────────────────────┐
│  2. EXTRACTION STAGE                                         │
├──────────────────────────────────────────────────────────────┤
│                                                              │
│  For each article:                                           │
│       ↓                                                      │
│  ┌────────────────────────────────────┐                     │
│  │ EntityExtractor.extract()          │                     │
│  │   ├─> Build prompt                 │                     │
│  │   ├─> Call Gemini API              │                     │
│  │   ├─> Parse response               │                     │
│  │   └─> Return ExtractionResult      │                     │
│  └────────────────────────────────────┘                     │
│       ↓                                                      │
│  [List of ExtractedEntity]                                   │
│  [List of ExtractedRelationship]                             │
│       +                                                      │
│  ┌────────────────────────────────────┐                     │
│  │ ReferenceExtractor.extract()       │                     │
│  │   ├─> Pattern matching             │                     │
│  │   ├─> Extract context              │                     │
│  │   └─> Return LegalReference        │                     │
│  └────────────────────────────────────┘                     │
│       ↓                                                      │
│  [List of LegalReference]                                    │
│                                                              │
└──────────────────────────────────────────────────────────────┘
                       ↓
┌──────────────────────────────────────────────────────────────┐
│  3. GRAPH BUILDING STAGE                                     │
├──────────────────────────────────────────────────────────────┤
│                                                              │
│  LegalKnowledgeGraphBuilder.build()                          │
│       ↓                                                      │
│  ┌────────────────────────────────────┐                     │
│  │ Add Structural Nodes               │                     │
│  │  - VAN_BAN (documents)             │                     │
│  │  - CHUONG (chapters)               │                     │
│  │  - DIEU_LUAT (articles)            │                     │
│  └────────────────────────────────────┘                     │
│       ↓                                                      │
│  ┌────────────────────────────────────┐                     │
│  │ Add Entity Nodes                   │                     │
│  │  - Deduplicate entities            │                     │
│  │  - Create entity nodes             │                     │
│  └────────────────────────────────────┘                     │
│       ↓                                                      │
│  ┌────────────────────────────────────┐                     │
│  │ Add Edges                          │                     │
│  │  - Structural edges                │                     │
│  │  - Relationship edges              │                     │
│  │  - Reference edges                 │                     │
│  └────────────────────────────────────┘                     │
│       ↓                                                      │
│  [NetworkX Graph Object]                                     │
│                                                              │
└──────────────────────────────────────────────────────────────┘
                       ↓
┌──────────────────────────────────────────────────────────────┐
│  4. EXPORT STAGE                                             │
├──────────────────────────────────────────────────────────────┤
│                                                              │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────┐  │
│  │ JSON Export  │    │ GraphML      │    │ Neo4j        │  │
│  │ (.json)      │    │ (.graphml)   │    │ (optional)   │  │
│  └──────────────┘    └──────────────┘    └──────────────┘  │
│         ↓                   ↓                   ↓           │
│  outputs/           outputs/           Neo4j AuraDB        │
│  legal_kg.json      legal_kg.graphml                       │
│                                                              │
└──────────────────────────────────────────────────────────────┘
```

---

## 4. Extraction Pipeline

### 4.1 Batch Processing Strategy

```python
async def process_documents_batch(
    documents: List[LegalDocument],
    batch_size: int = 10,
) -> Dict[str, ExtractionResult]:
    """
    Xử lý documents theo batch để tránh rate limit
    """
    results = {}
    
    for i in range(0, len(documents), batch_size):
        batch = documents[i:i+batch_size]
        
        # Process batch concurrently
        batch_tasks = [
            extract_from_document(doc)
            for doc in batch
        ]
        batch_results = await asyncio.gather(*batch_tasks)
        
        # Store results
        for doc, result in zip(batch, batch_results):
            results[doc.van_ban_id] = result
        
        # Rate limiting: delay giữa các batch
        if i + batch_size < len(documents):
            await asyncio.sleep(5)  # 5s delay
    
    return results
```

### 4.2 Error Handling

```python
async def extract_with_retry(
    article: LegalArticle,
    max_retries: int = 3,
) -> Optional[ExtractionResult]:
    """
    Extraction với retry logic
    """
    for attempt in range(max_retries):
        try:
            result = await extractor.extract_entities_from_article(article)
            return result
        
        except RateLimitError:
            # Exponential backoff
            delay = 2 ** attempt * 5
            logger.warning(f"Rate limit hit, waiting {delay}s...")
            await asyncio.sleep(delay)
        
        except ParseError as e:
            logger.error(f"Parse error on attempt {attempt + 1}: {e}")
            if attempt == max_retries - 1:
                # Last attempt: return partial result
                return ExtractionResult(entities=[], relationships=[])
        
        except Exception as e:
            logger.error(f"Unexpected error: {e}")
            if attempt == max_retries - 1:
                return None
    
    return None
```

---

## 5. Graph Building Pipeline

### 5.1 Node ID Generation Strategy

**Deterministic IDs** để tránh duplicate nodes:

```python
def generate_node_id(node_type: str, **kwargs) -> str:
    """
    Generate deterministic node ID
    """
    if node_type == "VAN_BAN":
        # Use so_hieu
        return f"VB_{normalize_id(kwargs['so_hieu'])}"
    
    elif node_type == "DIEU_LUAT":
        # Use van_ban_id + so_dieu
        return f"Dieu_{kwargs['van_ban_id']}_{kwargs['so_dieu']}"
    
    elif node_type in LEGAL_ENTITY_TYPES:
        # Hash of (name + type)
        key = f"{kwargs['name']}_{node_type}"
        hash_value = hashlib.md5(key.encode()).hexdigest()[:8]
        return f"ENT_{node_type}_{hash_value}"
    
    else:
        raise ValueError(f"Unknown node type: {node_type}")
```

### 5.2 Relationship Weight Calculation

**Weight** = Số lần xuất hiện của relationship

```python
def calculate_edge_weight(
    source_id: str,
    target_id: str,
    edge_type: str,
    all_relationships: List[ExtractedRelationship],
) -> float:
    """
    Tính weight của edge dựa trên frequency
    """
    count = sum(
        1 for rel in all_relationships
        if (rel.source_entity == source_id and
            rel.target_entity == target_id and
            rel.relationship_type == edge_type)
    )
    
    # Normalize to [0.1, 1.0]
    return min(1.0, 0.1 + (count - 1) * 0.1)
```

---

## 6. Error Handling & Recovery

### 6.1 Checkpointing

```python
def save_checkpoint(
    processed_docs: List[str],
    results: Dict[str, Any],
    checkpoint_path: Path,
) -> None:
    """
    Lưu checkpoint để có thể resume
    """
    checkpoint = {
        "timestamp": datetime.now().isoformat(),
        "processed_documents": processed_docs,
        "results": results,
    }
    
    with open(checkpoint_path, 'w', encoding='utf-8') as f:
        json.dump(checkpoint, f, ensure_ascii=False, indent=2)

def load_checkpoint(checkpoint_path: Path) -> Optional[Dict[str, Any]]:
    """
    Load checkpoint nếu có
    """
    if not checkpoint_path.exists():
        return None
    
    with open(checkpoint_path, 'r', encoding='utf-8') as f:
        return json.load(f)

def resume_from_checkpoint(checkpoint_path: Path) -> List[str]:
    """
    Resume processing từ checkpoint
    """
    checkpoint = load_checkpoint(checkpoint_path)
    if checkpoint:
        return checkpoint["processed_documents"]
    return []
```

### 6.2 Graceful Degradation

Khi extraction thất bại, vẫn giữ lại cấu trúc cơ bản:

```python
def build_fallback_nodes(document: LegalDocument) -> List[GraphNode]:
    """
    Tạo nodes cơ bản ngay cả khi extraction thất bại
    """
    nodes = []
    
    # Document node (always create)
    nodes.append(GraphNode(
        node_id=f"VB_{document.so_hieu}",
        name=document.ten_van_ban,
        node_type="VAN_BAN",
        properties={"status": "extraction_failed"}
    ))
    
    # Chapter nodes
    for chapter in document.chuong:
        nodes.append(GraphNode(
            node_id=f"CH_{document.so_hieu}_{chapter.so_chuong}",
            name=chapter.ten_chuong,
            node_type="CHUONG",
        ))
        
        # Article nodes
        for article in chapter.dieu:
            nodes.append(GraphNode(
                node_id=f"Dieu_{document.so_hieu}_{article.so_dieu}",
                name=article.ten_dieu,
                node_type="DIEU_LUAT",
            ))
    
    return nodes
```

---

## 7. Caching Strategy

### 7.1 Cache Structure

```
data/cache/extraction_cache/
├── van_ban_100_2019/
│   ├── dieu_1.json
│   ├── dieu_2.json
│   └── ...
├── van_ban_45_2019/
│   └── ...
└── cache_index.json
```

### 7.2 Cache Key Generation

```python
def compute_cache_key(article: LegalArticle) -> str:
    """
    Generate cache key based on article content
    """
    content_hash = hashlib.sha256(
        article.noi_dung.encode('utf-8')
    ).hexdigest()[:16]
    
    return f"{article.van_ban_id}_dieu_{article.so_dieu}_{content_hash}"
```

### 7.3 Cache Hit/Miss Logic

```python
def load_from_cache(cache_key: str) -> Optional[ExtractionResult]:
    """
    Load extraction result from cache
    """
    cache_path = CACHE_DIR / f"{cache_key}.json"
    
    if not cache_path.exists():
        logger.debug(f"Cache miss: {cache_key}")
        return None
    
    try:
        with open(cache_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        logger.debug(f"Cache hit: {cache_key}")
        return ExtractionResult.from_dict(data)
    
    except Exception as e:
        logger.warning(f"Cache load error: {e}")
        return None
```

---

## 8. Performance Optimization

### 8.1 Parallel Processing

```python
async def process_articles_parallel(
    articles: List[LegalArticle],
    max_concurrent: int = 5,
) -> List[ExtractionResult]:
    """
    Xử lý nhiều articles song song
    """
    semaphore = asyncio.Semaphore(max_concurrent)
    
    async def process_with_semaphore(article):
        async with semaphore:
            return await extract_entities_from_article(article)
    
    tasks = [process_with_semaphore(article) for article in articles]
    results = await asyncio.gather(*tasks, return_exceptions=True)
    
    # Filter out exceptions
    return [r for r in results if isinstance(r, ExtractionResult)]
```

### 8.2 Memory Management

**Batch processing** để tránh OOM:

```python
def process_large_dataset(
    documents: List[LegalDocument],
    batch_size: int = 10,
) -> None:
    """
    Process từng batch và export intermediate results
    """
    graph_builder = NetworkXBuilder()
    
    for i in range(0, len(documents), batch_size):
        batch = documents[i:i+batch_size]
        
        # Process batch
        batch_results = process_batch(batch)
        
        # Add to graph
        for result in batch_results:
            graph_builder.add_extraction_result(result)
        
        # Save intermediate checkpoint
        checkpoint_path = OUTPUT_DIR / f"checkpoint_batch_{i}.json"
        graph_builder.save(checkpoint_path)
        
        # Clear memory
        del batch_results
        import gc
        gc.collect()
```

### 8.3 Rate Limiting

**Token bucket algorithm**:

```python
class RateLimiter:
    """
    Rate limiter cho Gemini API calls
    """
    def __init__(self, requests_per_minute: int = 15):
        self.capacity = requests_per_minute
        self.tokens = requests_per_minute
        self.last_update = time.time()
        self.lock = asyncio.Lock()
    
    async def acquire(self):
        """
        Acquire một token, wait nếu không có
        """
        async with self.lock:
            # Refill tokens
            now = time.time()
            elapsed = now - self.last_update
            self.tokens = min(
                self.capacity,
                self.tokens + elapsed * (self.capacity / 60)
            )
            self.last_update = now
            
            # Wait nếu không có token
            if self.tokens < 1:
                wait_time = (1 - self.tokens) * (60 / self.capacity)
                await asyncio.sleep(wait_time)
                self.tokens = 0
            else:
                self.tokens -= 1
```

---

## 9. Usage Examples

### 9.1 Basic Processing

```bash
# Process all documents
python main.py

# Với logging chi tiết
python main.py --verbose

# Test với một số documents
python main.py --limit 5
```

### 9.2 Single Document Processing

```bash
# Process một file cụ thể
python main.py --single data/inputs/Luật-59-2020-QH14-doanh-nghiep-2020.json
```

### 9.3 With Neo4j Export

```bash
# Export to Neo4j sau khi extraction
python main.py --export-neo4j
```

### 9.4 Resume from Checkpoint

```bash
# Tự động resume nếu có checkpoint
python main.py --resume
```

---

## 10. Troubleshooting

### 10.1 Common Issues

#### Issue 1: API Rate Limit
**Symptom**: `429 Too Many Requests` errors
**Solution**:
- Giảm `batch_size` trong settings
- Tăng delay giữa các requests
- Sử dụng `--limit` để process từng batch nhỏ

#### Issue 2: Memory Issues
**Symptom**: OOM (Out of Memory) errors
**Solution**:
- Enable checkpointing
- Giảm `batch_size`
- Process từng document một với `--single`

#### Issue 3: Parsing Errors
**Symptom**: Extraction results không đúng format
**Solution**:
- Check prompt template
- Tăng `temperature` nếu output quá rigid
- Review few-shot examples trong prompt

### 10.2 Debugging Tips

```python
# Enable debug logging
import logging
logging.basicConfig(level=logging.DEBUG)

# Inspect extraction result
result = await extractor.extract_entities_from_article(article)
print(f"Entities: {len(result.entities)}")
print(f"Relationships: {len(result.relationships)}")
for entity in result.entities:
    print(f"  - {entity.name} ({entity.entity_type})")
```

---

## 11. Monitoring & Analytics

### 11.1 Extraction Statistics

```json
{
  "total_documents": 31,
  "processed_documents": 31,
  "failed_documents": 0,
  "total_articles": 450,
  "processed_articles": 450,
  "total_entities": 1250,
  "total_relationships": 850,
  "total_references": 320,
  "processing_time_seconds": 1800,
  "avg_entities_per_article": 2.78,
  "avg_relationships_per_article": 1.89,
  "entity_type_distribution": {
    "CA_NHAN": 150,
    "TO_CHUC": 120,
    "QUYEN": 200,
    "...": "..."
  },
  "relationship_type_distribution": {
    "CO_QUYEN": 180,
    "CO_NGHIA_VU": 150,
    "VI_PHAM_BI_PHAT": 120,
    "...": "..."
  }
}
```

### 11.2 Quality Metrics

- **Entity Coverage**: % articles có ít nhất 1 entity
- **Relationship Density**: avg relationships per entity
- **Reference Completeness**: % references được resolve thành công
- **Cache Hit Rate**: % cache hits trong total requests

---

## 12. Future Enhancements

### 12.1 Planned Features

- [ ] **Incremental Updates**: Chỉ process documents mới/thay đổi
- [ ] **Entity Linking**: Link entities với external knowledge bases (e.g., Wikidata)
- [ ] **Confidence Scoring**: Tính confidence score cho mỗi extraction
- [ ] **Multi-LLM Support**: Hỗ trợ GPT-4, Claude ngoài Gemini
- [ ] **Web Interface**: UI để browse và query graph
- [ ] **Query Engine**: Natural language query trên graph

### 12.2 Performance Targets

- **Throughput**: 100 articles/minute (hiện tại: ~15 articles/minute)
- **Accuracy**: >90% entity precision (hiện tại: ~85%)
- **Cache Hit Rate**: >70% (hiện tại: ~50%)

---

## 📚 References

- [LightRAG Architecture](https://arxiv.org/abs/2310.04799)
- [Gemini API Documentation](https://ai.google.dev/docs)
- [NetworkX Guide](https://networkx.org/documentation/stable/)
- [Neo4j Cypher Reference](https://neo4j.com/docs/cypher-manual/)

---

**Last Updated**: January 15, 2026  
**Version**: 1.0.0
