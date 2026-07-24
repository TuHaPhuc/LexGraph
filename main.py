"""
Legal Knowledge Graph Extraction - Main Entry Point
====================================================
Pipeline chính để trích xuất Knowledge Graph từ văn bản pháp luật Việt Nam.

Usage:
    python main.py                    # Process tất cả files trong thư mục mặc định
    python main.py --input <folder>   # Process files từ thư mục chỉ định
    python main.py --single <file>    # Process một file duy nhất
    python main.py --export-neo4j     # Export graph to Neo4j AuraDB
"""

import os
import sys
import json
import argparse
import logging
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Any, Optional
from dataclasses import dataclass
from tqdm import tqdm

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent))

from config.settings import (
    INPUT_DATA_PATH,
    OUTPUT_DIR,
    EXTRACTION_SETTINGS,
    LOG_LEVEL,
)
from config.entity_types import LEGAL_ENTITY_TYPES, EntityType
from config.relationship_types import LEGAL_RELATIONSHIP_TYPES

from extractors.entity_extractor import EntityExtractor, ExtractionResult
from extractors.reference_extractor import ReferenceExtractor

from storage.graph_builder import (
    LegalKnowledgeGraphBuilder,
    NetworkXBuilder,
    Neo4jBuilder,
)
from storage.pipeline_storage import IntegratedStoragePipeline, StoragePipelineConfig

from utils.text_utils import (
    normalize_vietnamese_text,
    clean_legal_text,
    chunk_article_content,
    standardize_law_name,
)


# Configure logging
logging.basicConfig(
    level=LOG_LEVEL,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(
            os.path.join(OUTPUT_DIR, f"extraction_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"),
            encoding="utf-8"
        ),
    ]
)
logger = logging.getLogger(__name__)


@dataclass
class ProcessingStats:
    """Thống kê quá trình xử lý"""
    total_documents: int = 0
    processed_documents: int = 0
    failed_documents: int = 0
    retried_documents: int = 0  # Documents that needed retry
    total_articles: int = 0
    processed_articles: int = 0
    total_entities: int = 0
    total_relationships: int = 0
    total_references: int = 0
    processing_time_seconds: float = 0.0
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "total_documents": self.total_documents,
            "processed_documents": self.processed_documents,
            "failed_documents": self.failed_documents,
            "retried_documents": self.retried_documents,
            "total_articles": self.total_articles,
            "processed_articles": self.processed_articles,
            "total_entities": self.total_entities,
            "total_relationships": self.total_relationships,
            "total_references": self.total_references,
            "processing_time_seconds": round(self.processing_time_seconds, 2),
            "avg_entities_per_article": round(
                self.total_entities / max(self.processed_articles, 1), 2
            ),
            "avg_relationships_per_article": round(
                self.total_relationships / max(self.processed_articles, 1), 2
            ),
        }


