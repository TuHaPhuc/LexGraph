"""
Base Storage Abstractions for Legal Knowledge Graph
===================================================
Định nghĩa các abstract classes cho storage layers:
- GraphStorage: Lưu trữ graph structure
- VectorDBStorage: Lưu trữ embeddings cho semantic search
- KVStorage: Lưu trữ key-value data (chunks, mappings)
"""

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, Tuple, Union
from dataclasses import dataclass
import logging

logger = logging.getLogger(__name__)


@dataclass
class StorageConfig:
    """Configuration cho storage backends"""
    storage_type: str  # "networkx", "neo4j", "nanovec", "json"
    enable_cache: bool = True
    workspace: str = "default"
    embedding_dim: int = 768
    
    # Vector DB specific
    similarity_metric: str = "cosine"  # "cosine", "euclidean", "dot"
    
    # Neo4j specific
    neo4j_uri: Optional[str] = None
    neo4j_user: Optional[str] = None
    neo4j_password: Optional[str] = None


class GraphStorage(ABC):
    """
    Abstract base class cho Graph Storage.
    Quản lý nodes (entities) và edges (relationships).
    """
    
    def __init__(self, namespace: str = "graph", **kwargs):
        self.namespace = namespace
        self.global_config = kwargs
    
    @abstractmethod
    async def has_node(self, node_id: str) -> bool:
        """Check if node exists"""
        pass
    
    @abstractmethod
    async def has_edge(self, source_id: str, target_id: str) -> bool:
        """Check if edge exists"""
        pass
    
    @abstractmethod
    async def node_degree(self, node_id: str) -> int:
        """Get node degree (number of connections)"""
        pass
    
    @abstractmethod
    async def edge_degree(self, src_id: str, tgt_id: str) -> int:
        """Get edge degree (combined degree of both endpoints)"""
        pass
    
    @abstractmethod
    async def get_node(self, node_id: str) -> Optional[Dict[str, Any]]:
        """Get node data"""
        pass
    
    @abstractmethod
    async def get_edge(self, source_id: str, target_id: str) -> Optional[Dict[str, Any]]:
        """Get edge data"""
        pass
    
    @abstractmethod
    async def get_node_edges(self, node_id: str) -> List[Tuple[str, str]]:
        """Get all edges connected to node"""
        pass
    
    @abstractmethod
    async def upsert_node(self, node_id: str, node_data: Dict[str, Any]) -> None:
        """Insert or update node"""
        pass
    
    @abstractmethod
    async def upsert_edge(
        self, 
        source_id: str, 
        target_id: str, 
        edge_data: Dict[str, Any]
    ) -> None:
        """Insert or update edge"""
        pass
    
    @abstractmethod
    async def delete_node(self, node_id: str) -> None:
        """Delete node and all connected edges"""
        pass
    
    @abstractmethod
    async def delete_edge(self, source_id: str, target_id: str) -> None:
        """Delete edge"""
        pass
    
    @abstractmethod
    async def get_all_nodes(self) -> List[str]:
        """Get all node IDs"""
        pass
    
    @abstractmethod
    async def get_all_edges(self) -> List[Tuple[str, str]]:
        """Get all edges as (source, target) tuples"""
        pass


