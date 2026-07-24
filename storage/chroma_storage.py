"""
ChromaDB Cloud Storage Implementation
======================================
Vector database storage using ChromaDB Cloud for semantic search.
"""

import asyncio
import logging
from pathlib import Path
from typing import List, Dict, Any, Optional, Callable
import numpy as np

from storage.base import VectorDBStorage, compute_mdhash_id

logger = logging.getLogger(__name__)


try:
    import chromadb
    from chromadb.config import Settings
    CHROMA_AVAILABLE = True
except ImportError:
    CHROMA_AVAILABLE = False
    logger.warning(
        "chromadb not available. Install with: pip install chromadb"
    )


class ChromaDBStorage(VectorDBStorage):
    """
    Vector database storage using ChromaDB Cloud.
    Supports both entity and relationship embeddings.
    """
    
    def __init__(
        self,
        namespace: str,
        global_config: Dict[str, Any],
        embedding_func: Callable,
        meta_fields: Optional[set] = None
    ):
        super().__init__(namespace, global_config, embedding_func, meta_fields)
        
        if not CHROMA_AVAILABLE:
            raise ImportError(
                "chromadb is required. Install with: pip install chromadb"
            )
        
        # Get ChromaDB Cloud credentials from config
        self.api_key = global_config.get("chroma_api_key")
        self.tenant = global_config.get("chroma_tenant")
        self.database = global_config.get("chroma_database", "Dev")
        
        if not self.api_key or not self.tenant:
            raise ValueError(
                "ChromaDB Cloud credentials required. Set 'chroma_api_key' and 'chroma_tenant' in config."
            )
        
        # Initialize ChromaDB Cloud client
        try:
            self._client = chromadb.CloudClient(
                api_key=self.api_key,
                tenant=self.tenant,
                database=self.database
            )
            logger.info(f"Connected to ChromaDB Cloud: {self.database}")
        except Exception as e:
            logger.error(f"Failed to connect to ChromaDB Cloud: {e}")
            raise
        
        # Get or create collection
        collection_name = f"{namespace}_collection"
        try:
            self._collection = self._client.get_or_create_collection(
                name=collection_name,
                metadata={
                    "hnsw:space": global_config.get("similarity_metric", "cosine"),
                    "description": f"Legal Knowledge Graph {namespace}"
                }
            )
            logger.info(f"Using collection: {collection_name}")
        except Exception as e:
            logger.error(f"Failed to create collection: {e}")
            raise
        
        self._embedding_cache = {}  # Cache embeddings
    
    async def upsert(self, data: Dict[str, Dict[str, Any]]) -> None:
        """
        Insert or update vectors in ChromaDB.
        
        Args:
            data: Dict mapping IDs to data with 'content' field
                  {
                      "ent-abc123": {
                          "content": "Text for embedding",
                          "entity_name": "Bộ trưởng",
                          "entity_type": "CO_QUAN_NHA_NUOC",
                          ...other metadata...
                      }
                  }
        """
        if not data:
            return
        
        # Prepare data for embedding
        ids = []
        contents = []
        metadata_list = []
        
        for id, item in data.items():
            content = item.get("content", "")
            if not content:
                logger.warning(f"Empty content for ID: {id}")
                continue
            
            ids.append(id)
            contents.append(content)
            
            # Prepare metadata (exclude content to save space)
            metadata = {k: v for k, v in item.items() if k != "content"}
            # ChromaDB metadata values must be str, int, float, or bool
            metadata = self._sanitize_metadata(metadata)
            metadata_list.append(metadata)
        
        if not contents:
            return
        
        # Generate embeddings
        try:
            embeddings = await self._embed_batch(contents)
        except Exception as e:
            logger.error(f"Error generating embeddings: {e}")
            raise
        
        # Upsert to ChromaDB
        try:
            self._collection.upsert(
                ids=ids,
                embeddings=embeddings,
                metadatas=metadata_list,
                documents=contents  # Store original text
            )
            logger.debug(f"Upserted {len(ids)} vectors to {self.namespace}")
        except Exception as e:
            logger.error(f"Error upserting to ChromaDB: {e}")
            raise
    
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
            query_embedding = await self._embed(query)
        except Exception as e:
            logger.error(f"Error generating query embedding: {e}")
            return []
        
        # Query ChromaDB
        try:
            results = self._collection.query(
                query_embeddings=[query_embedding],
                n_results=top_k,
                include=["metadatas", "documents", "distances"]
            )
            
            # Format results
            formatted_results = []
            for i in range(len(results['ids'][0])):
                formatted_results.append({
                    'id': results['ids'][0][i],
                    'similarity': 1 - results['distances'][0][i],  # Convert distance to similarity
                    'metadata': results['metadatas'][0][i],
                    'content': results['documents'][0][i]
                })
            
            return formatted_results
        
        except Exception as e:
            logger.error(f"Error querying ChromaDB: {e}")
            return []
    
    async def get_by_ids(self, ids: List[str]) -> List[Dict[str, Any]]:
        """Get vectors by IDs"""
        try:
            results = self._collection.get(
                ids=ids,
                include=["metadatas", "documents", "embeddings"]
            )
            
            formatted_results = []
            for i in range(len(results['ids'])):
                formatted_results.append({
                    'id': results['ids'][i],
                    'metadata': results['metadatas'][i],
                    'content': results['documents'][i],
                    'embedding': results['embeddings'][i] if results['embeddings'] else None
                })
            
            return formatted_results
        
        except Exception as e:
            logger.error(f"Error getting by IDs: {e}")
            return []
    
    async def get_by_id(self, id: str) -> Optional[Dict[str, Any]]:
        """Get single vector by ID"""
        results = await self.get_by_ids([id])
        return results[0] if results else None
    
    async def delete(self, ids: List[str]) -> None:
        """Delete vectors by IDs"""
        if not ids:
            return
        try:
            self._collection.delete(ids=ids)
            logger.debug(f"Deleted {len(ids)} vectors from {self.namespace}")
        except Exception as e:
            logger.error(f"Error deleting vectors: {e}")
            raise
    
    async def drop(self) -> None:
        """Drop entire collection and recreate it"""
        try:
            collection_name = self._collection.name
            # Get similarity metric from current collection metadata
            current_metadata = self._collection.metadata or {}
            similarity_metric = current_metadata.get("hnsw:space", "cosine")
            
            self._client.delete_collection(collection_name)
            logger.info(f"Dropped collection: {collection_name}")
            
            # Wait a bit for soft-delete to complete on ChromaDB Cloud
            import time
            time.sleep(1)
            
            # Recreate the collection with create_collection (not get_or_create)
            # This forces creation of a new collection
            try:
                self._collection = self._client.create_collection(
                    name=collection_name,
                    metadata={"hnsw:space": similarity_metric}
                )
            except Exception:
                # If create fails (already exists), try get_or_create
                self._collection = self._client.get_or_create_collection(
                    name=collection_name,
                    metadata={"hnsw:space": similarity_metric}
                )
            logger.info(f"Recreated collection: {collection_name}")
        except Exception as e:
            logger.error(f"Error dropping collection: {e}")
            raise
    
    def get_statistics(self) -> Dict[str, Any]:
        """Get collection statistics"""
        try:
            count = self._collection.count()
            return {
                "namespace": self.namespace,
                "total_vectors": count,
                "collection_name": self._collection.name,
                "database": self.database
            }
        except Exception as e:
            logger.error(f"Error getting statistics: {e}")
            return {
                "namespace": self.namespace,
                "total_vectors": 0,
                "error": str(e)
            }
    
    def _sanitize_metadata(self, metadata: Dict[str, Any]) -> Dict[str, Any]:
        """
        Sanitize metadata to ensure ChromaDB compatibility.
        ChromaDB only accepts str, int, float, bool values.
        """
        sanitized = {}
        for key, value in metadata.items():
            if value is None:
                sanitized[key] = ""
            elif isinstance(value, (str, int, float, bool)):
                sanitized[key] = value
            elif isinstance(value, list):
                # Convert list to comma-separated string
                sanitized[key] = ", ".join(str(v) for v in value)
            else:
                # Convert other types to string
                sanitized[key] = str(value)
        return sanitized
    
    async def _embed(self, text: str) -> List[float]:
        """Generate embedding for single text"""
        if text in self._embedding_cache:
            return self._embedding_cache[text]
        
        embedding = await self.embedding_func([text])
        embedding_vector = embedding[0] if isinstance(embedding[0], list) else embedding[0].tolist()
        
        self._embedding_cache[text] = embedding_vector
        return embedding_vector
    
    async def _embed_batch(self, texts: List[str]) -> List[List[float]]:
        """Generate embeddings for batch of texts"""
        embeddings = await self.embedding_func(texts)
        
        # Convert to list if needed
        if isinstance(embeddings, np.ndarray):
            embeddings = embeddings.tolist()
        elif isinstance(embeddings[0], np.ndarray):
            embeddings = [e.tolist() for e in embeddings]
        
        return embeddings