class LegalKGExtractionPipeline:
    """
    Pipeline chính để trích xuất Knowledge Graph từ văn bản pháp luật.
    """
    
    def __init__(
        self,
        input_path: str = INPUT_DATA_PATH,
        output_dir: str = OUTPUT_DIR,
        use_neo4j: bool = False,
        clean_neo4j: bool = False,
        use_chromadb: bool = True,
        clean_chromadb: bool = False,
        use_summarizer: bool = True,
        gemini_api_key: Optional[str] = None,
    ):
        """
        Initialize pipeline.
        
        Args:
            input_path: Đường dẫn đến thư mục chứa files JSON
            output_dir: Thư mục output
            use_neo4j: Có sử dụng Neo4j không
            clean_neo4j: Xóa dữ liệu cũ trong Neo4j trước khi import (optional)
            use_chromadb: Có sử dụng ChromaDB không (sync cuối pipeline)
            clean_chromadb: Xóa dữ liệu cũ trong ChromaDB trước khi sync (optional)
            use_summarizer: Có sử dụng LLM Summarization không
            gemini_api_key: API key cho Gemini (optional, lấy từ env nếu không có)
        """
        self.input_path = Path(input_path)
        self.output_dir = Path(output_dir)
        self.use_neo4j = use_neo4j
        self.clean_neo4j = clean_neo4j
        self.use_chromadb = use_chromadb
        self.clean_chromadb = clean_chromadb
        self.use_summarizer = use_summarizer
        self._processed_files: List[str] = []  # Track processed file names
        
        # Ensure output directory exists
        self.output_dir.mkdir(parents=True, exist_ok=True)
        
        # Initialize components
        logger.info("Initializing extraction pipeline...")
        
        # If custom api_key provided, create settings with it
        settings = None
        if gemini_api_key:
            from config.settings import Settings, GeminiSettings
            settings = Settings()
            settings.gemini.api_key = gemini_api_key
        
        self.entity_extractor = EntityExtractor(settings=settings)
        self.reference_extractor = ReferenceExtractor()
        
        # Initialize integrated storage pipeline with Neo4j as primary
        storage_config = StoragePipelineConfig(
            use_networkx=False,  # Disabled - use Neo4j as primary
            use_neo4j=use_neo4j,  # Primary graph database
            neo4j_auto_sync=True,  # Auto sync after each article
            use_chromadb=use_chromadb,  # Vector storage
            chromadb_realtime_sync=True,  # Sync ChromaDB after each article (like Neo4j)
            use_summarizer=use_summarizer,  # LLM summarization
            workspace="legal_vn"
        )
        self.storage_pipeline = IntegratedStoragePipeline(storage_config)
        
        # Keep backward compatibility (may be None if NetworkX disabled)
        self.graph_builder = self.storage_pipeline.networkx_builder
        
        self.stats = ProcessingStats()
        
        # Initialize processed files manifest
        self._manifest_path = self.output_dir / "processed_manifest.json"
        self._processed_manifest = self._load_manifest()
        
        logger.info(f"Pipeline initialized. Input: {self.input_path}, Output: {self.output_dir}")
        if self._processed_manifest:
            logger.info(f"Found {len(self._processed_manifest)} previously processed files in manifest")
    
    def _load_manifest(self) -> Dict[str, Any]:
        """Load processed files manifest from disk"""
        if self._manifest_path.exists():
            try:
                with open(self._manifest_path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception as e:
                logger.warning(f"Failed to load manifest: {e}")
        return {"files": {}, "last_updated": None}
    
    def _save_manifest(self):
        """Save processed files manifest to disk"""
        try:
            import datetime
            self._processed_manifest["last_updated"] = datetime.datetime.now().isoformat()
            with open(self._manifest_path, 'w', encoding='utf-8') as f:
                json.dump(self._processed_manifest, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.warning(f"Failed to save manifest: {e}")
    
    def _is_file_processed(self, file_path: Path) -> bool:
        """Check if file was already processed (and hasn't changed)"""
        file_key = file_path.stem
        if file_key not in self._processed_manifest.get("files", {}):
            return False
        
        # Check if file was modified since last processing
        import os
        file_mtime = os.path.getmtime(file_path)
        last_processed = self._processed_manifest["files"][file_key].get("mtime", 0)
        
        return file_mtime <= last_processed
    
    def _mark_file_processed(self, file_path: Path, entity_count: int, relationship_count: int):
        """Mark file as processed in manifest"""
        import os
        import datetime
        
        file_key = file_path.stem
        self._processed_manifest["files"][file_key] = {
            "mtime": os.path.getmtime(file_path),
            "processed_at": datetime.datetime.now().isoformat(),
            "entities": entity_count,
            "relationships": relationship_count
        }
        self._save_manifest()
    
    def load_legal_document(self, file_path: Path) -> Optional[Dict[str, Any]]:
        """Load một văn bản pháp luật từ file JSON."""
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            logger.debug(f"Loaded document: {file_path.name}")
            return data
        except Exception as e:
            logger.error(f"Error loading {file_path}: {e}")
            return None
    
    def get_all_input_files(self) -> List[Path]:
        """Lấy danh sách tất cả các files JSON trong thư mục input, sorted by article count."""
        if self.input_path.is_file():
            return [self.input_path] if self.input_path.suffix == ".json" else []
        
        files = list(self.input_path.glob("*.json"))
        
        # Skip statistics and backup files
        files = [f for f in files if not f.name.startswith('_')]
        
        # Sort by article count (smallest first) for efficient testing
        def get_article_count(file_path: Path) -> int:
            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    # Count articles in document
                    articles = self.extract_articles_from_document(data)
                    return len(articles)
            except:
                return 999999  # Put problematic files last
        
        files = sorted(files, key=get_article_count)
        
        logger.info(f"Found {len(files)} JSON files in {self.input_path}")
        return files
    
    def extract_articles_from_document(self, doc: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Trích xuất danh sách các Điều từ document.
        Hỗ trợ cả cấu trúc flat và hierarchical (có Chương hoặc Phần).
        """
        articles = []
        # Get document metadata - support both old and new field names
        metadata = doc.get("law_metadata", {})
        doc_name = metadata.get("law_name", doc.get("ten_van_ban", doc.get("title", "Unknown")))
        doc_number = metadata.get("law_number", doc.get("so_hieu", doc.get("number", "")))
        
        # Check if document has "parts" structure (Bộ luật with PHẦN)
        parts = doc.get("parts", [])
        if parts:
            for part in parts:
                part_name = part.get("part_name", "")
                part_number = part.get("part_number", "")
                
                # Each part has chapters
                part_chapters = part.get("chapters", [])
                for chapter in part_chapters:
                    chapter_name = chapter.get("chapter_name", chapter.get("ten_chuong", chapter.get("title", "")))
                    chapter_number = chapter.get("chapter_number", chapter.get("so_chuong", chapter.get("number", "")))
                    
                    # Get articles from chapter
                    chapter_articles = chapter.get("articles", chapter.get("dieu", []))
                    for article in chapter_articles:
                        article["_part_name"] = part_name
                        article["_part_number"] = part_number
                        article["_chapter_name"] = chapter_name
                        article["_chapter_number"] = chapter_number
                        article["_doc_name"] = doc_name
                        article["_doc_number"] = doc_number
                        articles.append(article)
        
        # Check if document has "chapters" (new format) or "chuong" (old format)
        else:
            chapters = doc.get("chapters", doc.get("chuong", []))
            if chapters:
                for chapter in chapters:
                    # Support both new and old field names for chapter
                    chapter_name = chapter.get("chapter_name", chapter.get("ten_chuong", chapter.get("title", "")))
                    chapter_number = chapter.get("chapter_number", chapter.get("so_chuong", chapter.get("number", "")))
                    
                    # Get articles - support both "articles" (new) and "dieu" (old)
                    chapter_articles = chapter.get("articles", chapter.get("dieu", []))
                    for article in chapter_articles:
                        article["_chapter_name"] = chapter_name
                        article["_chapter_number"] = chapter_number
                        article["_doc_name"] = doc_name
                        article["_doc_number"] = doc_number
                        articles.append(article)
            
            # Direct articles (no chapters) - check "articles" first, then "dieu"
            elif "articles" in doc:
                for article in doc["articles"]:
                    article["_doc_name"] = doc_name
                    article["_doc_number"] = doc_number
                    articles.append(article)
            
            elif "dieu" in doc:
                for article in doc["dieu"]:
                    article["_doc_name"] = doc_name
                    article["_doc_number"] = doc_number
                    articles.append(article)
        
        return articles
    
    def process_article(
        self,
        article: Dict[str, Any],
        doc_context: Dict[str, str],
    ) -> ExtractionResult:
        """
        Xử lý một điều luật: trích xuất entities và relationships.
        
        Args:
            article: Dict chứa thông tin điều luật
            doc_context: Context về văn bản (tên, số hiệu...)
        
        Returns:
            ExtractionResult với entities và relationships
        """
        # Get article content - support both new and old field names
        article_number = article.get("article_number", article.get("so_dieu", article.get("number", "")))
        article_title = article.get("article_title", article.get("ten_dieu", article.get("title", "")))
        article_content = article.get("full_content", article.get("noi_dung", article.get("content", "")))
        
        if not article_content:
            logger.warning(f"Empty article content: Điều {article_number}")
            return ExtractionResult(
                article_id=f"article_{article_number}",
                article_number=str(article_number),
                law_name=doc_context.get('doc_name', ''),
                entities=[],
                relationships=[],
                error="Empty article content"
            )
        
        # Clean and normalize content
        article_content = clean_legal_text(article_content)
        
        # Build full context for extraction
        # Only include chapter_name if it has actual value (not '.' placeholder)
        chapter_name = doc_context.get('chapter_name', '')
        chapter_line = f"Chương: {chapter_name}" if chapter_name and chapter_name != "." else ""
        
        # Remove table content if article is too long (tables are for query, not extraction)
        MAX_CONTENT_FOR_EXTRACTION = 50000  # 50KB threshold
        content_for_extraction = article_content
        if len(article_content) > MAX_CONTENT_FOR_EXTRACTION:
            # Remove table sections [BẢNG DỮ LIỆU]...
            import re
            content_for_extraction = re.sub(
                r'\[BẢNG DỮ LIỆU\].*?(?=\[BẢNG DỮ LIỆU\]|\Z)', 
                '[Bảng dữ liệu đã được lược bỏ khi extract]\n', 
                article_content, 
                flags=re.DOTALL
            )
            logger.info(f"Stripped tables from {article_number}: {len(article_content):,} -> {len(content_for_extraction):,} chars")
        
        full_context = f"""
Văn bản: {doc_context.get('doc_name', '')}
Số hiệu: {doc_context.get('doc_number', '')}
{chapter_line}
Điều {article_number}: {article_title}

{content_for_extraction}
""".strip()
        
        # Check if content needs chunking
        max_length = EXTRACTION_SETTINGS.get("max_article_length", 3000)
        chunk_overlap = EXTRACTION_SETTINGS.get("chunk_overlap", 500)
        
        if len(full_context) > max_length:
            logger.debug(f"Chunking article {article_number} (length: {len(full_context)})")
            chunks = chunk_article_content(article_content, max_length=max_length, overlap=chunk_overlap)
            
            # Extract from each chunk and merge
            all_entities = []
            all_relationships = []
            
            for i, chunk in enumerate(chunks):
                chunk_context = f"""
Văn bản: {doc_context.get('doc_name', '')}
Điều {article_number}: {article_title} (phần {i+1}/{len(chunks)})

{chunk}
""".strip()
                
                result = self.entity_extractor.extract(chunk_context)
                all_entities.extend(result.entities)
                all_relationships.extend(result.relationships)
            
            # Return merged result (simple merge - deduplicate by name)
            # Deduplicate entities by name
            seen_entities = {}
            for entity in all_entities:
                if entity.name not in seen_entities:
                    seen_entities[entity.name] = entity
            
            return ExtractionResult(
                article_id=f"article_{article_number}",
                article_number=str(article_number),
                law_name=doc_context.get('doc_name', ''),
                entities=list(seen_entities.values()),
                relationships=all_relationships
            )
        else:
            # Direct extraction
            return self.entity_extractor.extract(full_context)
    
    def process_document(self, doc: Dict[str, Any], file_name: str) -> bool:
        """
        Xử lý một văn bản pháp luật hoàn chỉnh.
        
        Args:
            doc: Dict chứa văn bản pháp luật
            file_name: Tên file
        
        Returns:
            True nếu thành công, False nếu có lỗi
        """
        try:
            # Get document metadata - support both old and new field names
            metadata = doc.get("law_metadata", {})
            doc_name = metadata.get("law_name", doc.get("ten_van_ban", doc.get("title", file_name)))
            doc_number = metadata.get("law_number", doc.get("so_hieu", doc.get("number", "")))
            
            logger.info(f"Processing: {doc_name} ({doc_number})")
            
            # Add document structure to all storages (NetworkX if enabled, Neo4j)
            self.storage_pipeline.add_document_structure(doc)
            
            # Extract all articles
            articles = self.extract_articles_from_document(doc)
            self.stats.total_articles += len(articles)
            
            logger.info(f"  Found {len(articles)} articles")
            
            # Process each article
            for article in tqdm(articles, desc=f"  Processing articles", leave=False):
                doc_context = {
                    "doc_name": article.get("_doc_name", doc_name),
                    "doc_number": article.get("_doc_number", doc_number),
                    "chapter_name": article.get("_chapter_name", ""),
                    "chapter_number": article.get("_chapter_number", ""),
                }
                
                # DEBUG: Log article start
                article_num_debug = article.get('article_number', article.get('so_dieu', ''))
                logger.info(f"    -> Processing article: {article_num_debug}")
                
                # Extract entities and relationships
                result = self.process_article(article, doc_context)
                
                logger.info(f"    -> Extracted: {len(result.entities)} entities, {len(result.relationships)} rels")
                
                # Add to graph - support both new and old field names for article number
                article_num = article.get('article_number', article.get('so_dieu', ''))
                article_node_id = f"DIEU_{doc_number}_{article_num}"
                
                # Build entity type mapping for relationships
                entity_type_map = {entity.name: entity.entity_type for entity in result.entities}
                
                # Add to NetworkX graph (if enabled)
                if self.graph_builder:
                    logger.info(f"    -> Adding entities to NetworkX graph...")
                    for entity in result.entities:
                        self.graph_builder.add_entity(
                            name=entity.name,
                            entity_type=entity.entity_type,
                            description=entity.description,
                            source_article=article_node_id,
                            source_law=doc_number,
                        )
                    
                    logger.info(f"    -> Adding relationships to NetworkX graph...")
                    for rel in result.relationships:
                        # Lookup entity types from extracted entities
                        source_type = entity_type_map.get(rel.source_entity, "")
                        target_type = entity_type_map.get(rel.target_entity, "")
                        
                        self.graph_builder.add_relationship(
                            source=rel.source_entity,
                            target=rel.target_entity,
                            rel_type=rel.keywords,
                            description=rel.description,
                            source_article=article_node_id,
                            source_law=doc_number,
                            source_type=source_type,
                            target_type=target_type,
                        )
                    
                    logger.info(f"    -> Extracting references...")
                    # Extract cross-references - support both new and old field names
                    article_content = article.get("full_content", article.get("noi_dung", article.get("content", "")))
                    references = self.reference_extractor.extract(article_content, doc_number)
                    
                    logger.info(f"    -> Adding {len(references)} references...")
                    for ref in references:
                        # Add reference as relationship
                        self.graph_builder.add_reference(
                            from_article=article_node_id,
                            to_article=ref.target_article,
                            ref_type=ref.reference_type.value,
                            context=ref.context,
                        )
                        self.stats.total_references += 1
                
                # Update stats
                self.stats.total_entities += len(result.entities)
                self.stats.total_relationships += len(result.relationships)
                
                self.stats.processed_articles += 1
                logger.info(f"    -> Article done! Total processed: {self.stats.processed_articles}")
                
                # Sync to Neo4j via storage pipeline (also caches for ChromaDB)
                if self.use_neo4j and self.storage_pipeline.neo4j and self.storage_pipeline.neo4j.enabled:
                    try:
                        # Use storage pipeline's _sync_to_neo4j which also caches for ChromaDB
                        from extractors.entity_extractor import ExtractionResult
                        self.storage_pipeline._sync_to_neo4j([result], doc_name)
                        logger.info(f"    -> Synced to Neo4j: {len(result.entities)} entities, {len(result.relationships)} rels")
                    except Exception as e:
                        logger.warning(f"Failed to sync article to Neo4j: {e}")
            
            self.stats.processed_documents += 1
            logger.info(f"  Completed: {self.stats.total_entities} entities, "
                       f"{self.stats.total_relationships} relationships, "
                       f"{self.stats.total_references} references so far")
            return True
            
        except Exception as e:
            logger.error(f"Error processing document {file_name}: {e}", exc_info=True)
            self.stats.failed_documents += 1
            return False
    
    def run(
        self,
        limit: Optional[int] = None,
        save_intermediate: bool = True,
    ) -> ProcessingStats:
        """
        Chạy pipeline trích xuất.
        
        Args:
            limit: Giới hạn số documents xử lý (None = tất cả)
            save_intermediate: Lưu kết quả trung gian
        
        Returns:
            ProcessingStats với thống kê
        """
        import time
        start_time = time.time()
        
        # Get input files
        input_files = self.get_all_input_files()
        if limit:
            input_files = input_files[:limit]
        
        self.stats.total_documents = len(input_files)
        
        logger.info("=" * 60)
        logger.info("LEGAL KNOWLEDGE GRAPH EXTRACTION PIPELINE")
        logger.info("=" * 60)
        logger.info(f"Total documents to process: {self.stats.total_documents}")
        
        # Clean Neo4j before processing if requested
        if self.use_neo4j and self.clean_neo4j:
            logger.info("Cleaning Neo4j database before import...")
            try:
                if hasattr(self.storage_pipeline, 'neo4j') and self.storage_pipeline.neo4j:
                    self.storage_pipeline.neo4j.clear_workspace()
                    logger.info("Neo4j database cleared successfully")
                # Clear manifest when cleaning database
                self._manifest = {"processed_files": {}, "last_updated": None}
                self._save_manifest()
                logger.info("Processed files manifest cleared")
            except Exception as e:
                logger.warning(f"Failed to clean Neo4j: {e}")
        
        # Clean ChromaDB before processing if requested  
        if self.use_chromadb and self.clean_chromadb:
            logger.info("Cleaning ChromaDB collections before import...")
            try:
                import asyncio
                async def _clean_chromadb():
                    if self.storage_pipeline.entity_vdb:
                        await self.storage_pipeline.entity_vdb.drop()
                    if self.storage_pipeline.relationship_vdb:
                        await self.storage_pipeline.relationship_vdb.drop()
                asyncio.run(_clean_chromadb())
                logger.info("✓ ChromaDB collections cleaned")
            except Exception as e:
                logger.warning(f"Failed to clean ChromaDB: {e}")
        
        # Process each document
        skipped_count = 0
        for i, file_path in enumerate(input_files, 1):
            # Check if file was already processed (skip unless clean mode)
            if not self.clean_neo4j and not self.clean_chromadb and self._is_file_processed(file_path):
                logger.info(f"\n[{i}/{len(input_files)}] ⏭️ Skipping (already processed): {file_path.name}")
                skipped_count += 1
                continue
            
            logger.info(f"\n[{i}/{len(input_files)}] Processing: {file_path.name}")
            
            doc = self.load_legal_document(file_path)
            if doc is None:
                self.stats.failed_documents += 1
                continue
            
            # Retry mechanism for document processing
            max_retries = 3
            success = False
            last_error = None
            
            for attempt in range(max_retries):
                try:
                    success = self.process_document(doc, file_path.name)
                    if success:
                        break
                    else:
                        logger.warning(f"  Attempt {attempt + 1}/{max_retries} failed for {file_path.name}")
                        if attempt < max_retries - 1:
                            wait_secs = 2 ** attempt  # Exponential backoff: 1, 2, 4 seconds
                            logger.info(f"  Retrying in {wait_secs} seconds...")
                            time.sleep(wait_secs)
                            self.stats.retried_documents += 1
                except Exception as e:
                    last_error = e
                    logger.warning(f"  Attempt {attempt + 1}/{max_retries} error: {e}")
                    if attempt < max_retries - 1:
                        wait_secs = 2 ** attempt
                        logger.info(f"  Retrying in {wait_secs} seconds...")
                        time.sleep(wait_secs)
            if not success:
                if last_error:
                    logger.error(f"  Failed after {max_retries} attempts: {last_error}")
                self.stats.failed_documents += 1
                # Log failed file for potential re-run
                failed_log = self.output_dir / "failed_files.txt"
                with open(failed_log, "a", encoding="utf-8") as f:
                    f.write(f"{file_path.name}\n")
                continue
            
            if success:
                self._processed_files.append(file_path.stem)  # Track processed file names
                # Mark as processed in manifest
                self._mark_file_processed(
                    file_path, 
                    self.stats.total_entities, 
                    self.stats.total_relationships
                )
                # Clear cache to free memory after each document
                self.storage_pipeline.clear_cache()
            
            # Save intermediate results every 5 documents
            if save_intermediate and i % 5 == 0:
                self._save_intermediate_results(f"checkpoint_{i}")
        
        # Log skipped files count
        if skipped_count > 0:
            logger.info(f"\n⏭️ Skipped {skipped_count} already processed files")
        
        # Calculate processing time
        self.stats.processing_time_seconds = time.time() - start_time
        
        # Final export
        self._export_final_results()
        
        # Print summary
        self._print_summary()
        
        return self.stats
    
    def _save_intermediate_results(self, checkpoint_name: str):
        """Lưu kết quả trung gian."""
        checkpoint_dir = self.output_dir / "checkpoints"
        checkpoint_dir.mkdir(exist_ok=True)
        
        # Export NetworkX graph (backup)
        self.storage_pipeline.export_networkx_graph(
            str(checkpoint_dir / f"{checkpoint_name}_graph.json")
        )
        
        # Save stats
        with open(checkpoint_dir / f"{checkpoint_name}_stats.json", "w", encoding="utf-8") as f:
            json.dump(self.stats.to_dict(), f, ensure_ascii=False, indent=2)
        
        logger.info(f"  Saved checkpoint: {checkpoint_name}")
    
    def _export_final_results(self):
        """Export kết quả cuối cùng."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        # Build descriptive output name based on processed files
        if len(self._processed_files) == 1:
            # Single file: use file name directly
            file_identifier = self._processed_files[0][:50]  # Limit length
        elif len(self._processed_files) > 1:
            # Multiple files: use first + count
            file_identifier = f"{self._processed_files[0][:30]}_and_{len(self._processed_files)-1}_more"
        else:
            file_identifier = "empty"
        
        # Sanitize filename (remove special chars)
        file_identifier = "".join(c if c.isalnum() or c in "-_" else "_" for c in file_identifier)
        
        # Export to various formats
        # 1. NetworkX Graph (JSON + GraphML for backup/visualization)
        output_base = self.output_dir / f"legal_kg_{file_identifier}_{timestamp}"
        self.storage_pipeline.export_networkx_graph(str(output_base))
        logger.info(f"Exported NetworkX graph: {output_base}.json and {output_base}.graphml")
        
        # 2. Extraction Stats
        stats_path = self.output_dir / f"extraction_stats_{file_identifier}_{timestamp}.json"
        with open(stats_path, "w", encoding="utf-8") as f:
            json.dump(self.stats.to_dict(), f, ensure_ascii=False, indent=2)
        logger.info(f"Exported stats: {stats_path}")
        
        # 3. Storage Pipeline Stats (NetworkX + Neo4j)
        pipeline_stats_path = self.output_dir / f"storage_stats_{file_identifier}_{timestamp}.json"
        with open(pipeline_stats_path, "w", encoding="utf-8") as f:
            json.dump(self.storage_pipeline.get_pipeline_statistics(), f, ensure_ascii=False, indent=2)
        logger.info(f"Exported storage stats: {pipeline_stats_path}")
        
        # 4. Sync to ChromaDB at end of pipeline (if enabled and not using real-time sync)
        if self.use_chromadb and self.storage_pipeline.config.use_chromadb:
            # Note: clean_chromadb is now done BEFORE processing (at start of run())
            # Final sync only if real-time sync was disabled
            if not self.storage_pipeline.config.chromadb_realtime_sync:
                logger.info("Syncing to ChromaDB (batch mode)...")
                try:
                    self.storage_pipeline.sync_to_chromadb_sync()
                except Exception as e:
                    logger.error(f"Failed to sync to ChromaDB: {e}")
            else:
                logger.info("ChromaDB: Real-time sync already completed during extraction")
        
        # 5. Print comprehensive statistics
        self.storage_pipeline.print_statistics()
        
        # 6. Print output file paths for easy access
        print(f"\n📁 Output files:")
        print(f"   Graph (GraphML): {output_base}.graphml")
        print(f"   Graph (JSON): {output_base}.json")
        print(f"   Stats: {stats_path}")
        print(f"   Pipeline Stats: {pipeline_stats_path}")
    
    def _print_summary(self):
        """In tóm tắt kết quả."""
        stats = self.stats.to_dict()
        
        print("\n" + "=" * 60)
        print("EXTRACTION SUMMARY")
        print("=" * 60)
        print(f"Documents processed: {stats['processed_documents']}/{stats['total_documents']}")
        print(f"Failed documents: {stats['failed_documents']}")
        print(f"Total articles: {stats['processed_articles']}")
        print(f"Total entities: {stats['total_entities']}")
        print(f"Total relationships: {stats['total_relationships']}")
        print(f"Total references: {stats['total_references']}")
        print(f"Avg entities/article: {stats['avg_entities_per_article']}")
        print(f"Avg relationships/article: {stats['avg_relationships_per_article']}")
        print(f"Processing time: {stats['processing_time_seconds']:.1f}s")
        print("=" * 60)
    
    def close(self):
        """Cleanup resources."""
        if hasattr(self, 'storage_pipeline'):
            self.storage_pipeline.close()


def parse_args():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description="Legal Knowledge Graph Extraction Pipeline",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py                              # Process all files
  python main.py --limit 5                    # Process only 5 files
  python main.py --input ./my_data            # Use custom input folder
  python main.py --single ./my_file.json      # Process single file
  python main.py --export-neo4j               # Export to Neo4j
  python main.py --export-neo4j --clean-neo4j # Clean Neo4j before import
  python main.py --dry-run                    # Test without API calls
        """
    )
    
    parser.add_argument(
        "--input", "-i",
        type=str,
        default=INPUT_DATA_PATH,
        help="Input folder containing JSON files"
    )
    
    parser.add_argument(
        "--output", "-o",
        type=str,
        default=OUTPUT_DIR,
        help="Output directory for results"
    )
    
    parser.add_argument(
        "--single", "-s",
        type=str,
        default=None,
        help="Process a single file instead of folder"
    )
    
    parser.add_argument(
        "--limit", "-l",
        type=int,
        default=None,
        help="Limit number of documents to process"
    )
    
    parser.add_argument(
        "--export-neo4j",
        action="store_true",
        help="Export graph to Neo4j AuraDB"
    )
    
    parser.add_argument(
        "--clean-neo4j",
        action="store_true",
        help="Clean Neo4j database before importing (use with --export-neo4j)"
    )
    
    parser.add_argument(
        "--clean-chromadb",
        action="store_true",
        help="Clean ChromaDB collections before syncing"
    )
    
    parser.add_argument(
        "--no-chromadb",
        action="store_true",
        help="Disable ChromaDB vector storage sync"
    )
    
    parser.add_argument(
        "--no-summarizer",
        action="store_true",
        help="Disable LLM summarization for entity descriptions"
    )
    
    parser.add_argument(
        "--api-key", "-k",
        type=str,
        default=None,
        help="Gemini API key (or set GEMINI_API_KEY env var)"
    )
    
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Test mode without making API calls"
    )
    
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Enable verbose logging"
    )
    
    return parser.parse_args()


def main():
    """Main entry point."""
    args = parse_args()
    
    # Set logging level
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)
    
    # Determine input path
    input_path = args.single if args.single else args.input
    
    # Check input exists
    if not Path(input_path).exists():
        logger.error(f"Input path does not exist: {input_path}")
        sys.exit(1)
    
    # Handle dry-run without creating full pipeline
    if args.dry_run:
        logger.info("DRY RUN MODE - Testing file loading only")
        input_dir = Path(input_path)
        
        if input_dir.is_file():
            files = [input_dir] if input_dir.suffix == ".json" else []
        else:
            files = sorted(input_dir.glob("*.json"))
        
        print(f"\nFound {len(files)} JSON files in {input_path}")
        print("-" * 50)
        
        for f in files[:5]:  # Show first 5 files
            try:
                with open(f, "r", encoding="utf-8") as fp:
                    doc = json.load(fp)
                
                metadata = doc.get("law_metadata", {})
                doc_name = metadata.get("law_name", doc.get("ten_van_ban", "Unknown"))[:50]
                chapters = doc.get("chapters", doc.get("chuong", []))
                
                total_articles = 0
                for chapter in chapters:
                    articles = chapter.get("articles", chapter.get("dieu", []))
                    total_articles += len(articles)
                
                print(f"  ✓ {f.name}")
                print(f"    Name: {doc_name}...")
                print(f"    Chapters: {len(chapters)}, Articles: {total_articles}")
            except Exception as e:
                print(f"  ✗ {f.name}: Error - {e}")
        
        if len(files) > 5:
            print(f"  ... and {len(files) - 5} more files")
        
        print("-" * 50)
        print("Dry run complete. Set GEMINI_API_KEY in .env to run extraction.")
        return
    
    # Create pipeline
    # Enable Neo4j if either --export-neo4j or --clean-neo4j is specified
    use_neo4j = args.export_neo4j or args.clean_neo4j
    
    try:
        pipeline = LegalKGExtractionPipeline(
            input_path=input_path,
            output_dir=args.output,
            use_neo4j=use_neo4j,
            clean_neo4j=args.clean_neo4j,
            use_chromadb=not args.no_chromadb,
            clean_chromadb=args.clean_chromadb,
            use_summarizer=not args.no_summarizer,
            gemini_api_key=args.api_key,
        )
        
        # Run full extraction
        stats = pipeline.run(limit=args.limit)
        
        # Return exit code based on success
        if stats.failed_documents > 0:
            sys.exit(1)
        
        pipeline.close()
        
    except KeyboardInterrupt:
        logger.info("\nInterrupted by user")
        sys.exit(130)
    except Exception as e:
        logger.error(f"Pipeline error: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
