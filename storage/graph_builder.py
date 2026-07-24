"""
Graph Builder cho Legal Knowledge Graph
=======================================
Xây dựng Knowledge Graph từ entities và relationships đã trích xuất.
Hỗ trợ NetworkX (development) và Neo4j (production).
"""

import json
import logging
import asyncio
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Dict, Any, Optional, Union
from collections import defaultdict, Counter
import hashlib

import networkx as nx

from config.settings import Settings, get_settings
from extractors.entity_extractor import ExtractedEntity, ExtractedRelationship, ExtractionResult
from extractors.reference_extractor import LegalReference
from storage.summarization import LLMSummarizer, SummarizerConfig
from storage.vector_storage import NanoVecStorage
from storage.keyed_lock import get_keyed_lock

logger = logging.getLogger(__name__)


@dataclass
class GraphNode:
    """Cấu trúc dữ liệu cho Node trong Graph"""
    node_id: str
    name: str
    node_type: str  # Entity type hoặc "DIEU_LUAT", "VAN_BAN", "CHUONG"
    properties: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "node_id": self.node_id,
            "name": self.name,
            "node_type": self.node_type,
            **self.properties,
        }


@dataclass
class GraphEdge:
    """Cấu trúc dữ liệu cho Edge trong Graph"""
    source_id: str
    target_id: str
    edge_type: str
    properties: Dict[str, Any] = field(default_factory=dict)
    weight: float = 1.0
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "source_id": self.source_id,
            "target_id": self.target_id,
            "edge_type": self.edge_type,
            "weight": self.weight,
            **self.properties,
        }


class GraphBuilder(ABC):
    """Abstract base class for Graph Builders"""
    
    @abstractmethod
    def add_node(self, node: GraphNode) -> None:
        """Add a node to the graph"""
        pass
    
    @abstractmethod
    def add_edge(self, edge: GraphEdge) -> None:
        """Add an edge to the graph"""
        pass
    
    @abstractmethod
    def get_node(self, node_id: str) -> Optional[GraphNode]:
        """Get a node by ID"""
        pass
    
    @abstractmethod
    def get_statistics(self) -> Dict[str, Any]:
        """Get graph statistics"""
        pass
    
    @abstractmethod
    def save(self, path: Union[str, Path]) -> None:
        """Save graph to file"""
        pass
    
    @abstractmethod
    def load(self, path: Union[str, Path]) -> None:
        """Load graph from file"""
        pass


