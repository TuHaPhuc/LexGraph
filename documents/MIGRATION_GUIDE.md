# Migration Guide: Upgrading to v2.0 with Advanced Features

This guide helps you migrate from v1.0 to v2.0 with advanced features inspired by LightRAG.

## 🔄 What's New in v2.0

### Major Features Added:
1. **LLM-based Summarization** - Map-reduce entity/relationship description merging
2. **Vector Database** - Semantic search with embeddings
3. **Keyed Locking** - Thread-safe concurrent operations
4. **Advanced Relationship Merging** - Comprehensive keyword/description/weight merging

## 📦 Installation

### Update Dependencies

```bash
# Update requirements
pip install -r requirements.txt --upgrade

# New dependencies:
# - nano-vectordb>=0.1.0
# - scipy>=1.10.0
# - tiktoken>=0.5.0
```

### Configuration Changes

Update your `.env` file:

```env
# Existing
GEMINI_API_KEY=your_key_here

# NEW: Optional - for better embeddings
OPENAI_API_KEY=your_openai_key  # Optional

# NEW: Vector storage settings
ENABLE_VECTOR_STORAGE=true
ENABLE_SUMMARIZATION=true
```

## 🔨 Code Migration

### 1. Basic Graph Builder (v1.0 → v2.0)

**Before (v1.0):**
```python
from storage.graph_builder import LegalKnowledgeGraphBuilder

# Simple initialization
graph_builder = LegalKnowledgeGraphBuilder(backend="networkx")

# Add entity
graph_builder.add_entity(entity)
```

**After (v2.0):**
```python
from storage.graph_builder import LegalKnowledgeGraphBuilder

# Initialize with advanced features
graph_builder = LegalKnowledgeGraphBuilder(
    backend="networkx",
    enable_vector_storage=True,      # NEW: Enable vector DB
    enable_summarization=True,        # NEW: Enable LLM summarization
    enable_advanced_operations=True   # NEW: Enable advanced merging
)

# Add entity (now with vector embedding)
await graph_builder.add_entity(entity)  # Note: async!
```

### 2. Entity Extraction (v1.0 → v2.0)

**Before (v1.0):**
```python
# Extract entities
result = await extractor.extract_from_article(article)

# Add to graph (simple)
for entity in result.entities:
    graph_builder.add_entity(entity)
```

**After (v2.0):**
```python
# Extract entities
result = await extractor.extract_from_article(article)

# Add with automatic deduplication and summarization
for entity in result.entities:
    await graph_builder.add_entity_with_deduplication(
        entity=entity,
        use_summarization=True  # Auto-summarize if duplicates found
    )
```

### 3. Searching (New in v2.0)

**Before (v1.0):**
```python
# Only exact match possible
node = graph.get_node("Thủ tướng")
```

**After (v2.0):**
```python
# Semantic search!
results = await graph_builder.search_entities(
    query="Ai có quyền ban hành nghị định?",
    top_k=10
)

for entity_id, similarity, metadata in results:
    print(f"{metadata['entity_name']}: {similarity:.2f}")
```

### 4. Concurrent Operations (New in v2.0)

**Before (v1.0):**
```python
# No concurrency control - risk of race conditions!
def update_entity(entity_name):
    node = graph.get_node(entity_name)
    node['description'] += " updated"
    graph.update_node(entity_name, node)

# Multiple threads → data loss risk
```

**After (v2.0):**
```python
from storage.keyed_lock import lock_entities

# Thread-safe updates
async def update_entity(entity_name):
    async with lock_entities([entity_name]):
        node = await graph.get_node(entity_name)
        node['description'] += " updated"
        await graph.update_node(entity_name, node)

# Multiple threads → safe!
```

## 🎯 Migration Scenarios

### Scenario 1: Existing Graph → Add Vector Search

```python
# Step 1: Initialize vector storage
from storage.vector_storage import EntityVectorStorage

entity_vdb = EntityVectorStorage(
    storage_path=Path("outputs/vectors"),
    api_key=os.getenv("GEMINI_API_KEY")
)

# Step 2: Migrate existing entities
existing_entities = graph_builder.get_all_entities()

for entity_name, entity_data in existing_entities.items():
    await entity_vdb.add_entity(
        entity_name=entity_name,
        entity_type=entity_data['entity_type'],
        description=entity_data['description'],
        source_article=entity_data.get('source_article', ''),
        source_law=entity_data.get('source_law', '')
    )

print(f"Migrated {len(existing_entities)} entities to vector storage")
```

### Scenario 2: Merge Duplicate Entities

```python
from storage.summarization import LLMSummarizer, SummarizerConfig
from storage.graph_operations import AdvancedGraphOperations

# Initialize
summarizer = LLMSummarizer(
    config=SummarizerConfig(),
    gemini_api_key=os.getenv("GEMINI_API_KEY")
)

graph_ops = AdvancedGraphOperations(
    graph_storage=graph_builder.graph,
    entities_vdb=entity_vdb,
    summarizer=summarizer
)

# Find duplicates (manual or automated)
duplicates = [
    "Bộ trưởng Bộ Giáo dục",
    "Bộ trưởng Bộ GD",
    "Bộ trưởng Bộ GDĐT"
]

# Merge into canonical name
await graph_ops.merge_entities(
    source_entities=duplicates,
    target_entity="Bộ trưởng Bộ Giáo dục",
    merge_strategy="summarize"
)
```

