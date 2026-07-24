"""
Integrated Storage Pipeline
============================
Unified storage management for extraction pipeline:
- NetworkX graph (development/backup)
- Neo4j Aura (production graph database)
- ChromaDB (vector embeddings)
- LLM Summarization (entity/relationship description merging)

Inspired by LightRAG but specialized for Vietnamese legal domain.

IMPORTANT - source_ids Format (v2.2+):
======================================
source_ids must include law name to avoid ambiguity between articles with same number.

Format: "Điều X. Article Title - Law Name"

Example:
  ✅ "Điều 64. Xử lý vi phạm - Luật Phòng, chống tham nhũng 2018"
  ❌ "Điều 64. Xử lý vi phạm"  (ambiguous - which law?)

See documents/SOURCE_IDS_FORMAT.md for full specification.
"""

import os
import logging
import asyncio
from pathlib import Path
from typing import Dict, List, Any, Optional
from dataclasses import dataclass, field

from storage.neo4j_storage import Neo4jStorage, Neo4jConfig
from storage.graph_builder import LegalKnowledgeGraphBuilder, NetworkXBuilder
from storage.summarization import LLMSummarizer, SummarizerConfig
from extractors.entity_extractor import ExtractionResult
from config.settings import get_settings

logger = logging.getLogger(__name__)

# Optional imports
try:
    from storage.chroma_storage import ChromaDBStorage
    CHROMA_AVAILABLE = True
except ImportError:
    CHROMA_AVAILABLE = False
    logger.warning("ChromaDB not available. Install with: pip install chromadb")

try:
    from utils.gemini_wrapper import GeminiEmbeddingFunc, GeminiLLMFunc, simple_vietnamese_tokenizer
    GEMINI_WRAPPER_AVAILABLE = True
except ImportError:
    GEMINI_WRAPPER_AVAILABLE = False
    logger.warning("Gemini wrapper not available")


@dataclass
class StoragePipelineConfig:
    """Configuration for storage pipeline"""
    
    # Graph storage
    use_networkx: bool = False  # Optional: for local backup/visualization only
    use_neo4j: bool = True     # Primary graph database
    neo4j_auto_sync: bool = True  # Auto sync to Neo4j after each article
    
    # Vector storage  
    use_chromadb: bool = True  # For semantic search
    chromadb_realtime_sync: bool = True  # Sync to ChromaDB after each article (like Neo4j)
    
    # LLM Summarization
    use_summarizer: bool = True  # Enable LLM summarization for descriptions
    force_llm_summary_on_merge: int = 3  # Call LLM when entity has >= N descriptions
    
    # Workspace isolation
    workspace: str = "legal_vn"
    
    # Performance
    batch_size: int = 100  # Batch entities/relationships for Neo4j
    
    def __post_init__(self):
        if not self.use_neo4j:
            raise ValueError("Neo4j must be enabled as primary storage")