class EntityVectorStorage:
    """Convenience wrapper for entity vector storage"""
    
    def __init__(
        self,
        api_key: str,
        tenant: str,
        database: str,
        embedding_func: Callable
    ):
        config = {
            "chroma_api_key": api_key,
            "chroma_tenant": tenant,
            "chroma_database": database,
        }
        
        self.storage = ChromaDBStorage(
            namespace="legal_entities",
            global_config=config,
            embedding_func=embedding_func,
            meta_fields={"entity_name", "entity_type", "source_article", "source_law"}
        )
    
    async def add_entity(
        self,
        entity_name: str,
        entity_type: str,
        description: str,
        source_article: str,
        source_law: str
    ):
        """Add single entity"""
        entity_id = compute_mdhash_id(f"{entity_name}_{entity_type}", prefix="ent")
        
        data = {
            entity_id: {
                "content": f"{entity_name}\n{entity_type}\n{description}",
                "entity_name": entity_name,
                "entity_type": entity_type,
                "description": description,
                "source_article": source_article,
                "source_law": source_law
            }
        }
        
        await self.storage.upsert(data)
    
    async def search_similar_entities(
        self,
        query: str,
        top_k: int = 10
    ) -> List[Dict[str, Any]]:
        """Search similar entities"""
        return await self.storage.query(query, top_k)