class VectorDBStorage(ABC):
    """
    Abstract base class cho Vector Database Storage.
    Lưu trữ embeddings cho entities và relationships để semantic search.
    """
    
    def __init__(
        self, 
        namespace: str,
        global_config: Dict[str, Any],
        embedding_func: callable,
        meta_fields: Optional[set] = None
    ):
        self.namespace = namespace
        self.global_config = global_config
        self.embedding_func = embedding_func
        self.meta_fields = meta_fields or set()
    
    @abstractmethod
    async def upsert(self, data: Dict[str, Dict[str, Any]]) -> None:
        """
        Insert or update vectors.
        
        Args:
            data: Dict mapping IDs to data dicts with 'content' field
                  Example: {
                      "ent-abc123": {
                          "content": "Entity name and description for embedding",
                          "entity_name": "Bộ trưởng",
                          "entity_type": "CO_QUAN_NHA_NUOC"
                      }
                  }
        """
        pass
    
    @abstractmethod
    async def query(
        self, 
        query: str, 
        top_k: int = 10
    ) -> List[Dict[str, Any]]:
        """
        Query similar vectors by text.
        
        Args:
            query: Query text
            top_k: Number of results
        
        Returns:
            List of results with id, similarity score, and metadata
        """
        pass
    
    @abstractmethod
    async def get_by_id(self, id: str) -> Optional[Dict[str, Any]]:
        """Get vector data by ID"""
        pass
    
    @abstractmethod
    async def get_by_ids(self, ids: List[str]) -> List[Dict[str, Any]]:
        """Get multiple vectors by IDs"""
        pass
    
    @abstractmethod
    async def delete(self, ids: List[str]) -> None:
        """Delete vectors by IDs"""
        pass
    
    @abstractmethod
    async def drop(self) -> None:
        """Drop entire collection"""
        pass
    
    async def embed_text(self, text: str) -> List[float]:
        """Generate embedding for text"""
        try:
            return await self.embedding_func([text])
        except Exception as e:
            logger.error(f"Error embedding text: {e}")
            raise


class KVStorage(ABC):
    """
    Abstract base class cho Key-Value Storage.
    Dùng để lưu text chunks, mappings, và metadata.
    """
    
    def __init__(self, namespace: str, global_config: Dict[str, Any]):
        self.namespace = namespace
        self.global_config = global_config
    
    @abstractmethod
    async def all_keys(self) -> List[str]:
        """Get all keys in storage"""
        pass
    
    @abstractmethod
    async def get_by_id(self, id: str) -> Optional[Any]:
        """Get value by key"""
        pass
    
    @abstractmethod
    async def get_by_ids(
        self, 
        ids: List[str], 
        fields: Optional[List[str]] = None
    ) -> List[Optional[Any]]:
        """Get multiple values by keys"""
        pass
    
    @abstractmethod
    async def filter_keys(self, filter_func: callable) -> List[str]:
        """Filter keys by function"""
        pass
    
    @abstractmethod
    async def upsert(self, data: Dict[str, Any]) -> None:
        """Insert or update key-value pairs"""
        pass
    
    @abstractmethod
    async def delete(self, ids: List[str]) -> None:
        """Delete keys"""
        pass
    
    @abstractmethod
    async def drop(self) -> None:
        """Drop entire storage"""
        pass
    
    @abstractmethod
    def index_done_callback(self) -> None:
        """Callback after indexing complete"""
        pass


class BaseKVStorage(KVStorage):
    """
    Simple in-memory implementation của KVStorage.
    Có thể extend để support file-based hoặc database-backed storage.
    """
    
    def __init__(self, namespace: str, global_config: Dict[str, Any]):
        super().__init__(namespace, global_config)
        self._data: Dict[str, Any] = {}
    
    async def all_keys(self) -> List[str]:
        return list(self._data.keys())
    
    async def get_by_id(self, id: str) -> Optional[Any]:
        return self._data.get(id)
    
    async def get_by_ids(
        self, 
        ids: List[str], 
        fields: Optional[List[str]] = None
    ) -> List[Optional[Any]]:
        results = []
        for id in ids:
            value = self._data.get(id)
            if fields and value and isinstance(value, dict):
                value = {k: v for k, v in value.items() if k in fields}
            results.append(value)
        return results
    
    async def filter_keys(self, filter_func: callable) -> List[str]:
        return [k for k in self._data.keys() if filter_func(k)]
    
    async def upsert(self, data: Dict[str, Any]) -> None:
        self._data.update(data)
    
    async def delete(self, ids: List[str]) -> None:
        for id in ids:
            self._data.pop(id, None)
    
    async def drop(self) -> None:
        self._data.clear()
    
    def index_done_callback(self) -> None:
        logger.info(f"Indexing done for namespace: {self.namespace}")


def compute_mdhash_id(content: str, prefix: str = "") -> str:
    """
    Generate MD5 hash ID for content.
    
    Args:
        content: Content to hash
        prefix: Prefix for ID (e.g., "ent-", "rel-", "chunk-")
    
    Returns:
        Hash ID string
    """
    import hashlib
    hash_value = hashlib.md5(content.encode()).hexdigest()
    return f"{prefix}{hash_value[:12]}"