class IntegratedStoragePipeline:
    """
    Integrated storage pipeline managing all storage backends
    
    Features:
    - Dual graph storage (NetworkX + Neo4j)
    - Vector storage (ChromaDB) with end-of-pipeline sync
    - LLM Summarization for entity descriptions
    - Automatic synchronization
    - Error recovery
    """
    
    def __init__(self, config: Optional[StoragePipelineConfig] = None):
        self.config = config or StoragePipelineConfig()
        settings = get_settings()
        
        # Initialize LLM Summarizer (if enabled)
        self.summarizer = None
        if self.config.use_summarizer and GEMINI_WRAPPER_AVAILABLE:
            logger.info("Initializing LLM Summarizer...")
            try:
                llm_func = GeminiLLMFunc(
                    model_name=settings.summarization.model_name,
                    temperature=settings.summarization.temperature
                )
                summarizer_config = SummarizerConfig(
                    force_llm_summary_on_merge=self.config.force_llm_summary_on_merge,
                    max_summary_length=settings.summarization.max_summary_length
                )
                self.summarizer = LLMSummarizer(
                    llm_func=llm_func,
                    tokenizer_func=simple_vietnamese_tokenizer,
                    config=summarizer_config
                )
                logger.info(f"✓ LLM Summarizer ready (trigger at {self.config.force_llm_summary_on_merge}+ descriptions)")
            except Exception as e:
                logger.warning(f"⚠ LLM Summarizer disabled: {e}")
                self.config.use_summarizer = False
        
        # Initialize ChromaDB storage (if enabled)
        self.entity_vdb = None
        self.relationship_vdb = None
        if self.config.use_chromadb and CHROMA_AVAILABLE and settings.chromadb.is_configured:
            logger.info("Initializing ChromaDB storage...")
            try:
                if GEMINI_WRAPPER_AVAILABLE:
                    embedding_func = GeminiEmbeddingFunc(
                        embedding_dim=settings.chromadb.embedding_dim
                    )
                    
                    chroma_config = {
                        "chroma_api_key": settings.chromadb.api_key,
                        "chroma_tenant": settings.chromadb.tenant,
                        "chroma_database": settings.chromadb.database,
                        "similarity_metric": settings.chromadb.similarity_metric
                    }
                    
                    self.entity_vdb = ChromaDBStorage(
                        namespace=f"{self.config.workspace}_entities",
                        global_config=chroma_config,
                        embedding_func=embedding_func,
                        meta_fields={"entity_name", "entity_type", "source_article", "source_law"}
                    )
                    
                    self.relationship_vdb = ChromaDBStorage(
                        namespace=f"{self.config.workspace}_relationships",
                        global_config=chroma_config,
                        embedding_func=embedding_func,
                        meta_fields={"source_entity", "target_entity", "relation_type", "keywords"}
                    )
                    
                    logger.info("✓ ChromaDB storage ready")
                else:
                    logger.warning("⚠ ChromaDB disabled: Gemini wrapper not available")
                    self.config.use_chromadb = False
            except Exception as e:
                logger.warning(f"⚠ ChromaDB disabled: {e}")
                self.config.use_chromadb = False
        elif self.config.use_chromadb:
            if not CHROMA_AVAILABLE:
                logger.warning("⚠ ChromaDB disabled: chromadb package not installed")
            elif not settings.chromadb.is_configured:
                logger.warning("⚠ ChromaDB disabled: credentials not configured in .env")
            self.config.use_chromadb = False
        
        # Initialize NetworkX builder with summarizer (optional - for local backup only)
        self.networkx_builder = None
        if self.config.use_networkx:
            logger.info("Initializing NetworkX builder (optional)...")
            self.networkx_builder = LegalKnowledgeGraphBuilder(
                backend="networkx",
                summarizer=self.summarizer
            )
        else:
            logger.info("NetworkX disabled - using Neo4j as primary storage")
        
        # Initialize Neo4j storage (primary)
        self.neo4j = None
        if self.config.use_neo4j:
            logger.info("Initializing Neo4j storage (primary)...")
            neo4j_config = Neo4jConfig.from_env()
            neo4j_config.workspace = self.config.workspace
            self.neo4j = Neo4jStorage(neo4j_config)
            
            if self.neo4j.enabled:
                self.neo4j.ensure_indexes()
                logger.info("✓ Neo4j storage ready")
            else:
                logger.warning("⚠ Neo4j disabled (credentials not configured)")
                self.config.use_neo4j = False
        
        # Track statistics
        self.stats = {
            "documents_processed": 0,
            "entities_added_networkx": 0,
            "relationships_added_networkx": 0,
            "entities_synced_neo4j": 0,
            "relationships_synced_neo4j": 0,
            "entities_synced_chromadb": 0,
            "relationships_synced_chromadb": 0,
            "summaries_generated": 0,
            "sync_errors": 0,
        }
        
        # Cache for ChromaDB sync (when NetworkX is disabled)
        self._entities_cache: Dict[str, Dict[str, Any]] = {}
        self._relationships_cache: Dict[str, Dict[str, Any]] = {}
    
    def clear_cache(self) -> None:
        """
        Clear entity and relationship caches to free memory.
        Call this after processing each document.
        """
        cache_size = len(self._entities_cache) + len(self._relationships_cache)
        self._entities_cache.clear()
        self._relationships_cache.clear()
        if cache_size > 0:
            logger.debug(f"Cleared {cache_size} items from cache")
    
    def add_document_structure(self, doc: Dict[str, Any]) -> None:
        """
        Add document structure (VĂN BẢN -> CHƯƠNG -> ĐIỀU) to all storages
        
        Args:
            doc: Parsed legal document with metadata, chapters, articles
        """
        # Add to NetworkX (if enabled)
        if self.config.use_networkx and self.networkx_builder:
            self.networkx_builder.add_law_document(doc)
        
        # Add hierarchical structure to Neo4j
        if self.config.use_neo4j and self.neo4j and self.neo4j.enabled:
            try:
                self.neo4j.add_legal_document_structure(doc)
            except Exception as e:
                logger.error(f"Failed to add document structure to Neo4j: {e}")
                self.stats["sync_errors"] += 1
        
        logger.debug(f"Added document structure: {doc.get('law_metadata', {}).get('law_name', 'Unknown')}")
    
    def add_extraction_results(
        self,
        results: List[ExtractionResult],
        law_name: str,
        sync_to_neo4j: bool = True
    ) -> None:
        """
        Add extraction results (entities, relationships) to all storages
        
        Args:
            results: Extraction results from EntityExtractor
            law_name: Name of the law document
            sync_to_neo4j: Whether to sync to Neo4j immediately
        """
        # Add to NetworkX (if enabled)
        if self.config.use_networkx and self.networkx_builder:
            self.networkx_builder.add_extraction_results(results, law_name)
        
        # Count entities and relationships
        total_entities = sum(len(r.entities) for r in results if not r.error)
        total_rels = sum(len(r.relationships) for r in results if not r.error)
        
        self.stats["entities_added_networkx"] += total_entities
        self.stats["relationships_added_networkx"] += total_rels
        
        # Sync to Neo4j if enabled
        if self.config.use_neo4j and sync_to_neo4j and self.neo4j and self.neo4j.enabled:
            try:
                self._sync_to_neo4j(results, law_name)
            except Exception as e:
                logger.error(f"Failed to sync to Neo4j: {e}")
                self.stats["sync_errors"] += 1
        
        logger.debug(f"Added {total_entities} entities, {total_rels} relationships from {len(results)} articles")
    
    def _sync_to_neo4j(self, results: List[ExtractionResult], law_name: str) -> None:
        """Sync extraction results to Neo4j and cache for ChromaDB"""
        if not self.neo4j or not self.neo4j.enabled:
            return
        
        entities_batch = []
        relationships_batch = []
        
        for result in results:
            if result.error:
                continue
            
            # Build entity ID mapping for relationships
            entity_id_map = {}
            
            # Prepare entities
            for entity in result.entities:
                # Generate entity ID: use property .id if available, else generate
                entity_id = entity.id if hasattr(entity, 'id') else f"{entity.name}_{entity.entity_type}".replace(" ", "_")
                entity_id_map[entity.name] = entity_id
                
                # FIX P0: Store source_ids with full reference including law name
                # Format: "Điều X. Article Title - Law Name" for unambiguous matching
                article_ref = result.article_number
                if hasattr(result, 'law_name') and result.law_name:
                    # Extract article title from entity.source_article if available
                    article_title = ""
                    if hasattr(entity, 'source_article') and entity.source_article:
                        # Check if source_article contains title (format: "Điều X. Title")
                        if '. ' in entity.source_article:
                            article_title = entity.source_article
                        else:
                            article_title = result.article_number
                    else:
                        article_title = result.article_number
                    
                    # Create full reference: "Điều X. Title - Law Name"
                    if article_title != result.article_number:
                        article_ref = f"{article_title} - {result.law_name}"
                    else:
                        article_ref = f"{result.article_number} - {result.law_name}"
                
                entity_data = {
                    "id": entity_id,
                    "name": entity.name,
                    "entity_type": entity.entity_type,
                    "description": entity.description or "",
                    "source_ids": [article_ref],
                }
                entities_batch.append(entity_data)
                
                # Cache for ChromaDB sync
                self._entities_cache[entity_id] = {
                    "content": f"{entity.name}: {entity.description}" if entity.description else entity.name,
                    "entity_name": entity.name,
                    "entity_type": entity.entity_type,
                    "source_article": result.article_number,
                    "source_law": law_name,
                }
            
            # Prepare relationships
            for rel in result.relationships:
                # Get IDs from mapping or generate
                source_id = entity_id_map.get(rel.source_entity, f"{rel.source_entity}_UNKNOWN".replace(" ", "_"))
                target_id = entity_id_map.get(rel.target_entity, f"{rel.target_entity}_UNKNOWN".replace(" ", "_"))
                relation_type = rel.keywords if rel.keywords else "RELATED_TO"
                
                # FIX P0: Store source_ids with full reference including law name
                rel_article_ref = result.article_number
                if hasattr(result, 'law_name') and result.law_name:
                    rel_article_ref = f"{result.article_number} - {result.law_name}"
                
                rel_data = {
                    "source_id": source_id,
                    "target_id": target_id,
                    "relation_type": relation_type,
                    "description": rel.description or "",
                    "keywords": [rel.keywords] if rel.keywords else [],
                    "source_ids": [rel_article_ref],
                    "weight": rel.weight if hasattr(rel, 'weight') else 1.0,
                }
                relationships_batch.append(rel_data)
                
                # Cache for ChromaDB sync
                rel_id = f"rel_{source_id}_{target_id}_{relation_type}"
                self._relationships_cache[rel_id] = {
                    "content": f"{rel.source_entity} - {relation_type} - {rel.target_entity}: {rel.description or ''}",
                    "source_entity": rel.source_entity,
                    "target_entity": rel.target_entity,
                    "relation_type": relation_type,
                    "keywords": rel.keywords if rel.keywords else "",
                    "source_article": result.article_number,
                }
        
        # Batch insert to Neo4j
        if entities_batch:
            self.neo4j.add_entities_batch(entities_batch)
            self.stats["entities_synced_neo4j"] += len(entities_batch)
            
            # Create EXTRACTED_FROM relationships to link entities to source article
            # Group entities by article for batch linking
            entities_by_article = {}
            for entity in entities_batch:
                source_ids = entity.get('source_ids', [])
                entity_id = entity['id']
                for source_id in source_ids:
                    if source_id not in entities_by_article:
                        entities_by_article[source_id] = []
                    entities_by_article[source_id].append(entity_id)
            
            # Link each group to their article
            for article_number, entity_ids in entities_by_article.items():
                self.neo4j.link_entities_to_article_batch(
                    entity_ids=entity_ids,
                    article_number=article_number,
                    law_name=law_name
                )
        
        if relationships_batch:
            self.neo4j.add_relationships_batch(relationships_batch)
            self.stats["relationships_synced_neo4j"] += len(relationships_batch)
        
        # Real-time sync to ChromaDB (if enabled)
        if self.config.use_chromadb and self.config.chromadb_realtime_sync and self.entity_vdb:
            self._sync_batch_to_chromadb(entities_batch, relationships_batch)
    
    def _sync_batch_to_chromadb(self, entities_batch: List[Dict], relationships_batch: List[Dict]) -> None:
        """Sync a batch of entities and relationships to ChromaDB (real-time)"""
        import asyncio
        
        async def _async_sync():
            # Sync entities
            if entities_batch and self.entity_vdb:
                entity_data = {}
                for entity in entities_batch:
                    entity_data[entity["id"]] = {
                        "content": f"{entity['name']}: {entity.get('description', '')}" if entity.get('description') else entity['name'],
                        "entity_name": entity['name'],
                        "entity_type": entity['entity_type'],
                        "source_article": entity.get('source_ids', [''])[0] if entity.get('source_ids') else '',
                        "source_law": "",
                    }
                try:
                    await self.entity_vdb.upsert(entity_data)
                    self.stats["entities_synced_chromadb"] += len(entity_data)
                except Exception as e:
                    logger.warning(f"ChromaDB entity sync error: {e}")
            
            # Sync relationships
            if relationships_batch and self.relationship_vdb:
                rel_data = {}
                for rel in relationships_batch:
                    rel_id = f"rel_{rel['source_id']}_{rel['target_id']}_{rel['relation_type']}"
                    rel_data[rel_id] = {
                        "content": f"{rel['source_id']} - {rel['relation_type']} - {rel['target_id']}: {rel.get('description', '')}",
                        "source_entity": rel['source_id'],
                        "target_entity": rel['target_id'],
                        "relation_type": rel['relation_type'],
                        "keywords": ",".join(rel.get('keywords', [])) if rel.get('keywords') else "",
                        "source_article": rel.get('source_ids', [''])[0] if rel.get('source_ids') else '',
                    }
                try:
                    await self.relationship_vdb.upsert(rel_data)
                    self.stats["relationships_synced_chromadb"] += len(rel_data)
                except Exception as e:
                    logger.warning(f"ChromaDB relationship sync error: {e}")
        
        # Run async sync
        try:
            asyncio.run(_async_sync())
        except RuntimeError:
            # Already in async context
            loop = asyncio.get_event_loop()
            loop.run_until_complete(_async_sync())
    
    def export_networkx_graph(self, output_path: str) -> None:
        """Export NetworkX graph to JSON + GraphML"""
        if self.networkx_builder:
            self.networkx_builder.export_to_json(output_path)
            logger.info(f"✓ Exported NetworkX graph to: {output_path}")
        else:
            logger.info("NetworkX export skipped (not enabled)")
    
    async def sync_to_chromadb(self) -> None:
        """
        Sync all entities and relationships to ChromaDB at end of pipeline.
        If real-time sync is enabled, this just logs the stats.
        """
        if not self.config.use_chromadb or not self.entity_vdb:
            logger.info("ChromaDB sync skipped (not configured)")
            return
        
        # If real-time sync was enabled, data is already synced
        if self.config.chromadb_realtime_sync:
            logger.info(f"✓ ChromaDB real-time sync complete: {self.stats.get('entities_synced_chromadb', 0)} entities, {self.stats.get('relationships_synced_chromadb', 0)} relationships")
            return
        
        logger.info("Syncing to ChromaDB (batch mode)...")
        
        # Use cached entity data (populated during _sync_to_neo4j)
        entity_data = self._entities_cache
        
        # Upsert entities to ChromaDB
        if entity_data:
            try:
                await self.entity_vdb.upsert(entity_data)
                self.stats["entities_synced_chromadb"] = len(entity_data)
                logger.info(f"  ✓ Synced {len(entity_data)} entities to ChromaDB")
            except Exception as e:
                logger.error(f"  ✗ Failed to sync entities: {e}")
                import traceback
                logger.error(traceback.format_exc())
                self.stats["sync_errors"] += 1
        else:
            logger.warning("  No entities to sync to ChromaDB")
        
        # Use cached relationship data
        relationship_data = self._relationships_cache
        
        # Upsert relationships to ChromaDB
        if relationship_data:
            try:
                await self.relationship_vdb.upsert(relationship_data)
                self.stats["relationships_synced_chromadb"] = len(relationship_data)
                logger.info(f"  ✓ Synced {len(relationship_data)} relationships to ChromaDB")
            except Exception as e:
                logger.error(f"  ✗ Failed to sync relationships: {e}")
                import traceback
                logger.error(traceback.format_exc())
                self.stats["sync_errors"] += 1
        else:
            logger.warning("  No relationships to sync to ChromaDB")
        
        logger.info("✓ ChromaDB sync complete")
    
    def sync_to_chromadb_sync(self) -> None:
        """Synchronous wrapper for sync_to_chromadb"""
        asyncio.run(self.sync_to_chromadb())
    
    def get_neo4j_statistics(self) -> Dict[str, Any]:
        """Get Neo4j database statistics"""
        if not self.neo4j or not self.neo4j.enabled:
            return {"enabled": False}
        
        return self.neo4j.get_statistics()
    
    def get_pipeline_statistics(self) -> Dict[str, Any]:
        """Get comprehensive pipeline statistics"""
        stats = {
            "storage_backends": {
                "networkx": True,
                "neo4j": self.config.use_neo4j and self.neo4j.enabled if self.neo4j else False,
                "chromadb": self.config.use_chromadb,
            },
            "workspace": self.config.workspace,
            **self.stats
        }
        
        # Add Neo4j stats if available
        if self.neo4j and self.neo4j.enabled:
            stats["neo4j"] = self.get_neo4j_statistics()
        
        return stats
    
    def print_statistics(self) -> None:
        """Print comprehensive statistics"""
        stats = self.get_pipeline_statistics()
        
        print("\n" + "=" * 70)
        print("STORAGE PIPELINE STATISTICS")
        print("=" * 70)
        print(f"Workspace: {stats['workspace']}")
        print(f"\nStorage Backends:")
        print(f"  NetworkX: {'✓' if stats['storage_backends']['networkx'] else '✗'}")
        print(f"  Neo4j: {'✓' if stats['storage_backends']['neo4j'] else '✗'}")
        print(f"  ChromaDB: {'✓' if stats['storage_backends']['chromadb'] else '✗'}")
        print(f"  LLM Summarizer: {'✓' if self.summarizer else '✗'}")
        
        print(f"\nNetworkX Graph:")
        print(f"  Entities: {stats['entities_added_networkx']}")
        print(f"  Relationships: {stats['relationships_added_networkx']}")
        
        if stats['storage_backends']['chromadb']:
            print(f"\nChromaDB:")
            print(f"  Entities synced: {stats.get('entities_synced_chromadb', 0)}")
            print(f"  Relationships synced: {stats.get('relationships_synced_chromadb', 0)}")
        
        if self.summarizer:
            print(f"\nLLM Summarization:")
            print(f"  Summaries generated: {stats.get('summaries_generated', 0)}")
        
        if stats['storage_backends']['neo4j'] and 'neo4j' in stats:
            neo4j_stats = stats['neo4j']
            print(f"\nNeo4j Aura:")
            print(f"  Nodes: {neo4j_stats.get('nodes', 0)}")
            print(f"  Relationships: {neo4j_stats.get('relationships', 0)}")
            print(f"  Sync Errors: {stats['sync_errors']}")
            
            if neo4j_stats.get('top_entity_types'):
                print(f"\n  Top Entity Types:")
                for entity_type, count in neo4j_stats['top_entity_types'][:5]:
                    print(f"    {entity_type}: {count}")
        
        print("=" * 70)
    
    def close(self) -> None:
        """Close all storage connections"""
        if self.neo4j:
            self.neo4j.close()
        
        if hasattr(self.networkx_builder, 'close'):
            self.networkx_builder.close()
        
        logger.info("Storage pipeline closed")
    
    def __enter__(self):
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