class RelationshipVectorStorage:
    """Convenience wrapper for relationship vector storage"""
    
    def __init__(
        self,
        api_key: str,
        tenant: str,
        database: str,
        embedding_func: Callable
    ):
        config = {
            "chroma_api_key": api_key,
            "chroma_tenant": tenant,
            "chroma_database": database,
        }
        
        self.storage = ChromaDBStorage(
            namespace="legal_relationships",
            global_config=config,
            embedding_func=embedding_func,
            meta_fields={"source_entity", "target_entity", "relationship_type", "source_article"}
        )
    
    async def add_relationship(
        self,
        source_entity: str,
        target_entity: str,
        relationship_type: str,
        keywords: str,
        description: str,
        source_article: str,
        source_law: str
    ):
        """Add single relationship"""
        rel_id = compute_mdhash_id(
            f"{source_entity}_{target_entity}_{relationship_type}",
            prefix="rel"
        )
        
        data = {
            rel_id: {
                "content": f"{source_entity}\t{target_entity}\n{keywords}\n{description}",
                "source_entity": source_entity,
                "target_entity": target_entity,
                "relationship_type": relationship_type,
                "keywords": keywords,
                "description": description,
                "source_article": source_article,
                "source_law": source_law
            }
        }
        
        await self.storage.upsert(data)
    
    async def search_similar_relationships(
        self,
        query: str,
        top_k: int = 10
    ) -> List[Dict[str, Any]]:
        """Search similar relationships"""
        return await self.storage.query(query, top_k)
