"""
Vector Database Storage Implementation
=======================================
Implement NanoVectorDB cho semantic search của entities và relationships.
Lightweight, không cần external database server.
"""

import asyncio
import json
import logging
from pathlib import Path
from typing import List, Dict, Any, Optional, Callable
import numpy as np

from storage.base import VectorDBStorage, compute_mdhash_id

logger = logging.getLogger(__name__)


try:
    from nano_vectordb import NanoVectorDB
    NANOVEC_AVAILABLE = True
except ImportError:
    NANOVEC_AVAILABLE = False
    # Don't warn here - only warn when actually trying to use NanoVectorDB
    # Users may be using ChromaDB Cloud instead


class NanoVecStorage(VectorDBStorage):
    """
    Vector database storage using NanoVectorDB.
    Lightweight, file-based vector search.
    """
    
    def __init__(
        self,
        namespace: str,
        global_config: Dict[str, Any],
        embedding_func: Callable,
        meta_fields: Optional[set] = None
    ):
        super().__init__(namespace, global_config, embedding_func, meta_fields)
        
        if not NANOVEC_AVAILABLE:
            raise ImportError(
                "nano-vectordb is required. Install with: pip install nano-vectordb"
            )
        
        # Setup storage path
        workspace = global_config.get("workspace", "default")
        output_dir = global_config.get("output_dir", "./outputs")
        self.storage_path = Path(output_dir) / workspace / f"{namespace}_nanovec.json"
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Initialize NanoVectorDB
        embedding_dim = global_config.get("embedding_dim", 768)
        self._client = NanoVectorDB(
            embedding_dim,
            storage_file=str(self.storage_path),
            # Metric can be "cosine", "l2", or "ip" (inner product)
            metric=global_config.get("similarity_metric", "cosine")
        )
        
        # Load existing data if available
        if self.storage_path.exists():
            try:
                self._client.load()
                logger.info(
                    f"Loaded {len(self._client)} vectors from {self.storage_path}"
                )
            except Exception as e:
                logger.warning(f"Failed to load existing vectors: {e}")
        
        self._embedding_cache = {}  # Cache embeddings
    
    async def upsert(self, data: Dict[str, Dict[str, Any]]) -> None:
        """
        Insert or update vectors.
        
        Args:
            data: Dict mapping IDs to data with 'content' field
                  {
                      "ent-abc123": {
                          "content": "Text for embedding",
                          "entity_name": "Bộ trưởng",
                          ...other metadata...
                      }
                  }
        """
        if not data:
            return
        
        # Prepare data for embedding
        contents = []
        ids = []
        metadata_list = []
        
        for id, item in data.items():
            content = item.get("content", "")
            if not content:
                logger.warning(f"Empty content for ID: {id}")
                continue
            
            contents.append(content)
            ids.append(id)
            
            # Prepare metadata (exclude content to save space)
            metadata = {k: v for k, v in item.items() if k != "content"}
            metadata_list.append(metadata)
        
        if not contents:
            return
        
        # Generate embeddings
        try:
            embeddings = await self._embed_batch(contents)
        except Exception as e:
            logger.error(f"Error generating embeddings: {e}")
            raise
        
        # Upsert to NanoVectorDB
        for id, embedding, metadata in zip(ids, embeddings, metadata_list):
            # Store as dict with id, vector, and metadata
            self._client.upsert(
                [
                    {
                        "__id__": id,
                        "__vector__": embedding,
                        **metadata
                    }
                ]
            )
        
        # Save to disk
        self._client.save()
        
        logger.debug(f"Upserted {len(ids)} vectors to {self.namespace}")
    
    async def query(
        self,
        query: str,
        top_k: int = 10
    ) -> List[Dict[str, Any]]:
        """
        Query similar vectors by text.
        
        Returns:
            List of results with id, distance/similarity, and metadata
        """
        if not query:
            return []
        
        # Generate query embedding
        try:
            query_embedding = await self._embed_single(query)
        except Exception as e:
            logger.error(f"Error embedding query: {e}")
            return []
        
        # Search
        results = self._client.query(query_embedding, top_k=top_k)
        
        # Format results
        formatted_results = []
        for item in results:
            result = {
                "id": item.get("__id__"),
                "distance": item.get("__distance__", 0.0),
                "similarity": 1.0 - item.get("__distance__", 0.0),  # Convert distance to similarity
            }
            # Add metadata
            for key, value in item.items():
                if key not in ["__id__", "__vector__", "__distance__"]:
                    result[key] = value
            
            formatted_results.append(result)
        
        return formatted_results
    
    async def get_by_id(self, id: str) -> Optional[Dict[str, Any]]:
        """Get vector data by ID"""
        results = self._client.get([id])
        if results:
            item = results[0]
            # Format result (exclude vector)
            return {
                k: v for k, v in item.items()
                if k not in ["__vector__"]
            }
        return None
    
    async def get_by_ids(self, ids: List[str]) -> List[Dict[str, Any]]:
        """Get multiple vectors by IDs"""
        if not ids:
            return []
        
        results = self._client.get(ids)
        
        # Format results
        formatted_results = []
        for item in results:
            if item:
                formatted_results.append({
                    k: v for k, v in item.items()
                    if k not in ["__vector__"]
                })
            else:
                formatted_results.append(None)
        
        return formatted_results
    
    async def delete(self, ids: List[str]) -> None:
        """Delete vectors by IDs"""
        if not ids:
            return
        
        for id in ids:
            self._client.delete([id])
        
        self._client.save()
        logger.debug(f"Deleted {len(ids)} vectors from {self.namespace}")
    
    async def drop(self) -> None:
        """Drop entire collection"""
        self._client = NanoVectorDB(
            self.global_config.get("embedding_dim", 768),
            storage_file=str(self.storage_path),
            metric=self.global_config.get("similarity_metric", "cosine")
        )
        
        if self.storage_path.exists():
            self.storage_path.unlink()
        
        logger.info(f"Dropped collection: {self.namespace}")
    
    async def _embed_single(self, text: str) -> List[float]:
        """Generate embedding for single text"""
        # Check cache
        if text in self._embedding_cache:
            return self._embedding_cache[text]
        
        # Generate embedding
        embeddings = await self.embedding_func([text])
        embedding = embeddings[0] if isinstance(embeddings[0], list) else embeddings
        
        # Cache
        self._embedding_cache[text] = embedding
        
        return embedding
    
    async def _embed_batch(self, texts: List[str]) -> List[List[float]]:
        """Generate embeddings for batch of texts"""
        # Check cache
        uncached_indices = []
        uncached_texts = []
        results = [None] * len(texts)
        
        for i, text in enumerate(texts):
            if text in self._embedding_cache:
                results[i] = self._embedding_cache[text]
            else:
                uncached_indices.append(i)
                uncached_texts.append(text)
        
        # Generate embeddings for uncached texts
        if uncached_texts:
            embeddings = await self.embedding_func(uncached_texts)
            
            # Store in cache and results
            for i, embedding in zip(uncached_indices, embeddings):
                emb = embedding if isinstance(embedding, list) else embedding.tolist()
                self._embedding_cache[texts[i]] = emb
                results[i] = emb
        
        return results
    
    def __len__(self) -> int:
        """Get number of vectors"""
        return len(self._client)


