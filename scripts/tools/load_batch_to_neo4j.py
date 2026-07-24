#!/usr/bin/env python
"""
Load Batch Results to Neo4j
===========================
Parse Vertex AI batch output and load extracted entities/relationships to Neo4j.

Workflow:
    1. Parse batch output JSONL files using BatchOutputParser
    2. Convert to Neo4j format 
    3. Load into Neo4j using add_entities_batch() and add_relationships_batch()

Usage:
    python scripts/load_batch_to_neo4j.py data/batch_outputs/output.jsonl
    python scripts/load_batch_to_neo4j.py --gcs gs://bucket/output/job_name/
    python scripts/load_batch_to_neo4j.py --dir data/batch_outputs/
"""

import os
import sys
import json
import argparse
import logging
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Any, Optional
from dataclasses import dataclass, asdict

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

# Set credentials
CREDENTIALS_PATH = PROJECT_ROOT / "config" / "application_default_credentials.json"
if CREDENTIALS_PATH.exists():
    os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = str(CREDENTIALS_PATH)

from storage.neo4j_storage import Neo4jStorage, Neo4jConfig
from utils.batch_parser import BatchOutputParser, BatchParseResult
from utils.semantic_chunker import SemanticArticleChunker

logger = logging.getLogger(__name__)


# ==================== Configuration ====================

@dataclass
class LoadConfig:
    """Configuration for batch loading"""
    # Neo4j settings (from env by default)
    neo4j_uri: str = ""
    neo4j_user: str = ""
    neo4j_password: str = ""
    neo4j_database: str = "neo4j"
    neo4j_workspace: str = "legal_vn"
    
    # Loading options
    batch_size: int = 100  # How many entities to commit at once
    dry_run: bool = False  # If True, parse only, don't write to Neo4j
    skip_relationships: bool = False
    
    # GCS settings (for downloading)
    gcs_project: str = "project-cc522a37-361b-4c41-8c3"
    
    def __post_init__(self):
        # Load from environment if not provided
        if not self.neo4j_uri:
            self.neo4j_uri = os.getenv("NEO4J_URI", "")
        if not self.neo4j_user:
            self.neo4j_user = os.getenv("NEO4J_USER", "neo4j")
        if not self.neo4j_password:
            self.neo4j_password = os.getenv("NEO4J_PASSWORD", "")


@dataclass
class LoadResult:
    """Result of batch loading operation"""
    files_processed: int = 0
    total_responses: int = 0
    successful_parses: int = 0
    failed_parses: int = 0
    entities_loaded: int = 0
    relationships_loaded: int = 0
    errors: List[str] = None
    duration_seconds: float = 0.0
    
    def __post_init__(self):
        if self.errors is None:
            self.errors = []
    
    def to_dict(self):
        return asdict(self)


# ==================== Main Loader Class ====================