### Scenario 3: Upgrade Relationship Merging

```python
# Old way: Only weight accumulation
graph_builder.add_edge(edge)  # weight += 1

# New way: Full merging
await graph_ops.merge_relationships(
    relationships_data={
        ("Thủ tướng", "Quốc hội"): [
            {"keywords": "trách nhiệm", "description": "...", "weight": 1.0},
            {"keywords": "bầu cử", "description": "...", "weight": 1.0},
        ]
    }
)
# Result: merged keywords + summarized description + total weight
```

## ⚠️ Breaking Changes

### 1. Async/Await Required

Many operations are now async:

```python
# Before
graph_builder.add_entity(entity)

# After
await graph_builder.add_entity(entity)
```

**Fix:** Wrap calls in async functions:
```python
async def main():
    await graph_builder.add_entity(entity)

if __name__ == "__main__":
    asyncio.run(main())
```

### 2. Constructor Changes

```python
# Before
builder = LegalKnowledgeGraphBuilder(backend="networkx")

# After
builder = LegalKnowledgeGraphBuilder(
    backend="networkx",
    enable_vector_storage=False,  # Explicitly set if not needed
    enable_summarization=False,
    enable_advanced_operations=False
)
```

### 3. Statistics Format Changed

```python
# Before
stats = {
    "nodes_added": 100,
    "edges_added": 200
}

# After (more detailed)
stats = {
    "total_entities": 100,
    "total_relationships": 200,
    "vector_records": 100,
    "summarization_calls": 15,
    "lock_acquisitions": 50
}
```

## ✅ Testing Your Migration

### Run Tests

```python
# Test 1: Vector search works
results = await entity_vdb.search_similar_entities("Thủ tướng", top_k=5)
assert len(results) > 0

# Test 2: Summarization works
summary = await summarizer.summarize_entity_descriptions(
    "Test Entity",
    ["Description 1", "Description 2", "Description 3"]
)
assert len(summary) < sum(len(d) for d in descriptions)

# Test 3: Locking works (no race conditions)
async def concurrent_test():
    tasks = [update_entity("Entity1") for _ in range(10)]
    await asyncio.gather(*tasks)
    # Verify count is exactly 10 (not less due to race conditions)

# Test 4: Relationship merging
await graph_ops.merge_relationships(test_data)
edge = await graph.get_edge("Entity1", "Entity2")
assert "merged" in edge["keywords"]
```

## 📊 Performance Considerations

### Before Migration:
- Entity addition: ~100ms (no vectors)
- Search: O(n) graph traversal
- Concurrent updates: Race conditions

### After Migration:
- Entity addition: ~200-300ms (with embedding)
- Search: O(log n) vector search
- Concurrent updates: Safe with minimal overhead

### Optimization Tips:

1. **Batch Operations**
```python
# Don't do this:
for entity in entities:
    await add_entity(entity)  # Many API calls

# Do this:
await add_entities_batch(entities)  # Batched API calls
```

2. **Cache Embeddings**
```python
# Enable caching
entity_vdb = EntityVectorStorage(
    storage_path=path,
    enable_cache=True
)
```

3. **Tune Summarization**
```python
config = SummarizerConfig(
    force_llm_summary_on_merge=5,  # Only summarize if 5+ descriptions
    summary_context_size=8192       # Larger context for fewer LLM calls
)
```

## 🆘 Troubleshooting

### Issue 1: "nano-vectordb not found"
```bash
pip install nano-vectordb
```

### Issue 2: Embeddings are slow
```python
# Use local embeddings instead of Gemini
from sentence_transformers import SentenceTransformer

model = SentenceTransformer('paraphrase-multilingual-MiniLM-L12-v2')
# Configure in settings
```

### Issue 3: Deadlocks with keyed locking
```python
# Make sure keys are always sorted!
keys = sorted(["Entity2", "Entity1"])  # Consistent order
async with lock_entities(keys):
    # ...
```

## 📚 Additional Resources

- [ADVANCED_FEATURES.md](ADVANCED_FEATURES.md) - Detailed feature documentation
- [examples/advanced_features_demo.py](examples/advanced_features_demo.py) - Code examples
- [LightRAG Paper](https://arxiv.org/abs/2410.05779) - Original research

## 🎉 Success Checklist

- [ ] Updated dependencies
- [ ] Updated configuration (.env)
- [ ] Migrated code to async/await
- [ ] Tested vector search
- [ ] Tested summarization
- [ ] Tested concurrent operations
- [ ] Performance benchmarks acceptable
- [ ] Documentation updated

---

**Questions?** Open an issue or check [ADVANCED_FEATURES.md](ADVANCED_FEATURES.md) for detailed examples.