class MockEmbeddingFunc:
    """
    Mock embedding function for testing.
    Generates random embeddings.
    """
    
    def __init__(self, dim: int = 768):
        self.dim = dim
    
    async def __call__(self, texts: List[str]) -> List[List[float]]:
        """Generate mock embeddings"""
        import hashlib
        
        embeddings = []
        for text in texts:
            # Deterministic random based on text
            seed = int(hashlib.md5(text.encode()).hexdigest()[:8], 16)
            np.random.seed(seed)
            
            # Generate random embedding
            embedding = np.random.randn(self.dim).tolist()
            embeddings.append(embedding)
        
        return embeddings


# Example usage and testing
async def _test_nanovec_storage():
    """Test NanoVec storage"""
    
    if not NANOVEC_AVAILABLE:
        print("NanoVectorDB not available. Skipping test.")
        return
    
    # Setup
    config = {
        "workspace": "test",
        "output_dir": "./test_outputs",
        "embedding_dim": 128,  # Small for testing
        "similarity_metric": "cosine"
    }
    
    embedding_func = MockEmbeddingFunc(dim=128)
    
    storage = NanoVecStorage(
        namespace="entities",
        global_config=config,
        embedding_func=embedding_func
    )
    
    # Test 1: Upsert entities
    print("Test 1: Upserting entities...")
    entities_data = {
        "ent-001": {
            "content": "Bộ trưởng là người đứng đầu bộ, chịu trách nhiệm quản lý",
            "entity_name": "Bộ trưởng",
            "entity_type": "CO_QUAN_NHA_NUOC"
        },
        "ent-002": {
            "content": "Thủ tướng là người đứng đầu chính phủ",
            "entity_name": "Thủ tướng",
            "entity_type": "CO_QUAN_NHA_NUOC"
        },
        "ent-003": {
            "content": "Quốc hội là cơ quan quyền lực nhà nước cao nhất",
            "entity_name": "Quốc hội",
            "entity_type": "CO_QUAN_NHA_NUOC"
        }
    }
    
    await storage.upsert(entities_data)
    print(f"✓ Upserted {len(entities_data)} entities")
    
    # Test 2: Query by similarity
    print("\nTest 2: Querying similar entities...")
    query = "Ai là người đứng đầu?"
    results = await storage.query(query, top_k=2)
    
    print(f"Query: {query}")
    for i, result in enumerate(results, 1):
        print(f"  {i}. {result.get('entity_name')} (similarity: {result.get('similarity', 0):.3f})")
    
    # Test 3: Get by ID
    print("\nTest 3: Getting entity by ID...")
    entity = await storage.get_by_id("ent-001")
    print(f"Entity: {entity.get('entity_name')} - {entity.get('entity_type')}")
    
    # Test 4: Delete
    print("\nTest 4: Deleting entity...")
    await storage.delete(["ent-003"])
    print(f"✓ Deleted entity ent-003")
    print(f"Remaining vectors: {len(storage)}")
    
    # Cleanup
    await storage.drop()
    print("\n✓ Cleaned up test data")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(_test_nanovec_storage())