class BatchToNeo4jLoader:
    """
    Load parsed batch extraction results into Neo4j.
    
    Pipeline:
    1. Parse JSONL files using BatchOutputParser
    2. Convert entities and relationships to Neo4j format
    3. Batch insert into Neo4j
    """
    
    def __init__(self, config: Optional[LoadConfig] = None):
        """
        Initialize loader.
        
        Args:
            config: LoadConfig instance (uses defaults if not provided)
        """
        self.config = config or LoadConfig()
        self.parser = BatchOutputParser()
        self._storage: Optional[Neo4jStorage] = None
        
        logger.info("BatchToNeo4jLoader initialized")
    
    @property
    def storage(self) -> Neo4jStorage:
        """Lazy-initialize Neo4j storage"""
        if self._storage is None:
            neo4j_config = Neo4jConfig(
                uri=self.config.neo4j_uri,
                user=self.config.neo4j_user,
                password=self.config.neo4j_password,
                database=self.config.neo4j_database,
                workspace=self.config.neo4j_workspace
            )
            self._storage = Neo4jStorage(neo4j_config)
            if self._storage.enabled:
                self._storage.ensure_indexes()
        return self._storage
    
    def close(self):
        """Close Neo4j connection"""
        if self._storage:
            self._storage.close()
    
    def __enter__(self):
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
    
    # ==================== Loading Methods ====================
    
    def load_from_file(self, file_path: str) -> LoadResult:
        """
        Load batch results from a single JSONL file.
        
        Args:
            file_path: Path to JSONL file
            
        Returns:
            LoadResult with statistics
        """
        start_time = datetime.now()
        result = LoadResult(files_processed=1)
        
        file_path = Path(file_path)
        if not file_path.exists():
            result.errors.append(f"File not found: {file_path}")
            return result
        
        logger.info(f"Loading from: {file_path}")
        
        # Parse the batch output
        parse_result = self.parser.parse_batch_output(str(file_path))
        result.total_responses = parse_result.total_responses
        result.successful_parses = parse_result.successful_parses
        result.failed_parses = parse_result.failed_parses
        
        logger.info(
            f"Parsed: {parse_result.successful_parses}/{parse_result.total_responses} successful "
            f"({parse_result.total_entities} entities, {parse_result.total_relationships} relationships)"
        )
        
        # Load into Neo4j
        if not self.config.dry_run:
            entities_loaded, rels_loaded = self._load_parse_result(parse_result)
            result.entities_loaded = entities_loaded
            result.relationships_loaded = rels_loaded
        
        result.duration_seconds = (datetime.now() - start_time).total_seconds()
        return result
    
    def load_from_directory(self, dir_path: str) -> LoadResult:
        """
        Load all JSONL files from a directory.
        
        Args:
            dir_path: Path to directory containing JSONL files
            
        Returns:
            LoadResult with aggregated statistics
        """
        start_time = datetime.now()
        result = LoadResult()
        
        dir_path = Path(dir_path)
        if not dir_path.exists():
            result.errors.append(f"Directory not found: {dir_path}")
            return result
        
        jsonl_files = sorted(dir_path.glob("*.jsonl"))
        if not jsonl_files:
            result.errors.append(f"No JSONL files found in: {dir_path}")
            return result
        
        logger.info(f"Found {len(jsonl_files)} JSONL files in {dir_path}")
        
        for file_path in jsonl_files:
            logger.info(f"Processing: {file_path.name}")
            
            file_result = self.load_from_file(str(file_path))
            result.files_processed += 1
            result.total_responses += file_result.total_responses
            result.successful_parses += file_result.successful_parses
            result.failed_parses += file_result.failed_parses
            result.entities_loaded += file_result.entities_loaded
            result.relationships_loaded += file_result.relationships_loaded
            result.errors.extend(file_result.errors)
        
        result.duration_seconds = (datetime.now() - start_time).total_seconds()
        return result
    
    def load_from_gcs(self, gcs_uri: str, local_dir: str = "data/batch_outputs") -> LoadResult:
        """
        Download and load batch results from GCS.
        
        Args:
            gcs_uri: GCS URI (gs://bucket/prefix/)
            local_dir: Local directory to save downloaded files
            
        Returns:
            LoadResult with statistics
        """
        from google.cloud import storage as gcs_storage
        
        logger.info(f"Downloading from GCS: {gcs_uri}")
        
        # Parse GCS URI
        uri_parts = gcs_uri.replace("gs://", "").split("/", 1)
        bucket_name = uri_parts[0]
        prefix = uri_parts[1] if len(uri_parts) > 1 else ""
        
        # Download files
        client = gcs_storage.Client(project=self.config.gcs_project)
        bucket = client.bucket(bucket_name)
        
        local_dir = Path(local_dir)
        local_dir.mkdir(parents=True, exist_ok=True)
        
        blobs = list(bucket.list_blobs(prefix=prefix))
        jsonl_blobs = [b for b in blobs if b.name.endswith(".jsonl")]
        
        if not jsonl_blobs:
            result = LoadResult()
            result.errors.append(f"No JSONL files found at: {gcs_uri}")
            return result
        
        # Download each file
        downloaded_files = []
        for blob in jsonl_blobs:
            filename = Path(blob.name).name
            local_file = local_dir / filename
            blob.download_to_filename(str(local_file))
            downloaded_files.append(local_file)
            logger.info(f"  Downloaded: {filename}")
        
        # Load from downloaded directory
        return self.load_from_directory(str(local_dir))
    
    # ==================== Internal Methods ====================
    
    def _load_parse_result(self, parse_result: BatchParseResult) -> tuple:
        """
        Load parsed result into Neo4j.
        
        Handles merge of chunked article responses before loading:
        - Groups chunks by article key
        - Sorts by chunk index
        - Deduplicates entities by name
        
        Args:
            parse_result: BatchParseResult from parser
            
        Returns:
            Tuple of (entities_loaded, relationships_loaded)
        """
        if not self.storage.enabled:
            logger.warning("Neo4j not enabled! Skipping load.")
            return (0, 0)
        
        # Convert to Neo4j format
        neo4j_data = parse_result.to_neo4j_format()
        entities = neo4j_data['entities']
        relationships = neo4j_data['relationships']
        
        # Deduplicate entities by name (from chunked merges)
        seen_names = set()
        unique_entities = []
        for entity in entities:
            name = entity.get('name', '')
            if name and name not in seen_names:
                seen_names.add(name)
                unique_entities.append(entity)
        
        dedup_count = len(entities) - len(unique_entities)
        if dedup_count > 0:
            logger.info(f"Deduplicated {dedup_count} entities (from chunk merging)")
        
        entities = unique_entities
        
        logger.info(f"Loading {len(entities)} entities and {len(relationships)} relationships")
        
        # Load entities in batches
        entities_loaded = 0
        for i in range(0, len(entities), self.config.batch_size):
            batch = entities[i:i + self.config.batch_size]
            self.storage.add_entities_batch(batch)
            entities_loaded += len(batch)
            
            if (i + self.config.batch_size) % 500 == 0:
                logger.info(f"  Entities progress: {entities_loaded}/{len(entities)}")
        
        # Load relationships in batches
        relationships_loaded = 0
        if not self.config.skip_relationships:
            for i in range(0, len(relationships), self.config.batch_size):
                batch = relationships[i:i + self.config.batch_size]
                self.storage.add_relationships_batch(batch)
                relationships_loaded += len(batch)
                
                if (i + self.config.batch_size) % 500 == 0:
                    logger.info(f"  Relationships progress: {relationships_loaded}/{len(relationships)}")
        
        logger.info(
            f"✓ Loaded to Neo4j: {entities_loaded} entities, {relationships_loaded} relationships"
        )
        
        # Update document registry
        try:
            from core.document_registry import get_document_registry
            registry = get_document_registry()
            # Registry updates are handled by the caller (process_uploads pipeline)
        except ImportError:
            pass
        
        return (entities_loaded, relationships_loaded)
    
    def get_stats(self) -> Dict[str, Any]:
        """Get current Neo4j statistics"""
        if not self.storage.enabled:
            return {"enabled": False}
        return self.storage.get_statistics()