class NetworkXBuilder(GraphBuilder):
    """
    Graph Builder sử dụng NetworkX.
    Phù hợp cho development và testing.
    Có thể export sang GraphML để visualize bằng Gephi.
    """
    
    def __init__(
        self,
        settings: Optional[Settings] = None,
        summarizer: Optional[LLMSummarizer] = None,
        entity_vdb: Optional[NanoVecStorage] = None,
        relationship_vdb: Optional[NanoVecStorage] = None,
        enable_concurrent_safety: bool = True
    ):
        self.settings = settings or get_settings()
        self.graph = nx.DiGraph()  # Directed graph
        
        # Node và Edge tracking
        self._nodes: Dict[str, GraphNode] = {}
        self._edges: Dict[str, GraphEdge] = {}
        
        # Advanced features
        self.summarizer = summarizer
        self.entity_vdb = entity_vdb
        self.relationship_vdb = relationship_vdb
        self.enable_concurrent_safety = enable_concurrent_safety
        self.lock_namespace = "GraphDB"
        
        # Statistics
        self.stats = {
            "nodes_added": 0,
            "edges_added": 0,
            "nodes_merged": 0,
            "edges_merged": 0,
            "nodes_deduplicated": 0,
            "descriptions_summarized": 0,
            "edges_auto_created": 0,
        }
    
    def add_node(self, node: GraphNode) -> None:
        """Add or update a node with advanced merging"""
        # Use sync version - async causes issues with multiple event loops
        # Only use async if absolutely needed (when entity_vdb is enabled)
        if self.entity_vdb:
            # Use simple synchronous event loop handling
            loop = asyncio.new_event_loop()
            try:
                loop.run_until_complete(self._add_node_async(node))
            finally:
                loop.close()
        else:
            # Use sync version with optional summarization
            self._add_node_with_summarization(node)
    
    def _add_node_with_summarization(self, node: GraphNode) -> None:
        """Sync add with optional LLM summarization for descriptions"""
        if node.node_id in self._nodes:
            existing = self._nodes[node.node_id]
            merged_props = {**existing.properties, **node.properties}
            
            # Collect all descriptions
            existing_descs = existing.properties.get("descriptions", [])
            if "description" in existing.properties:
                existing_descs.append(existing.properties["description"])
            
            new_desc = node.properties.get("description", "")
            
            # Deduplicate
            unique_descs = {}
            for desc in existing_descs:
                if desc and desc.strip():
                    desc_lower = desc.lower().strip()
                    if desc_lower not in unique_descs:
                        unique_descs[desc_lower] = desc
            
            if new_desc and new_desc.strip():
                desc_lower = new_desc.lower().strip()
                if desc_lower not in unique_descs:
                    unique_descs[desc_lower] = new_desc
            
            all_descriptions = list(unique_descs.values())
            
            # Summarize if needed and summarizer available
            if len(all_descriptions) >= 3 and self.summarizer:
                # Run summarization in sync mode
                loop = asyncio.new_event_loop()
                try:
                    merged_description, llm_used = loop.run_until_complete(
                        self.summarizer.summarize_entity_descriptions(
                            node.node_id, all_descriptions
                        )
                    )
                    if llm_used:
                        self.stats["descriptions_summarized"] += 1
                finally:
                    loop.close()
            elif all_descriptions:
                merged_description = "\n".join(all_descriptions)
            else:
                merged_description = ""
            
            merged_props["description"] = merged_description
            merged_props["descriptions"] = all_descriptions
            merged_props["n_merged"] = merged_props.get("n_merged", 1) + 1
            
            existing.properties = merged_props
            self.graph.nodes[node.node_id].update(merged_props)
            self.stats["nodes_merged"] += 1
        else:
            node.properties["descriptions"] = [node.properties.get("description", "")]
            node.properties["n_merged"] = 1
            
            self._nodes[node.node_id] = node
            self.graph.add_node(node.node_id, **node.to_dict())
            self.stats["nodes_added"] += 1
    
    def _add_node_sync(self, node: GraphNode) -> None:
        """Simple synchronous add (legacy)"""
        if node.node_id in self._nodes:
            existing = self._nodes[node.node_id]
            merged_props = {**existing.properties, **node.properties}
            
            if "description" in existing.properties and "description" in node.properties:
                existing_desc = existing.properties.get("description", "")
                new_desc = node.properties.get("description", "")
                if new_desc and new_desc not in existing_desc:
                    merged_props["description"] = f"{existing_desc}\n{new_desc}".strip()
            
            existing.properties = merged_props
            self.graph.nodes[node.node_id].update(merged_props)
            self.stats["nodes_merged"] += 1
        else:
            self._nodes[node.node_id] = node
            self.graph.add_node(node.node_id, **node.to_dict())
            self.stats["nodes_added"] += 1
    
    async def _add_node_async(self, node: GraphNode) -> None:
        """Advanced async add with all features"""
        # Concurrent safety
        if self.enable_concurrent_safety:
            async with get_keyed_lock([node.node_id], namespace=self.lock_namespace):
                await self._add_node_impl(node)
        else:
            await self._add_node_impl(node)
    
    async def _add_node_impl(self, node: GraphNode) -> None:
        """Core implementation with 7 critical features"""
        if node.node_id in self._nodes:
            # === MERGE EXISTING NODE ===
            existing = self._nodes[node.node_id]
            
            # 1. ENTITY TYPE VOTING
            entity_types = [existing.node_type, node.node_type]
            if "entity_types" in existing.properties:
                entity_types.extend(existing.properties["entity_types"])
            type_counts = Counter(entity_types)
            merged_type = type_counts.most_common(1)[0][0]
            existing.node_type = merged_type
            
            # 2. DESCRIPTION DEDUPLICATION
            existing_descs = existing.properties.get("descriptions", [])
            if "description" in existing.properties:
                existing_descs.append(existing.properties["description"])
            
            new_desc = node.properties.get("description", "")
            
            # Deduplicate by content
            unique_descs = {}
            for desc in existing_descs:
                if desc and desc.strip():
                    desc_lower = desc.lower().strip()
                    if desc_lower not in unique_descs:
                        unique_descs[desc_lower] = desc
            
            if new_desc and new_desc.strip():
                desc_lower = new_desc.lower().strip()
                if desc_lower not in unique_descs:
                    unique_descs[desc_lower] = new_desc
                else:
                    self.stats["nodes_deduplicated"] += 1
            
            all_descriptions = list(unique_descs.values())
            
            # 3. LLM-BASED SUMMARIZATION
            if len(all_descriptions) > 1 and self.summarizer:
                merged_description, llm_used = await self.summarizer.summarize_entity_descriptions(
                    node.node_id,
                    all_descriptions
                )
                if llm_used:
                    self.stats["descriptions_summarized"] += 1
            elif all_descriptions:
                merged_description = "\n".join(all_descriptions)
            else:
                merged_description = ""
            
            # 4. SOURCE TRACKING
            sources = set(existing.properties.get("sources", []))
            if "source_article" in node.properties:
                sources.add(node.properties["source_article"])
            
            # Update properties
            merged_props = {**existing.properties, **node.properties}
            merged_props["description"] = merged_description
            merged_props["descriptions"] = all_descriptions  # Keep original
            merged_props["sources"] = list(sources)[:10]  # Limit to 10
            merged_props["entity_types"] = list(type_counts.keys())
            merged_props["n_merged"] = merged_props.get("n_merged", 1) + 1
            
            existing.properties = merged_props
            self.graph.nodes[node.node_id].update(merged_props)
            self.stats["nodes_merged"] += 1
            
            # 5. VECTOR DB INTEGRATION
            if self.entity_vdb:
                await self._update_entity_vector_db(node.node_id, existing)
        
        else:
            # === ADD NEW NODE ===
            node.properties["descriptions"] = [node.properties.get("description", "")]
            node.properties["entity_types"] = [node.node_type]
            node.properties["n_merged"] = 1
            
            self._nodes[node.node_id] = node
            self.graph.add_node(node.node_id, **node.to_dict())
            self.stats["nodes_added"] += 1
            
            # VECTOR DB INTEGRATION
            if self.entity_vdb:
                await self._update_entity_vector_db(node.node_id, node)
    
    def add_edge(self, edge: GraphEdge) -> None:
        """Add or update an edge with advanced merging"""
        # Use sync version - async causes issues with multiple event loops
        # Only use async if absolutely needed (when relationship_vdb is enabled)
        if self.relationship_vdb:
            # Use simple synchronous event loop handling
            loop = asyncio.new_event_loop()
            try:
                loop.run_until_complete(self._add_edge_async(edge))
            finally:
                loop.close()
        else:
            # Use sync version with optional summarization
            self._add_edge_with_summarization(edge)
    
    def _add_edge_with_summarization(self, edge: GraphEdge) -> None:
        """Sync add with optional LLM summarization and auto-creation"""
        edge_key = f"{edge.source_id}_{edge.target_id}_{edge.edge_type}"
        
        # Auto-create missing entities
        for entity_id in [edge.source_id, edge.target_id]:
            if entity_id not in self._nodes:
                detected_type = self._detect_entity_type_from_id(entity_id)
                placeholder = GraphNode(
                    node_id=entity_id,
                    name=entity_id,
                    node_type=detected_type,
                    properties={
                        "description": "",
                        "auto_created": True,
                        "created_from_edge": edge_key,
                    }
                )
                self._nodes[entity_id] = placeholder
                self.graph.add_node(entity_id, **placeholder.to_dict())
                self.stats["edges_auto_created"] += 1
                logger.warning(f"Auto-created missing entity: {entity_id} for edge {edge_key}")
        
        if edge_key in self._edges:
            existing = self._edges[edge_key]
            
            # Keyword aggregation
            existing_keywords = set(
                k.strip() for k in existing.properties.get("keywords", "").split(",")
                if k.strip()
            )
            new_keywords = set(
                k.strip() for k in edge.properties.get("keywords", "").split(",")
                if k.strip()
            )
            merged_keywords = ", ".join(sorted(list(existing_keywords | new_keywords))[:20])
            
            # Collect descriptions
            existing_descs = existing.properties.get("descriptions", [])
            if "description" in existing.properties:
                existing_descs.append(existing.properties["description"])
            
            new_desc = edge.properties.get("description", "")
            
            # Deduplicate
            unique_descs = {}
            for desc in existing_descs:
                if desc and desc.strip():
                    desc_lower = desc.lower().strip()
                    if desc_lower not in unique_descs:
                        unique_descs[desc_lower] = desc
            
            if new_desc and new_desc.strip():
                desc_lower = new_desc.lower().strip()
                if desc_lower not in unique_descs:
                    unique_descs[desc_lower] = new_desc
            
            all_descriptions = list(unique_descs.values())
            
            # Summarize if needed
            if len(all_descriptions) >= 3 and self.summarizer:
                loop = asyncio.new_event_loop()
                try:
                    merged_description, llm_used = loop.run_until_complete(
                        self.summarizer.summarize_relationship_descriptions(
                            edge.source_id, edge.target_id, all_descriptions
                        )
                    )
                    if llm_used:
                        self.stats["descriptions_summarized"] += 1
                finally:
                    loop.close()
            elif all_descriptions:
                merged_description = "\n".join(all_descriptions)
            else:
                merged_description = ""
            
            # Update
            total_weight = existing.weight + edge.weight
            merged_props = {**existing.properties, **edge.properties}
            merged_props["keywords"] = merged_keywords
            merged_props["description"] = merged_description
            merged_props["descriptions"] = all_descriptions
            merged_props["n_merged"] = merged_props.get("n_merged", 1) + 1
            
            existing.weight = total_weight
            existing.properties = merged_props
            
            self.graph[edge.source_id][edge.target_id].update({
                **merged_props,
                "weight": total_weight
            })
            
            self.stats["edges_merged"] += 1
        else:
            edge.properties["descriptions"] = [edge.properties.get("description", "")]
            edge.properties["n_merged"] = 1
            
            self._edges[edge_key] = edge
            self.graph.add_edge(edge.source_id, edge.target_id, **edge.to_dict())
            self.stats["edges_added"] += 1
    
    def _add_edge_sync(self, edge: GraphEdge) -> None:
        """Simple synchronous add (legacy)"""
        edge_key = f"{edge.source_id}_{edge.target_id}_{edge.edge_type}"
        
        if edge_key in self._edges:
            existing = self._edges[edge_key]
            existing.weight += edge.weight
            self.graph[edge.source_id][edge.target_id]["weight"] = existing.weight
            self.stats["edges_merged"] += 1
        else:
            self._edges[edge_key] = edge
            self.graph.add_edge(edge.source_id, edge.target_id, **edge.to_dict())
            self.stats["edges_added"] += 1
    
    async def _add_edge_async(self, edge: GraphEdge) -> None:
        """Advanced async add with all features"""
        # Concurrent safety - lock both endpoints
        if self.enable_concurrent_safety:
            lock_keys = sorted([edge.source_id, edge.target_id])
            async with get_keyed_lock(lock_keys, namespace=self.lock_namespace):
                await self._add_edge_impl(edge)
        else:
            await self._add_edge_impl(edge)
    
    async def _add_edge_impl(self, edge: GraphEdge) -> None:
        """Core implementation with 7 critical features"""
        edge_key = f"{edge.source_id}_{edge.target_id}_{edge.edge_type}"
        
        # 6. MISSING ENTITY AUTO-CREATION
        for entity_id in [edge.source_id, edge.target_id]:
            if entity_id not in self._nodes:
                # Detect type from ID pattern
                detected_type = self._detect_entity_type_from_id(entity_id)
                # Create placeholder node
                placeholder = GraphNode(
                    node_id=entity_id,
                    name=entity_id,
                    node_type=detected_type,
                    properties={
                        "description": "",
                        "auto_created": True,
                        "created_from_edge": edge_key,
                    }
                )
                self._nodes[entity_id] = placeholder
                self.graph.add_node(entity_id, **placeholder.to_dict())
                self.stats["edges_auto_created"] += 1
                logger.warning(
                    f"Auto-created missing entity: {entity_id} for edge {edge_key}"
                )
        
        if edge_key in self._edges:
            # === MERGE EXISTING EDGE ===
            existing = self._edges[edge_key]
            
            # 4. KEYWORD AGGREGATION
            existing_keywords = set(
                k.strip() for k in existing.properties.get("keywords", "").split(",")
                if k.strip()
            )
            new_keywords = set(
                k.strip() for k in edge.properties.get("keywords", "").split(",")
                if k.strip()
            )
            all_keywords = existing_keywords | new_keywords
            merged_keywords = ", ".join(sorted(list(all_keywords))[:20])  # Max 20
            
            # DESCRIPTION DEDUPLICATION & SUMMARIZATION
            existing_descs = existing.properties.get("descriptions", [])
            if "description" in existing.properties:
                existing_descs.append(existing.properties["description"])
            
            new_desc = edge.properties.get("description", "")
            
            # Deduplicate
            unique_descs = {}
            for desc in existing_descs:
                if desc and desc.strip():
                    desc_lower = desc.lower().strip()
                    if desc_lower not in unique_descs:
                        unique_descs[desc_lower] = desc
            
            if new_desc and new_desc.strip():
                desc_lower = new_desc.lower().strip()
                if desc_lower not in unique_descs:
                    unique_descs[desc_lower] = new_desc
            
            all_descriptions = list(unique_descs.values())
            
            # 2. LLM SUMMARIZATION for relationships
            if len(all_descriptions) > 1 and self.summarizer:
                merged_description, llm_used = await self.summarizer.summarize_relationship_descriptions(
                    edge.source_id,
                    edge.target_id,
                    all_descriptions
                )
                if llm_used:
                    self.stats["descriptions_summarized"] += 1
            elif all_descriptions:
                merged_description = "\n".join(all_descriptions)
            else:
                merged_description = ""
            
            # Weight accumulation
            total_weight = existing.weight + edge.weight
            
            # Update properties
            merged_props = {**existing.properties, **edge.properties}
            merged_props["keywords"] = merged_keywords
            merged_props["description"] = merged_description
            merged_props["descriptions"] = all_descriptions
            merged_props["n_merged"] = merged_props.get("n_merged", 1) + 1
            
            existing.weight = total_weight
            existing.properties = merged_props
            
            # Update graph
            self.graph[edge.source_id][edge.target_id].update({
                **merged_props,
                "weight": total_weight
            })
            
            self.stats["edges_merged"] += 1
            
            # 7. VECTOR DB INTEGRATION
            if self.relationship_vdb:
                await self._update_relationship_vector_db(edge_key, existing)
        
        else:
            # === ADD NEW EDGE ===
            edge.properties["descriptions"] = [edge.properties.get("description", "")]
            edge.properties["n_merged"] = 1
            
            self._edges[edge_key] = edge
            self.graph.add_edge(edge.source_id, edge.target_id, **edge.to_dict())
            self.stats["edges_added"] += 1
            
            # VECTOR DB INTEGRATION
            if self.relationship_vdb:
                await self._update_relationship_vector_db(edge_key, edge)
    
    async def _update_entity_vector_db(self, entity_id: str, node: GraphNode) -> None:
        """Update entity in vector database"""
        try:
            content = f"{node.name}\n{node.node_type}\n{node.properties.get('description', '')}"
            
            entity_data = {
                entity_id: {
                    "content": content,
                    "entity_name": node.name,
                    "entity_type": node.node_type,
                    "description": node.properties.get("description", ""),
                }
            }
            
            await self.entity_vdb.upsert(entity_data)
            logger.debug(f"Updated entity vector DB: {entity_id}")
        except Exception as e:
            logger.error(f"Error updating entity vector DB for {entity_id}: {e}")
    
    async def _update_relationship_vector_db(self, edge_key: str, edge: GraphEdge) -> None:
        """Update relationship in vector database"""
        try:
            keywords = edge.properties.get("keywords", "")
            description = edge.properties.get("description", "")
            content = f"{edge.source_id}\t{edge.target_id}\n{keywords}\n{description}"
            
            rel_data = {
                edge_key: {
                    "content": content,
                    "src_id": edge.source_id,
                    "tgt_id": edge.target_id,
                    "edge_type": edge.edge_type,
                    "keywords": keywords,
                    "weight": edge.weight,
                }
            }
            
            await self.relationship_vdb.upsert(rel_data)
            logger.debug(f"Updated relationship vector DB: {edge_key}")
        except Exception as e:
            logger.error(f"Error updating relationship vector DB for {edge_key}: {e}")
    
    def _detect_entity_type_from_id(self, entity_id: str) -> str:
        """Detect entity type from ID pattern"""
        entity_id_lower = entity_id.lower()
        
        # Check for article patterns
        if entity_id.startswith("DIEU_") or "_điều" in entity_id_lower or entity_id_lower.startswith("điều "):
            return "DIEU"
        if entity_id.startswith("CHUONG_") or "_chương" in entity_id_lower or entity_id_lower.startswith("chương "):
            return "CHUONG"
        if entity_id.startswith("LUAT_") or entity_id_lower.startswith("luật "):
            return "VAN_BAN_PHAP_LUAT"
        if entity_id.startswith("KHOAN_") or entity_id_lower.startswith("khoản "):
            return "KHOAN"
        if entity_id.startswith("DIEM_") or entity_id_lower.startswith("điểm "):
            return "DIEM"
        
        # Check for reference pattern "Điều X" or "điều X"
        import re
        if re.match(r'^[Đđ]iều\s+\d+', entity_id):
            return "DIEU"
        if re.match(r'^[Kk]hoản\s+\d+', entity_id):
            return "KHOAN" 
        if re.match(r'^[Cc]hương\s+', entity_id):
            return "CHUONG"
        
        return "CHU_THE"  # Default fallback
    
    def get_node(self, node_id: str) -> Optional[GraphNode]:
        """Get a node by ID"""
        return self._nodes.get(node_id)
    
    def get_statistics(self) -> Dict[str, Any]:
        """Get graph statistics"""
        return {
            "total_nodes": self.graph.number_of_nodes(),
            "total_edges": self.graph.number_of_edges(),
            "node_types": self._count_by_type("node"),
            "edge_types": self._count_by_type("edge"),
            **self.stats,
        }
    
    def _count_by_type(self, element_type: str) -> Dict[str, int]:
        """Count elements by type"""
        counts = defaultdict(int)
        
        if element_type == "node":
            for node_id, data in self.graph.nodes(data=True):
                node_type = data.get("node_type", "UNKNOWN")
                counts[node_type] += 1
        else:
            for _, _, data in self.graph.edges(data=True):
                edge_type = data.get("edge_type", "UNKNOWN")
                counts[edge_type] += 1
        
        return dict(counts)
    
    def save(self, path: Union[str, Path]) -> None:
        """Save graph to file(s)"""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        
        # Save as GraphML
        if self.settings.storage.export_graphml:
            graphml_path = path.with_suffix(".graphml")
            # Create a copy of graph with serializable attributes (GraphML doesn't support list)
            graphml_graph = self.graph.copy()
            for node_id in graphml_graph.nodes():
                for key, value in list(graphml_graph.nodes[node_id].items()):
                    if isinstance(value, list):
                        # Convert list to JSON string for GraphML
                        graphml_graph.nodes[node_id][key] = json.dumps(value, ensure_ascii=False)
                    elif isinstance(value, dict):
                        graphml_graph.nodes[node_id][key] = json.dumps(value, ensure_ascii=False)
            for u, v in graphml_graph.edges():
                for attr_key, value in list(graphml_graph.edges[u, v].items()):
                    if isinstance(value, list):
                        graphml_graph.edges[u, v][attr_key] = json.dumps(value, ensure_ascii=False)
                    elif isinstance(value, dict):
                        graphml_graph.edges[u, v][attr_key] = json.dumps(value, ensure_ascii=False)
            nx.write_graphml(graphml_graph, graphml_path)
            logger.info(f"Saved GraphML to {graphml_path}")
        
        # Save as JSON
        if self.settings.storage.export_json:
            json_path = path.with_suffix(".json")
            data = {
                "nodes": [self._nodes[n].to_dict() for n in self._nodes],
                "edges": [self._edges[e].to_dict() for e in self._edges],
                "statistics": self.get_statistics(),
            }
            with open(json_path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            logger.info(f"Saved JSON to {json_path}")
    
    def load(self, path: Union[str, Path]) -> None:
        """Load graph from file"""
        path = Path(path)
        
        if path.suffix == ".graphml":
            self.graph = nx.read_graphml(path)
            # Reconstruct _nodes and _edges from graph
            for node_id, data in self.graph.nodes(data=True):
                self._nodes[node_id] = GraphNode(
                    node_id=node_id,
                    name=data.get("name", node_id),
                    node_type=data.get("node_type", "UNKNOWN"),
                    properties=dict(data),
                )
        elif path.suffix == ".json":
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            
            for node_data in data.get("nodes", []):
                node = GraphNode(**node_data)
                self.add_node(node)
            
            for edge_data in data.get("edges", []):
                edge = GraphEdge(**edge_data)
                self.add_edge(edge)
        
        logger.info(f"Loaded graph from {path}")
    
    def visualize(
        self,
        output_path: Optional[str] = None,
        layout: str = "spring",
        figsize: tuple = (20, 20)
    ) -> None:
        """
        Visualize graph using matplotlib.
        
        Args:
            output_path: Path to save image (if None, display interactively)
            layout: Layout algorithm ('spring', 'kamada_kawai', 'circular', 'random')
            figsize: Figure size
        """
        try:
            import matplotlib.pyplot as plt
        except ImportError:
            logger.warning("matplotlib not installed. Cannot visualize.")
            return
        
        plt.figure(figsize=figsize)
        
        # Choose layout
        if layout == "spring":
            pos = nx.spring_layout(self.graph, k=2, iterations=50)
        elif layout == "kamada_kawai":
            pos = nx.kamada_kawai_layout(self.graph)
        elif layout == "circular":
            pos = nx.circular_layout(self.graph)
        else:
            pos = nx.random_layout(self.graph)
        
        # Color nodes by type
        node_colors = []
        color_map = {
            "VAN_BAN_GOC": "#FF6B6B",  # Main source documents
            "VAN_BAN_QUY_PHAM": "#FF8E8E",  # Referenced documents
            "DIEU_LUAT": "#4ECDC4",
            "CHUONG": "#45B7D1",
            "CA_NHAN": "#96CEB4",
            "TO_CHUC": "#FFEAA7",
            "CO_QUAN_NHA_NUOC": "#DDA0DD",
            "HANH_VI_VI_PHAM": "#FF7675",
            "HINH_PHAT": "#E17055",
        }
        
        for node_id in self.graph.nodes():
            node_type = self.graph.nodes[node_id].get("node_type", "UNKNOWN")
            node_colors.append(color_map.get(node_type, "#CCCCCC"))
        
        # Draw
        nx.draw(
            self.graph,
            pos,
            node_color=node_colors,
            with_labels=True,
            node_size=100,
            font_size=6,
            font_weight="bold",
            arrows=True,
            edge_color="#888888",
            width=0.5,
        )
        
        plt.title("Legal Knowledge Graph", fontsize=16)
        
        if output_path:
            plt.savefig(output_path, dpi=300, bbox_inches="tight")
            logger.info(f"Saved visualization to {output_path}")
        else:
            plt.show()
        
        plt.close()
    
    def export_for_pyvis(self) -> Dict[str, Any]:
        """Export graph data for PyVis interactive visualization"""
        nodes = []
        edges = []
        
        for node_id, data in self.graph.nodes(data=True):
            nodes.append({
                "id": node_id,
                "label": data.get("name", node_id)[:30],
                "title": data.get("description", "")[:200],
                "group": data.get("node_type", "UNKNOWN"),
            })
        
        for source, target, data in self.graph.edges(data=True):
            edges.append({
                "from": source,
                "to": target,
                "label": data.get("edge_type", ""),
                "title": data.get("description", ""),
                "value": data.get("weight", 1),
            })
        
        return {"nodes": nodes, "edges": edges}


class Neo4jBuilder(GraphBuilder):
    """
    Graph Builder sử dụng Neo4j.
    Phù hợp cho production với query phức tạp.
    """
    
    def __init__(self, settings: Optional[Settings] = None):
        self.settings = settings or get_settings()
        self._driver = None
        self._nodes: Dict[str, GraphNode] = {}
        self._edges: Dict[str, GraphEdge] = {}
        self.stats = {
            "nodes_added": 0,
            "edges_added": 0,
        }
    
    def connect(self) -> None:
        """Connect to Neo4j database"""
        try:
            from neo4j import GraphDatabase
        except ImportError:
            raise ImportError("neo4j package required. Install with: pip install neo4j")
        
        self._driver = GraphDatabase.driver(
            self.settings.neo4j.uri,
            auth=(self.settings.neo4j.username, self.settings.neo4j.password),
            max_connection_pool_size=self.settings.neo4j.max_connection_pool_size,
        )
        
        # Test connection
        self._driver.verify_connectivity()
        logger.info(f"Connected to Neo4j at {self.settings.neo4j.uri}")
    
    def close(self) -> None:
        """Close Neo4j connection"""
        if self._driver:
            self._driver.close()
            logger.info("Closed Neo4j connection")
    
    def add_node(self, node: GraphNode) -> None:
        """Add a node to Neo4j"""
        if not self._driver:
            self.connect()
        
        query = """
        MERGE (n:Entity {node_id: $node_id})
        SET n += $properties
        SET n.name = $name
        SET n.node_type = $node_type
        RETURN n
        """
        
        with self._driver.session(database=self.settings.neo4j.database) as session:
            session.run(
                query,
                node_id=node.node_id,
                name=node.name,
                node_type=node.node_type,
                properties=node.properties,
            )
        
        self._nodes[node.node_id] = node
        self.stats["nodes_added"] += 1
    
    def add_edge(self, edge: GraphEdge) -> None:
        """Add an edge to Neo4j"""
        if not self._driver:
            self.connect()
        
        # Create dynamic relationship type
        query = f"""
        MATCH (a:Entity {{node_id: $source_id}})
        MATCH (b:Entity {{node_id: $target_id}})
        MERGE (a)-[r:{edge.edge_type}]->(b)
        SET r += $properties
        SET r.weight = COALESCE(r.weight, 0) + $weight
        RETURN r
        """
        
        with self._driver.session(database=self.settings.neo4j.database) as session:
            session.run(
                query,
                source_id=edge.source_id,
                target_id=edge.target_id,
                properties=edge.properties,
                weight=edge.weight,
            )
        
        edge_key = f"{edge.source_id}_{edge.target_id}_{edge.edge_type}"
        self._edges[edge_key] = edge
        self.stats["edges_added"] += 1
    
    def get_node(self, node_id: str) -> Optional[GraphNode]:
        """Get a node from Neo4j"""
        if not self._driver:
            self.connect()
        
        query = """
        MATCH (n:Entity {node_id: $node_id})
        RETURN n
        """
        
        with self._driver.session(database=self.settings.neo4j.database) as session:
            result = session.run(query, node_id=node_id)
            record = result.single()
            
            if record:
                node_data = dict(record["n"])
                return GraphNode(
                    node_id=node_data.get("node_id"),
                    name=node_data.get("name"),
                    node_type=node_data.get("node_type"),
                    properties=node_data,
                )
        
        return None
    
    def get_statistics(self) -> Dict[str, Any]:
        """Get Neo4j statistics"""
        if not self._driver:
            self.connect()
        
        stats = {**self.stats}
        
        with self._driver.session(database=self.settings.neo4j.database) as session:
            # Count nodes
            result = session.run("MATCH (n:Entity) RETURN count(n) as count")
            stats["total_nodes"] = result.single()["count"]
            
            # Count edges
            result = session.run("MATCH ()-[r]->() RETURN count(r) as count")
            stats["total_edges"] = result.single()["count"]
            
            # Count by node type
            result = session.run("""
                MATCH (n:Entity)
                RETURN n.node_type as type, count(*) as count
            """)
            stats["node_types"] = {r["type"]: r["count"] for r in result}
        
        return stats
    
    def save(self, path: Union[str, Path]) -> None:
        """Export graph to file (JSON format)"""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        
        if not self._driver:
            self.connect()
        
        # Export nodes and edges
        nodes = []
        edges = []
        
        with self._driver.session(database=self.settings.neo4j.database) as session:
            # Get all nodes
            result = session.run("MATCH (n:Entity) RETURN n")
            for record in result:
                nodes.append(dict(record["n"]))
            
            # Get all edges
            result = session.run("MATCH (a)-[r]->(b) RETURN a.node_id as source, b.node_id as target, type(r) as type, properties(r) as props")
            for record in result:
                edges.append({
                    "source_id": record["source"],
                    "target_id": record["target"],
                    "edge_type": record["type"],
                    "properties": record["props"],
                })
        
        data = {
            "nodes": nodes,
            "edges": edges,
            "statistics": self.get_statistics(),
        }
        
        json_path = path.with_suffix(".json")
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        
        logger.info(f"Exported Neo4j graph to {json_path}")
    
    def load(self, path: Union[str, Path]) -> None:
        """Load graph from JSON file"""
        path = Path(path)
        
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        
        for node_data in data.get("nodes", []):
            node = GraphNode(
                node_id=node_data.get("node_id"),
                name=node_data.get("name"),
                node_type=node_data.get("node_type"),
                properties=node_data,
            )
            self.add_node(node)
        
        for edge_data in data.get("edges", []):
            edge = GraphEdge(
                source_id=edge_data.get("source_id"),
                target_id=edge_data.get("target_id"),
                edge_type=edge_data.get("edge_type"),
                properties=edge_data.get("properties", {}),
                weight=edge_data.get("weight", 1.0),
            )
            self.add_edge(edge)
        
        logger.info(f"Loaded graph from {path}")
    
    def clear_database(self) -> None:
        """Clear all data in database"""
        if not self._driver:
            self.connect()
        
        with self._driver.session(database=self.settings.neo4j.database) as session:
            session.run("MATCH (n) DETACH DELETE n")
        
        logger.warning("Cleared all data from Neo4j database")


class LegalKnowledgeGraphBuilder:
    """
    High-level builder for Legal Knowledge Graph.
    Combines entity extraction results with document structure.
    """
    
    def __init__(
        self,
        backend: str = "networkx",
        settings: Optional[Settings] = None,
        summarizer: Optional[LLMSummarizer] = None
    ):
        self.settings = settings or get_settings()
        self.summarizer = summarizer
        
        # Choose backend
        if backend == "networkx":
            self.builder = NetworkXBuilder(
                settings=settings,
                summarizer=summarizer
            )
        elif backend == "neo4j":
            self.builder = Neo4jBuilder(settings)
        else:
            raise ValueError(f"Unknown backend: {backend}")
        
        self.backend = backend
    
    def _generate_node_id(self, name: str, node_type: str) -> str:
        """Generate unique node ID"""
        return hashlib.md5(f"{name}_{node_type}".encode()).hexdigest()[:12]
    
    def _lookup_entity_type(self, entity_name: str) -> str:
        """
        Lookup entity type by name from existing nodes.
        
        Args:
            entity_name: Entity name to lookup
            
        Returns:
            Entity type if found, else "CHU_THE" as fallback (generic subject type)
        """
        # Search through all existing nodes
        for node in self.builder._nodes.values():
            if node.name == entity_name:
                return node.node_type
        
        # Fallback to CHU_THE (generic subject) - better than "ENTITY" which is not a valid type
        # CHU_THE is a catch-all for persons/organizations not yet categorized
        logger.debug(f"Entity type not found for '{entity_name}', using CHU_THE as fallback")
        return "CHU_THE"
    
    def add_law_document(self, law_document: Dict[str, Any]) -> None:
        """
        Add document structure to graph (VĂN BẢN -> CHƯƠNG -> ĐIỀU).
        
        Args:
            law_document: Parsed law document
        """
        metadata = law_document.get("law_metadata", {})
        law_name = metadata.get("law_name", "Unknown")
        law_type = metadata.get("law_type", "Unknown")
        
        # Add law document node
        law_node_id = self._generate_node_id(law_name, "VAN_BAN")
        self.builder.add_node(GraphNode(
            node_id=law_node_id,
            name=law_name,
            node_type="VAN_BAN_GOC",  # Main source document
            properties={
                "law_type": law_type,
                "law_number": metadata.get("law_number", ""),
                "effective_date": metadata.get("effective_date", ""),
                "issuer": metadata.get("issuer", ""),
                "is_main_document": True,
            }
        ))
        
        # Add chapters and articles
        for chapter in law_document.get("chapters", []):
            chapter_name = chapter.get("chapter_name", "")
            chapter_number = chapter.get("chapter_number", "")
            chapter_id_raw = chapter.get("chapter_id", "")
            
            # Use chapter_number for unique ID (chapter_name may be placeholder ".")
            chapter_display_name = chapter_name if chapter_name and chapter_name != "." else chapter_number
            chapter_unique_key = f"{law_name}_{chapter_number or chapter_id_raw}"
            
            chapter_id = self._generate_node_id(chapter_unique_key, "CHUONG")
            
            # Add chapter node
            self.builder.add_node(GraphNode(
                node_id=chapter_id,
                name=chapter_display_name,
                node_type="CHUONG",
                properties={
                    "chapter_number": chapter_number,
                    "chapter_name": chapter_name if chapter_name != "." else "",
                    "law_name": law_name,
                }
            ))
            
            # Link law -> chapter
            self.builder.add_edge(GraphEdge(
                source_id=law_node_id,
                target_id=chapter_id,
                edge_type="CHUA_CHUONG",
            ))
            
            # Add articles
            for article in chapter.get("articles", []):
                article_number = article.get("article_number", "")
                article_id = self._generate_node_id(
                    f"{law_name}_{article_number}",
                    "DIEU"
                )
                
                # Add article node
                self.builder.add_node(GraphNode(
                    node_id=article_id,
                    name=f"{article_number}: {article.get('article_title', '')}",
                    node_type="DIEU_KHOAN",
                    properties={
                        "article_number": article_number,
                        "article_title": article.get("article_title", ""),
                        "content": article.get("full_content", "")[:500],  # Truncate
                        "law_name": law_name,
                        "chapter_number": chapter_number,
                        "chapter_name": chapter_name if chapter_name != "." else "",
                    }
                ))
                
                # Link chapter -> article
                self.builder.add_edge(GraphEdge(
                    source_id=chapter_id,
                    target_id=article_id,
                    edge_type="CHUA_DIEU",
                ))
    
    def add_extraction_results(
        self,
        results: List[ExtractionResult],
        law_name: str
    ) -> None:
        """
        Add extracted entities and relationships to graph.
        
        Args:
            results: List of ExtractionResult from EntityExtractor
            law_name: Name of the law document
        """
        for result in results:
            if result.error:
                continue
            
            # Get article node ID
            article_node_id = self._generate_node_id(
                f"{law_name}_{result.article_number}",
                "DIEU"
            )
            
            # Add entities
            for entity in result.entities:
                entity_node_id = self._generate_node_id(
                    entity.name,
                    entity.entity_type
                )
                
                self.builder.add_node(GraphNode(
                    node_id=entity_node_id,
                    name=entity.name,
                    node_type=entity.entity_type,
                    properties={
                        "description": entity.description,
                        "source_article": entity.source_article,
                        "source_law": entity.source_law,
                        "sources": [entity.source_article],
                    }
                ))
                
                # Link article -> entity
                self.builder.add_edge(GraphEdge(
                    source_id=article_node_id,
                    target_id=entity_node_id,
                    edge_type=f"CO_{entity.entity_type}",
                    properties={
                        "source_article": result.article_number,
                    }
                ))
            
            # Add relationships between entities
            for rel in result.relationships:
                source_node_id = self._generate_node_id(
                    rel.source_entity,
                    self._find_entity_type(rel.source_entity, result.entities)
                )
                target_node_id = self._generate_node_id(
                    rel.target_entity,
                    self._find_entity_type(rel.target_entity, result.entities)
                )
                
                # Determine edge type from keywords
                edge_type = self._keywords_to_edge_type(rel.keywords)
                
                self.builder.add_edge(GraphEdge(
                    source_id=source_node_id,
                    target_id=target_node_id,
                    edge_type=edge_type,
                    weight=rel.weight,
                    properties={
                        "keywords": rel.keywords,
                        "description": rel.description,
                        "source_article": rel.source_article,
                    }
                ))
    
    def add_references(self, references: List[LegalReference]) -> None:
        """
        Add cross-references to graph.
        
        Args:
            references: List of LegalReference from ReferenceExtractor
        """
        for ref in references:
            # Get source article node ID
            source_node_id = self._generate_node_id(
                f"{ref.source_law}_{ref.source_article}",
                "DIEU"
            )
            
            # Get or create target node
            if ref.is_internal:
                target_node_id = self._generate_node_id(
                    f"{ref.source_law}_{ref.target_article}",
                    "DIEU"
                )
            else:
                # External reference - create placeholder node
                target_node_id = self._generate_node_id(
                    f"{ref.target_law}_{ref.target_article}",
                    "DIEU"
                )
                
                self.builder.add_node(GraphNode(
                    node_id=target_node_id,
                    name=f"{ref.target_article} ({ref.target_law})",
                    node_type="DIEU_KHOAN",
                    properties={
                        "article_number": ref.target_article,
                        "law_name": ref.target_law,
                        "is_external": True,
                    }
                ))
            
            # Add reference edge
            self.builder.add_edge(GraphEdge(
                source_id=source_node_id,
                target_id=target_node_id,
                edge_type=ref.reference_type.value,
                properties={
                    "context": ref.context[:200],
                    "raw_text": ref.raw_text,
                }
            ))
    
    def _find_entity_type(
        self,
        entity_name: str,
        entities: List[ExtractedEntity]
    ) -> str:
        """Find entity type by name"""
        for entity in entities:
            if entity.name == entity_name:
                return entity.entity_type
        return "UNKNOWN"
    
    def _keywords_to_edge_type(self, keywords: str) -> str:
        """Convert keywords to edge type"""
        keywords_lower = keywords.lower()
        
        mapping = {
            "thực hiện": "THUC_HIEN",
            "có quyền": "CO_QUYEN",
            "có nghĩa vụ": "CO_NGHIA_VU",
            "bị phạt": "VI_PHAM_BI_PHAT",
            "áp dụng": "AP_DUNG",
            "yêu cầu": "YEU_CAU_DIEU_KIEN",
            "trong thời hạn": "TRONG_THOI_HAN",
            "liên quan": "LIEN_QUAN_DEN",
        }
        
        for key, edge_type in mapping.items():
            if key in keywords_lower:
                return edge_type
        
        return "LIEN_QUAN"
    
    def get_statistics(self) -> Dict[str, Any]:
        """Get graph statistics"""
        return self.builder.get_statistics()
    
    def save(self, path: Union[str, Path]) -> None:
        """Save graph"""
        self.builder.save(path)
    
    def visualize(self, output_path: Optional[str] = None) -> None:
        """Visualize graph (NetworkX only)"""
        if isinstance(self.builder, NetworkXBuilder):
            self.builder.visualize(output_path)
        else:
            logger.warning("Visualization only available for NetworkX backend")
    
    # ============================================================
    # Wrapper methods for compatibility with main.py
    # ============================================================
    
    def add_legal_document(self, doc: Dict[str, Any]) -> None:
        """Alias for add_law_document for compatibility"""
        self.add_law_document(doc)
    
    def add_entity(
        self,
        name: str,
        entity_type: str,
        description: str = "",
        source_article: str = "",
        source_law: str = ""
    ) -> None:
        """Add a single entity to graph"""
        entity_node_id = self._generate_node_id(name, entity_type)
        self.builder.add_node(GraphNode(
            node_id=entity_node_id,
            name=name,
            node_type=entity_type,
            properties={
                "description": description,
                "source_article": source_article,
                "source_law": source_law,
            }
        ))
    
    def add_relationship(
        self,
        source: str,
        target: str,
        rel_type: str,
        description: str = "",
        source_article: str = "",
        source_law: str = "",
        source_type: str = "",
        target_type: str = ""
    ) -> None:
        """Add a single relationship to graph
        
        Args:
            source: Source entity name
            target: Target entity name
            rel_type: Relationship type/keywords
            description: Relationship description
            source_article: Source article ID
            source_law: Source law document ID
            source_type: Source entity type (optional, will lookup if empty)
            target_type: Target entity type (optional, will lookup if empty)
        """
        # Use provided type or lookup from existing nodes
        src_type = source_type if source_type else self._lookup_entity_type(source)
        tgt_type = target_type if target_type else self._lookup_entity_type(target)
        
        source_id = self._generate_node_id(source, src_type)
        target_id = self._generate_node_id(target, tgt_type)
        
        # Ensure source and target nodes exist with proper types
        # This prevents NetworkX from auto-creating nodes without properties
        if source_id not in self.builder._nodes:
            self.builder.add_node(GraphNode(
                node_id=source_id,
                name=source,
                node_type=src_type,
                properties={
                    "source_article": source_article,
                    "source_law": source_law,
                    "auto_created": True,  # Mark as auto-created for tracking
                }
            ))
        
        if target_id not in self.builder._nodes:
            self.builder.add_node(GraphNode(
                node_id=target_id,
                name=target,
                node_type=tgt_type,
                properties={
                    "source_article": source_article,
                    "source_law": source_law,
                    "auto_created": True,
                }
            ))
        
        edge_type = self._keywords_to_edge_type(rel_type)
        
        self.builder.add_edge(GraphEdge(
            source_id=source_id,
            target_id=target_id,
            edge_type=edge_type,
            properties={
                "keywords": rel_type,
                "description": description,
                "source_article": source_article,
                "source_law": source_law,
            }
        ))
    
    def add_reference(
        self,
        from_article: str,
        to_article: str,
        ref_type: str,
        context: str = ""
    ) -> None:
        """Add a cross-reference relationship"""
        # Normalize to_article to match from_article format
        # from_article format: DIEU_38/2013/QH13_Điều 1
        # Extract doc_number prefix from from_article
        normalized_to = to_article
        if "_" in from_article and not to_article.startswith(("DIEU_", "CHUONG_", "LUAT_")):
            # Extract prefix like "DIEU_38/2013/QH13"
            parts = from_article.split("_", 2)  # Split into max 3 parts
            if len(parts) >= 2:
                prefix = parts[1]  # e.g., "38/2013/QH13"
                # Normalize to_article: "Điều 2" -> "DIEU_38/2013/QH13_Điều 2"
                if to_article.lower().startswith("điều"):
                    normalized_to = f"DIEU_{prefix}_{to_article}"
                elif to_article.lower().startswith("khoản"):
                    normalized_to = f"KHOAN_{prefix}_{to_article}"
                elif to_article.lower().startswith("chương"):
                    normalized_to = f"CHUONG_{prefix}_{to_article}"
                    
        self.builder.add_edge(GraphEdge(
            source_id=from_article,
            target_id=normalized_to,
            edge_type=ref_type,
            properties={
                "context": context[:200] if context else "",
                "original_target": to_article,  # Keep original for reference
            }
        ))
    
    def export_to_json(self, path: str) -> None:
        """Export graph to JSON file"""
        # NetworkXBuilder.save() exports both GraphML and JSON
        self.builder.save(path)
    
    def close(self) -> None:
        """Close connections"""
        if hasattr(self.builder, 'close'):
            self.builder.close()


if __name__ == "__main__":
    # Test
    builder = LegalKnowledgeGraphBuilder(backend="networkx")
    
    # Add sample document structure
    sample_doc = {
        "law_metadata": {
            "law_name": "Nghị định 100/2019/NĐ-CP",
            "law_type": "Nghị định",
            "law_number": "100/2019/NĐ-CP",
        },
        "chapters": [
            {
                "chapter_name": "Chương I - Quy định chung",
                "chapter_number": "I",
                "articles": [
                    {
                        "article_number": "Điều 1",
                        "article_title": "Phạm vi điều chỉnh",
                        "full_content": "Test content...",
                    }
                ]
            }
        ]
    }
    
    builder.add_law_document(sample_doc)
    
    print("=" * 60)
    print("GRAPH STATISTICS")
    print("=" * 60)
    print(json.dumps(builder.get_statistics(), indent=2, ensure_ascii=False))
