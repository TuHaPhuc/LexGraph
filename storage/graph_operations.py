"""
Advanced Graph Operations with Entity/Relationship Merging
===========================================================
Implement advanced merge operations cho entities và relationships.
Tương tự LightRAG's utils_graph.py.
"""

import asyncio
import logging
from typing import List, Dict, Any, Optional, Tuple
from collections import defaultdict

from storage.base import GraphStorage, VectorDBStorage, KVStorage, compute_mdhash_id
from storage.keyed_lock import get_keyed_lock
from storage.summarization import LLMSummarizer

logger = logging.getLogger(__name__)


class AdvancedGraphOperations:
    """
    Advanced operations cho knowledge graph.
    Bao gồm entity merging, relationship merging với LLM summarization.
    """
    
    def __init__(
        self,
        graph_storage: GraphStorage,
        entities_vdb: Optional[VectorDBStorage] = None,
        relationships_vdb: Optional[VectorDBStorage] = None,
        entity_chunks_storage: Optional[KVStorage] = None,
        relation_chunks_storage: Optional[KVStorage] = None,
        summarizer: Optional[LLMSummarizer] = None,
    ):
        self.graph_storage = graph_storage
        self.entities_vdb = entities_vdb
        self.relationships_vdb = relationships_vdb
        self.entity_chunks_storage = entity_chunks_storage
        self.relation_chunks_storage = relation_chunks_storage
        self.summarizer = summarizer
        
        # Namespace for locking
        workspace = graph_storage.global_config.get("workspace", "default")
        self.lock_namespace = f"{workspace}:GraphDB"
    
    async def merge_entities(
        self,
        source_entities: List[str],
        target_entity: str,
        merge_strategy: str = "summarize"
    ) -> Dict[str, Any]:
        """
        Merge multiple source entities into a target entity.
        
        Args:
            source_entities: List of entity names to merge from
            target_entity: Entity name to merge into
            merge_strategy: "summarize" (LLM), "concatenate", or "keep_target"
        
        Returns:
            Merge result with merged entity info
        """
        # Lock all involved entities (sorted to avoid deadlock)
        lock_keys = sorted(set([target_entity] + source_entities))
        
        async with get_keyed_lock(lock_keys, namespace=self.lock_namespace):
            return await self._merge_entities_impl(
                source_entities,
                target_entity,
                merge_strategy
            )
    
    async def _merge_entities_impl(
        self,
        source_entities: List[str],
        target_entity: str,
        merge_strategy: str
    ) -> Dict[str, Any]:
        """Internal implementation của merge entities"""
        
        # 1. Collect data from all source entities
        source_data_list = []
        for entity_name in source_entities:
            entity_data = await self.graph_storage.get_node(entity_name)
            if entity_data:
                source_data_list.append((entity_name, entity_data))
            else:
                logger.warning(f"Source entity not found: {entity_name}")
        
        if not source_data_list:
            raise ValueError("No valid source entities found")
        
        # 2. Get or create target entity
        target_data = await self.graph_storage.get_node(target_entity)
        if not target_data:
            # Create new target entity with data from first source
            target_data = source_data_list[0][1].copy()
            target_data["entity_name"] = target_entity
        
        # 3. Merge descriptions
        all_descriptions = [target_data.get("description", "")]
        for _, source_data in source_data_list:
            desc = source_data.get("description", "")
            if desc:
                all_descriptions.append(desc)
        
        # Filter empty descriptions
        all_descriptions = [d for d in all_descriptions if d.strip()]
        
        if merge_strategy == "summarize" and self.summarizer:
            # Use LLM to summarize
            merged_description, llm_used = await self.summarizer.summarize_entity_descriptions(
                target_entity,
                all_descriptions
            )
            logger.info(
                f"Merged {len(all_descriptions)} descriptions for {target_entity} "
                f"(LLM used: {llm_used})"
            )
        elif merge_strategy == "concatenate":
            # Simple concatenation
            merged_description = "\n".join(all_descriptions)
        else:  # keep_target
            # Keep target description only
            merged_description = target_data.get("description", "")
        
        # 4. Merge entity types (voting)
        entity_types = [target_data.get("entity_type", "")]
        for _, source_data in source_data_list:
            entity_types.append(source_data.get("entity_type", ""))
        
        # Most common type
        from collections import Counter
        type_counts = Counter(entity_types)
        merged_type = type_counts.most_common(1)[0][0] if type_counts else ""
        
        # 5. Merge source_ids
        source_ids = [target_data.get("source_id", "")]
        for _, source_data in source_data_list:
            source_ids.append(source_data.get("source_id", ""))
        
        # Keep unique, limit to max 10
        unique_source_ids = []
        seen = set()
        for sid in source_ids:
            if sid and sid not in seen:
                unique_source_ids.append(sid)
                seen.add(sid)
                if len(unique_source_ids) >= 10:
                    break
        
        merged_source_id = ", ".join(unique_source_ids)
        
        # 6. Create merged entity data
        merged_entity_data = {
            "entity_name": target_entity,
            "entity_type": merged_type,
            "description": merged_description,
            "source_id": merged_source_id,
            "merged_from": [name for name, _ in source_data_list],
            "n_merged": len(source_data_list),
        }
        
        # 7. Update target entity in graph
        await self.graph_storage.upsert_node(target_entity, merged_entity_data)
        
        # 8. Redirect all edges from source entities to target
        for source_name, _ in source_data_list:
            # Get all edges connected to source entity
            edges = await self.graph_storage.get_node_edges(source_name)
            
            for src, tgt in edges:
                edge_data = await self.graph_storage.get_edge(src, tgt)
                
                # Determine new edge endpoints
                new_src = target_entity if src == source_name else src
                new_tgt = target_entity if tgt == source_name else tgt
                
                # Skip self-loops
                if new_src == new_tgt:
                    continue
                
                # Check if edge already exists
                existing_edge = await self.graph_storage.get_edge(new_src, new_tgt)
                
                if existing_edge:
                    # Merge edge data
                    await self._merge_edge_data(
                        new_src,
                        new_tgt,
                        existing_edge,
                        edge_data
                    )
                else:
                    # Create new edge
                    await self.graph_storage.upsert_edge(new_src, new_tgt, edge_data)
                
                # Delete old edge
                await self.graph_storage.delete_edge(src, tgt)
            
            # Delete source entity
            await self.graph_storage.delete_node(source_name)
            logger.info(f"Merged and deleted entity: {source_name}")
        
        # 9. Update vector database
        if self.entities_vdb:
            # Delete source entities from vector DB
            source_ids_to_delete = [
                compute_mdhash_id(name, prefix="ent-")
                for name, _ in source_data_list
            ]
            await self.entities_vdb.delete(source_ids_to_delete)
            
            # Upsert merged entity
            entity_id = compute_mdhash_id(target_entity, prefix="ent-")
            content = f"{target_entity}\n{merged_type}\n{merged_description}"
            
            await self.entities_vdb.upsert({
                entity_id: {
                    "content": content,
                    "entity_name": target_entity,
                    "entity_type": merged_type,
                    "description": merged_description,
                }
            })
        
        # 10. Update chunk mappings
        if self.entity_chunks_storage:
            # Aggregate chunks from all source entities
            all_chunk_ids = []
            for source_name, _ in source_data_list:
                chunk_ids = await self.entity_chunks_storage.get_by_id(source_name)
                if chunk_ids:
                    all_chunk_ids.extend(chunk_ids)
            
            # Store for target entity
            if all_chunk_ids:
                await self.entity_chunks_storage.upsert({
                    target_entity: list(set(all_chunk_ids))  # Deduplicate
                })
        
        return {
            "target_entity": target_entity,
            "merged_from": [name for name, _ in source_data_list],
            "entity_data": merged_entity_data,
        }
    
    async def merge_relationships(
        self,
        maybe_edges: Dict[Tuple[str, str], List[Dict[str, Any]]],
        ensure_entities: bool = True
    ) -> Dict[str, int]:
        """
        Merge relationships từ nhiều chunks.
        Tương tự LightRAG's _merge_edges_then_upsert.
        
        Args:
            maybe_edges: Dict mapping (src, tgt) to list of edge data
                {
                    ("Entity A", "Entity B"): [
                        {"keywords": "...", "description": "...", "weight": 1.0},
                        {"keywords": "...", "description": "...", "weight": 0.8},
                    ]
                }
            ensure_entities: Create entities if they don't exist
        
        Returns:
            Statistics dict
        """
        stats = {
            "relationships_processed": 0,
            "relationships_created": 0,
            "relationships_merged": 0,
            "entities_created": 0,
        }
        
        for (src, tgt), edge_data_list in maybe_edges.items():
            # Ensure entities exist
            if ensure_entities:
                for entity_name in [src, tgt]:
                    if not await self.graph_storage.has_node(entity_name):
                        # Create placeholder entity
                        await self.graph_storage.upsert_node(
                            entity_name,
                            {
                                "entity_name": entity_name,
                                "entity_type": "UNKNOWN",
                                "description": "",
                            }
                        )
                        stats["entities_created"] += 1
                        logger.debug(f"Created placeholder entity: {entity_name}")
            
            # Lock both entities
            lock_keys = sorted([src, tgt])
            async with get_keyed_lock(lock_keys, namespace=self.lock_namespace):
                await self._merge_relationship_impl(
                    src, tgt, edge_data_list, stats
                )
        
        return stats
    
    async def _merge_relationship_impl(
        self,
        src: str,
        tgt: str,
        edge_data_list: List[Dict[str, Any]],
        stats: Dict[str, int]
    ) -> None:
        """Internal implementation của merge relationship"""
        
        # 1. Aggregate keywords
        all_keywords = []
        for edge_data in edge_data_list:
            keywords = edge_data.get("keywords", "")
            if keywords:
                kw_list = [k.strip() for k in keywords.split(",")]
                all_keywords.extend(kw_list)
        
        # Deduplicate và limit
        unique_keywords = []
        seen = set()
        for kw in all_keywords:
            kw_lower = kw.lower()
            if kw_lower not in seen:
                unique_keywords.append(kw)
                seen.add(kw_lower)
                if len(unique_keywords) >= 20:  # Max 20 keywords
                    break
        
        merged_keywords = ", ".join(unique_keywords)
        
        # 2. Collect descriptions
        all_descriptions = [
            e.get("description", "")
            for e in edge_data_list
            if e.get("description", "").strip()
        ]
        
        # 3. Summarize descriptions
        if all_descriptions and self.summarizer:
            merged_description, llm_used = await self.summarizer.summarize_relationship_descriptions(
                src, tgt, all_descriptions
            )
            logger.debug(
                f"Merged {len(all_descriptions)} descriptions for {src}->{tgt} "
                f"(LLM: {llm_used})"
            )
        else:
            merged_description = "\n".join(all_descriptions)
        
        # 4. Sum weights
        total_weight = sum(e.get("weight", 1.0) for e in edge_data_list)
        
        # 5. Merge source_ids
        source_ids = [e.get("source_id", "") for e in edge_data_list]
        unique_source_ids = list(dict.fromkeys([s for s in source_ids if s]))[:10]
        merged_source_id = ", ".join(unique_source_ids)
        
        # 6. Create merged edge data
        merged_edge_data = {
            "keywords": merged_keywords,
            "description": merged_description,
            "weight": total_weight,
            "source_id": merged_source_id,
            "n_chunks": len(edge_data_list),
        }
        
        # 7. Check if edge exists
        existing_edge = await self.graph_storage.get_edge(src, tgt)
        
        if existing_edge:
            # Merge with existing
            await self._merge_edge_data(src, tgt, existing_edge, merged_edge_data)
            stats["relationships_merged"] += 1
        else:
            # Create new edge
            await self.graph_storage.upsert_edge(src, tgt, merged_edge_data)
            stats["relationships_created"] += 1
        
        # 8. Update vector database
        if self.relationships_vdb:
            content = f"{src}\t{tgt}\n{merged_keywords}\n{merged_description}"
            rel_id = compute_mdhash_id(src + tgt, prefix="rel-")
            
            await self.relationships_vdb.upsert({
                rel_id: {
                    "content": content,
                    "src_id": src,
                    "tgt_id": tgt,
                    "keywords": merged_keywords,
                    "weight": total_weight,
                }
            })
        
        stats["relationships_processed"] += 1
    
    async def _merge_edge_data(
        self,
        src: str,
        tgt: str,
        existing_data: Dict[str, Any],
        new_data: Dict[str, Any]
    ) -> None:
        """Merge new edge data into existing edge"""
        
        # Merge descriptions
        existing_desc = existing_data.get("description", "")
        new_desc = new_data.get("description", "")
        
        if existing_desc and new_desc and self.summarizer:
            # Summarize both descriptions
            merged_desc, _ = await self.summarizer.summarize_relationship_descriptions(
                src, tgt, [existing_desc, new_desc]
            )
        elif new_desc:
            merged_desc = f"{existing_desc}\n{new_desc}".strip()
        else:
            merged_desc = existing_desc
        
        # Merge keywords
        existing_kw = set(k.strip() for k in existing_data.get("keywords", "").split(",") if k.strip())
        new_kw = set(k.strip() for k in new_data.get("keywords", "").split(",") if k.strip())
        merged_keywords = ", ".join(list((existing_kw | new_kw))[:20])
        
        # Sum weights
        total_weight = existing_data.get("weight", 1.0) + new_data.get("weight", 1.0)
        
        # Merge source_ids
        existing_sources = [s.strip() for s in existing_data.get("source_id", "").split(",") if s.strip()]
        new_sources = [s.strip() for s in new_data.get("source_id", "").split(",") if s.strip()]
        all_sources = existing_sources + new_sources
        unique_sources = list(dict.fromkeys(all_sources))[:10]
        merged_source_id = ", ".join(unique_sources)
        
        # Update edge
        updated_data = {
            **existing_data,
            "description": merged_desc,
            "keywords": merged_keywords,
            "weight": total_weight,
            "source_id": merged_source_id,
        }
        
        await self.graph_storage.upsert_edge(src, tgt, updated_data)
        
        # Update vector DB
        if self.relationships_vdb:
            content = f"{src}\t{tgt}\n{merged_keywords}\n{merged_desc}"
            rel_id = compute_mdhash_id(src + tgt, prefix="rel-")
            
            await self.relationships_vdb.upsert({
                rel_id: {
                    "content": content,
                    "src_id": src,
                    "tgt_id": tgt,
                    "keywords": merged_keywords,
                    "weight": total_weight,
                }
            })