# ==================== CLI Interface ====================

def main():
    """CLI interface for batch loading"""
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s'
    )
    
    parser = argparse.ArgumentParser(
        description="Load Vertex AI batch extraction results to Neo4j"
    )
    
    # Input source (mutually exclusive)
    input_group = parser.add_mutually_exclusive_group(required=True)
    input_group.add_argument(
        "file",
        nargs="?",
        help="Path to JSONL file"
    )
    input_group.add_argument(
        "--dir", "-d",
        help="Directory containing JSONL files"
    )
    input_group.add_argument(
        "--gcs", "-g",
        help="GCS URI (gs://bucket/prefix/)"
    )
    
    # Options
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Parse only, don't load to Neo4j"
    )
    parser.add_argument(
        "--skip-rels",
        action="store_true",
        help="Skip loading relationships"
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=100,
        help="Batch size for Neo4j inserts (default: 100)"
    )
    parser.add_argument(
        "--workspace",
        default="legal_vn",
        help="Neo4j workspace name (default: legal_vn)"
    )
    parser.add_argument(
        "--stats",
        action="store_true",
        help="Show Neo4j statistics after loading"
    )
    
    args = parser.parse_args()
    
    # Configure loader
    config = LoadConfig(
        dry_run=args.dry_run,
        skip_relationships=args.skip_rels,
        batch_size=args.batch_size,
        neo4j_workspace=args.workspace,
    )
    
    # Run loader
    with BatchToNeo4jLoader(config) as loader:
        if args.file:
            result = loader.load_from_file(args.file)
        elif args.dir:
            result = loader.load_from_directory(args.dir)
        elif args.gcs:
            result = loader.load_from_gcs(args.gcs)
        
        # Print results
        print(f"\n{'='*60}")
        print("Batch Loading Result")
        print(f"{'='*60}")
        print(f"  Files processed: {result.files_processed}")
        print(f"  Total responses: {result.total_responses}")
        print(f"  Successful parses: {result.successful_parses}")
        print(f"  Failed parses: {result.failed_parses}")
        print(f"  Entities loaded: {result.entities_loaded}")
        print(f"  Relationships loaded: {result.relationships_loaded}")
        print(f"  Duration: {result.duration_seconds:.2f}s")
        
        if result.errors:
            print(f"\n  Errors ({len(result.errors)}):")
            for err in result.errors[:5]:
                print(f"    - {err}")
            if len(result.errors) > 5:
                print(f"    ... and {len(result.errors) - 5} more")
        
        print(f"{'='*60}")
        
        # Show stats if requested
        if args.stats and not args.dry_run:
            print("\nNeo4j Statistics:")
            stats = loader.get_stats()
            print(json.dumps(stats, indent=2, default=str))


if __name__ == "__main__":
    main()
