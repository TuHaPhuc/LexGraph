"""
Batch Extractor for Legal Knowledge Graph
=========================================
Create and submit Vertex AI batch jobs for entity extraction from legal documents.

Key Features:
- Max 50,000 requests per batch job (configurable)
- Automatic batch splitting for large document sets
- Local backup of batch inputs before GCS upload
- Job status monitoring and result download

Usage:
    from utils.batch_extractor import BatchExtractor
    
    extractor = BatchExtractor()
    job = extractor.create_batch_job_from_json("data/inputs-append")
    
    # Or check status
    extractor.check_job_status(job.name)
    
    # Or download results
    extractor.download_batch_results(job.name, "data/batch_outputs")
"""

import os
import sys
import json
import re
import hashlib
import logging
from pathlib import Path
from datetime import datetime
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional, Tuple, Generator

# Add parent for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

# Set credentials before importing Google libraries
CREDENTIALS_PATH = Path(__file__).parent.parent / "config" / "application_default_credentials.json"
if CREDENTIALS_PATH.exists():
    os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = str(CREDENTIALS_PATH)

from google import genai
from google.genai import types
from google.cloud import storage

from prompts.legal_extraction_prompts import (
    get_entity_extraction_user_prompt,
    get_system_prompt_by_mode,
    ExtractionMode,
)
from config.settings import get_settings
from utils.semantic_chunker import SemanticArticleChunker, ArticleChunk

logger = logging.getLogger(__name__)


# ==================== Configuration ====================

@dataclass
class BatchConfig:
    """Configuration for batch extraction"""
    # Vertex AI settings
    project_id: str = "project-cc522a37-361b-4c41-8c3"
    location: str = "us-east1"  # Match GCS bucket location
    model_id: str = "gemini-2.5-flash"
    
    # Batch limits
    max_requests_per_batch: int = 5_000  # Max requests per batch job
    max_file_size_mb: int = 900  # Stay under 1GB limit
    
    # GCS settings
    gcs_bucket: str = "vertex-batch-storage-001"
    gcs_input_prefix: str = "input"
    gcs_output_prefix: str = "output"
    
    # Local storage
    local_batch_dir: str = "data/batch_inputs"
    local_output_dir: str = "data/batch_outputs"
    
    # Generation config
    temperature: float = 0.2
    max_output_tokens: int = 8192
    thinking_budget: int = 0  # 0=tắt thinking, -1=dynamic, >0=giới hạn tokens
    
    def __post_init__(self):
        # Create directories
        Path(self.local_batch_dir).mkdir(parents=True, exist_ok=True)
        Path(self.local_output_dir).mkdir(parents=True, exist_ok=True)


@dataclass
class BatchJobInfo:
    """Information about a batch job"""
    name: str
    display_name: str
    state: str
    input_uri: str
    output_uri: str
    created_at: str
    total_requests: int
    
    def to_dict(self):
        return {
            "name": self.name,
            "display_name": self.display_name,
            "state": self.state,
            "input_uri": self.input_uri,
            "output_uri": self.output_uri,
            "created_at": self.created_at,
            "total_requests": self.total_requests,
        }


@dataclass
class BatchStatistics:
    """
    Statistics and cost estimation for a batch job.
    
    Pricing (Batch API - 50% discount):
        - Input: $0.0375 / 1M tokens (gemini-2.5-flash)
        - Output: $0.15 / 1M tokens (gemini-2.5-flash)
        - Thinking output: $0.875 / 1M tokens (gemini-2.5-flash batch)
        
    ⚠️ Thinking tokens ARE charged! Set thinking_budget=0 to disable.
    """
    job_name: str
    documents_count: int = 0
    original_articles_count: int = 0  # Actual articles before chunking
    chunks_count: int = 0  # Chunks after semantic splitting
    total_requests: int = 0  # Same as chunks_count
    
    # Token estimates
    total_input_tokens: int = 0
    estimated_output_tokens: int = 0  # ~800 tokens/article average
    
    # Cost estimates (USD)
    estimated_cost_usd: float = 0.0
    
    # Actual values (filled after job completes)
    actual_input_tokens: int = 0
    actual_output_tokens: int = 0
    thinking_tokens: int = 0  # ⚠️ CHARGED at $1.75/1M (standard) or $0.875/1M (batch)
    actual_cost_usd: float = 0.0
    
    # Pricing constants (Batch API rates for gemini-2.5-flash)
    INPUT_PRICE_PER_1M: float = 0.0375   # gemini-2.5-flash batch
    OUTPUT_PRICE_PER_1M: float = 0.15    # gemini-2.5-flash batch
    THINKING_PRICE_PER_1M: float = 0.875  # gemini-2.5-flash batch thinking output
    AVG_OUTPUT_TOKENS: int = 800         # Average output per article
    
    def estimate_cost(self) -> float:
        """Calculate estimated cost based on token counts (thinking=0 when disabled)"""
        input_cost = (self.total_input_tokens / 1_000_000) * self.INPUT_PRICE_PER_1M
        output_cost = (self.estimated_output_tokens / 1_000_000) * self.OUTPUT_PRICE_PER_1M
        self.estimated_cost_usd = input_cost + output_cost
        return self.estimated_cost_usd
    
    def calculate_actual_cost(self) -> float:
        """Calculate actual cost from actual token counts (includes thinking cost)"""
        input_cost = (self.actual_input_tokens / 1_000_000) * self.INPUT_PRICE_PER_1M
        output_cost = (self.actual_output_tokens / 1_000_000) * self.OUTPUT_PRICE_PER_1M
        thinking_cost = (self.thinking_tokens / 1_000_000) * self.THINKING_PRICE_PER_1M
        self.actual_cost_usd = input_cost + output_cost + thinking_cost
        return self.actual_cost_usd
    
    def to_dict(self) -> dict:
        return {
            "job_name": self.job_name,
            "documents_count": self.documents_count,
            "original_articles_count": self.original_articles_count,
            "chunks_count": self.chunks_count,
            "total_requests": self.total_requests,
            "tokens": {
                "total_input": self.total_input_tokens,
                "estimated_output": self.estimated_output_tokens,
                "actual_input": self.actual_input_tokens,
                "actual_output": self.actual_output_tokens,
                "thinking": self.thinking_tokens,
            },
            "cost_usd": {
                "estimated": round(self.estimated_cost_usd, 4),
                "actual": round(self.actual_cost_usd, 4),
            },
            "pricing": {
                "input_per_1m": self.INPUT_PRICE_PER_1M,
                "output_per_1m": self.OUTPUT_PRICE_PER_1M,
                "thinking_per_1m": self.THINKING_PRICE_PER_1M,
                "model": "gemini-2.5-flash (batch)",
            },
        }
    
    def summary(self) -> str:
        """Return human-readable summary"""
        lines = [
            f"📊 Batch Statistics: {self.job_name}",
            f"   Documents: {self.documents_count}",
            f"   Original Articles: {self.original_articles_count}",
            f"   Chunks: {self.chunks_count}",
            f"   Requests: {self.total_requests}",
            f"   Input tokens: {self.total_input_tokens:,}",
            f"   Est. output tokens: {self.estimated_output_tokens:,}",
            f"   💰 Estimated cost: ${self.estimated_cost_usd:.4f}",
        ]
        if self.actual_cost_usd > 0:
            thinking_cost = (self.thinking_tokens / 1_000_000) * self.THINKING_PRICE_PER_1M
            lines.extend([
                f"   Actual input tokens: {self.actual_input_tokens:,}",
                f"   Actual output tokens: {self.actual_output_tokens:,}",
                f"   Thinking tokens: {self.thinking_tokens:,} (${thinking_cost:.4f})",
                f"   💵 Actual cost: ${self.actual_cost_usd:.4f}",
            ])
        return "\n".join(lines)


@dataclass
class BatchSubmissionResult:
    """Result of batch submission"""
    jobs: List[BatchJobInfo] = field(default_factory=list)
    total_requests: int = 0
    total_articles: int = 0
    total_documents: int = 0
    statistics: Optional[BatchStatistics] = None
    
    def to_dict(self):
        result = {
            "jobs": [j.to_dict() for j in self.jobs],
            "total_requests": self.total_requests,
            "total_articles": self.total_articles,
            "total_documents": self.total_documents,
            "job_count": len(self.jobs),
        }
        if self.statistics:
            result["statistics"] = self.statistics.to_dict()
        return result


# ==================== Main Extractor Class ====================

class BatchExtractor:
    """
    Create and manage Vertex AI batch jobs for entity extraction.
    
    This class handles:
    1. Loading JSON legal documents
    2. Creating extraction prompts for each article
    3. Batching requests (max 50,000 per job)
    4. Uploading to GCS and submitting batch jobs
    5. Monitoring job status
    6. Downloading results
    """
    
    def __init__(
        self,
        config: Optional[BatchConfig] = None,
        extraction_mode: ExtractionMode = ExtractionMode.NO_DESCRIPTION,
        topic_context: Optional[str] = None,
    ):
        """
        Initialize batch extractor.
        
        Args:
            config: BatchConfig instance (uses defaults if not provided)
            extraction_mode: WITH_DESCRIPTION (full) or NO_DESCRIPTION (~40% token savings)
            topic_context: Optional topic context for prompts (e.g., "giáo dục, đào tạo, nghề nghiệp")
        """
        self.config = config or BatchConfig()
        self.extraction_mode = extraction_mode
        self.topic_context = topic_context
        
        # Initialize Vertex AI client
        self.client = genai.Client(
            vertexai=True,
            project=self.config.project_id,
            location=self.config.location,
        )
        
        # System prompt for extraction - based on mode
        self.system_prompt = get_system_prompt_by_mode(extraction_mode)
        
        logger.info(
            f"BatchExtractor initialized: "
            f"project={self.config.project_id}, "
            f"mode={extraction_mode.name}, "
            f"max_requests={self.config.max_requests_per_batch}, "
            f"thinking_budget={self.config.thinking_budget}"
        )
    
    # ==================== Request Generation ====================
    
    def load_json_documents(
        self,
        input_path: str,
        pattern: str = "*.json"
    ) -> Generator[Tuple[Path, Dict[str, Any]], None, None]:
        """
        Load JSON documents from directory.
        
        Args:
            input_path: Directory containing JSON files
            pattern: Glob pattern for files (default: *.json)
            
        Yields:
            Tuple of (file_path, document_data)
        """
        input_path = Path(input_path)
        
        if input_path.is_file():
            files = [input_path]
        else:
            files = sorted(input_path.glob(pattern))
        
        for file_path in files:
            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                yield file_path, data
            except Exception as e:
                logger.error(f"Error loading {file_path}: {e}")
    
    def generate_article_requests(
        self,
        document: Dict[str, Any],
        law_name: str,
        doc_id: str = "",
    ) -> Generator[Dict[str, Any], None, None]:
        """
        Generate batch requests for all articles in a document.
        Uses SemanticArticleChunker to split long articles into semantically
        coherent chunks while preserving table boundaries.
        
        Args:
            document: Parsed legal document JSON
            law_name: Name of the law
            doc_id: Document ID for chunk key generation
            
        Yields:
            Batch request dictionaries (with chunk keys for merge tracking)
        """
        chunker = SemanticArticleChunker(
            max_chunk_size=1500,
            overlap=200,
            strip_tables=True,
        )
        
        chapters = document.get('chapters', [])
        total_chunks_generated = 0
        
        for chapter in chapters:
            chapter_name = chapter.get('chapter_title', '')
            articles = chapter.get('articles', [])
            
            for article in articles:
                article_number = article.get('article_number', '')
                article_title = article.get('article_title', '')
                full_content = article.get('full_content', '')
                
                if not full_content or len(full_content) < 50:
                    continue
                
                # Chunk the article using semantic splitter
                chunks = chunker.chunk_article(full_content, article_number, article_title)
                
                for chunk in chunks:
                    # Generate batch key for merge tracking
                    batch_key = chunker.generate_batch_key(
                        doc_id or law_name[:30],
                        article_number,
                        chunk,
                    )
                    
                    # Generate prompt for this chunk
                    chunk_context = ""
                    if chunk.total_chunks > 1:
                        chunk_context = (
                            f"\n[Lưu ý: Đây là {chunk.chunk_label} của {article_number}. "
                            f"Hãy trích xuất entities/relationships chỉ từ đoạn này.]"
                        )
                    
                    user_prompt = get_entity_extraction_user_prompt(
                        article_number=article_number,
                        article_title=article_title,
                        article_content=chunk.text + chunk_context,
                        law_name=law_name,
                        chapter_name=chapter_name,
                        topic_context=self.topic_context,
                    )
                    
                    # Create batch request
                    request = self._create_batch_request(user_prompt)
                    
                    # Add metadata for tracking (includes chunk key for merge)
                    request['_metadata'] = {
                        'batch_key': batch_key,
                        'article_number': article_number,
                        'article_title': article_title,
                        'law_name': law_name,
                        'chapter_name': chapter_name,
                        'chunk_index': chunk.chunk_index,
                        'total_chunks': chunk.total_chunks,
                        'has_table': chunk.has_table,
                    }
                    
                    total_chunks_generated += 1
                    yield request
        
        if total_chunks_generated > 0:
            logger.info(f"Generated {total_chunks_generated} requests (with semantic chunking)")
    
    def _create_batch_request(self, user_prompt: str) -> Dict[str, Any]:
        """Create a single batch request in Vertex AI format"""
        generation_config = {
            "temperature": self.config.temperature,
            "maxOutputTokens": self.config.max_output_tokens,
        }
        
        # Cấu hình thinking budget để kiểm soát chi phí thinking tokens
        # thinking_budget=0: tắt hoàn toàn thinking (tiết kiệm ~100% thinking cost)
        # thinking_budget=-1: dynamic thinking (mặc định của model)
        # thinking_budget>0: giới hạn số thinking tokens
        if self.config.thinking_budget >= 0:
            generation_config["thinkingConfig"] = {
                "thinkingBudget": self.config.thinking_budget
            }
        
        return {
            "request": {
                "contents": [
                    {
                        "role": "user",
                        "parts": [{"text": user_prompt}]
                    }
                ],
                "system_instruction": {
                    "parts": [{"text": self.system_prompt}]
                },
                "generationConfig": generation_config
            }
        }
    
    # ==================== Batch Job Management ====================
    
    def create_batch_job_from_json(
        self,
        input_path: str,
        job_prefix: str = "legal_extract",
        skip_processed: bool = True,
    ) -> BatchSubmissionResult:
        """
        Create batch job(s) from JSON documents.
        
        Args:
            input_path: Path to JSON file or directory
            job_prefix: Prefix for job names
            skip_processed: Whether to skip already-processed files (dedup check)
            
        Returns:
            BatchSubmissionResult with job information
        """
        logger.info(f"Creating batch job from: {input_path}")
        
        # Initialize document registry for dedup check
        registry = None
        if skip_processed:
            try:
                from core.document_registry import get_document_registry, ProcessingPhase
                registry = get_document_registry()
                logger.info("Document registry loaded for dedup checking")
            except ImportError:
                logger.warning("Document registry not available, processing all files")
        
        # Collect all requests
        all_requests = []
        doc_count = 0
        article_count = 0
        skipped_count = 0
        
        for file_path, document in self.load_json_documents(input_path):
            # Dedup check
            if registry:
                content_str = json.dumps(document, ensure_ascii=False)
                if not registry.needs_processing(file_path, ProcessingPhase.EXTRACTED, content_str):
                    logger.info(f"Skipping (already processed): {file_path.name}")
                    skipped_count += 1
                    continue
            
            doc_count += 1
            law_name = document.get('law_metadata', {}).get('law_name', file_path.stem)
            doc_id = file_path.stem  # Use filename as doc_id
            
            logger.info(f"Processing: {file_path.name}")
            
            for request in self.generate_article_requests(document, law_name, doc_id):
                all_requests.append(request)
                article_count += 1
        
        if skipped_count > 0:
            logger.info(f"Skipped {skipped_count} already-processed files")
        
        logger.info(f"Total: {doc_count} documents, {article_count} requests (after chunking)")
        
        if not all_requests:
            logger.warning("No requests generated!")
            return BatchSubmissionResult()
        
        # Calculate cost estimate before submission
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        stats = self.estimate_batch_cost(all_requests, f"{job_prefix}_{timestamp}")
        stats.documents_count = doc_count
        
        logger.info(f"\n{stats.summary()}\n")
        
        # Split into batches if needed
        batches = self._split_into_batches(all_requests)
        
        logger.info(f"Split into {len(batches)} batch(es)")
        
        # Submit each batch
        jobs = []
        
        for i, batch_requests in enumerate(batches, 1):
            job_name = f"{job_prefix}_{timestamp}_part{i}"
            stats.job_name = job_name  # Update for multi-part jobs
            
            try:
                job_info = self._submit_batch(batch_requests, job_name)
                jobs.append(job_info)
                logger.info(f"✓ Submitted batch {i}/{len(batches)}: {job_info.name}")
                
                # Save statistics for this batch
                self._save_batch_statistics(stats)
                
            except Exception as e:
                logger.error(f"✗ Failed to submit batch {i}: {e}")
        
        return BatchSubmissionResult(
            jobs=jobs,
            total_requests=len(all_requests),
            total_articles=article_count,
            total_documents=doc_count,
            statistics=stats,
        )
    
    def _split_into_batches(
        self,
        requests: List[Dict[str, Any]]
    ) -> List[List[Dict[str, Any]]]:
        """Split requests into batches respecting max limit"""
        max_size = self.config.max_requests_per_batch
        
        batches = []
        for i in range(0, len(requests), max_size):
            batch = requests[i:i + max_size]
            batches.append(batch)
        
        return batches
    
    def _submit_batch(
        self,
        requests: List[Dict[str, Any]],
        job_name: str
    ) -> BatchJobInfo:
        """Submit a single batch to Vertex AI"""
        # Remove metadata from requests (for GCS)
        clean_requests = []
        for req in requests:
            clean_req = {k: v for k, v in req.items() if not k.startswith('_')}
            clean_requests.append(clean_req)
        
        # Save locally and upload to GCS
        input_uri = self._upload_batch_input(clean_requests, job_name)
        output_uri = f"gs://{self.config.gcs_bucket}/{self.config.gcs_output_prefix}/{job_name}/"
        
        # Create batch job
        batch_job = self.client.batches.create(
            model=self.config.model_id,
            src=input_uri,
            config=types.CreateBatchJobConfig(
                display_name=job_name,
                dest=output_uri,
            )
        )
        
        return BatchJobInfo(
            name=batch_job.name,
            display_name=job_name,
            state=str(batch_job.state),
            input_uri=input_uri,
            output_uri=output_uri,
            created_at=datetime.now().isoformat(),
            total_requests=len(requests),
        )
    
    def _upload_batch_input(
        self,
        requests: List[Dict[str, Any]],
        job_name: str
    ) -> str:
        """Save locally and upload to GCS"""
        # Create JSONL content
        jsonl_content = "\n".join(
            json.dumps(req, ensure_ascii=False) for req in requests
        )
        
        # Save locally
        local_dir = Path(self.config.local_batch_dir)
        local_file = local_dir / f"{job_name}.jsonl"
        local_file.write_text(jsonl_content, encoding="utf-8")
        logger.info(f"  Saved locally: {local_file}")
        
        # Upload to GCS
        storage_client = storage.Client(project=self.config.project_id)
        bucket = storage_client.bucket(self.config.gcs_bucket)
        
        blob_name = f"{self.config.gcs_input_prefix}/{job_name}.jsonl"
        blob = bucket.blob(blob_name)
        blob.upload_from_string(jsonl_content, content_type="application/jsonl")
        
        gcs_uri = f"gs://{self.config.gcs_bucket}/{blob_name}"
        logger.info(f"  Uploaded to GCS: {gcs_uri}")
        
        return gcs_uri
    
    # ==================== Cost Estimation & Statistics ====================
    
    def estimate_batch_cost(
        self,
        requests: List[Dict[str, Any]],
        job_name: str = "",
    ) -> BatchStatistics:
        """
        Estimate cost for a batch job before submission.
        
        Args:
            requests: List of batch request dicts
            job_name: Optional job name for statistics
            
        Returns:
            BatchStatistics with cost estimates
        """
        stats = BatchStatistics(job_name=job_name or "estimate")
        stats.total_requests = len(requests)
        
        # Count documents and chunks from metadata
        doc_ids = set()
        for req in requests:
            meta = req.get('_metadata', {})
            doc_id = meta.get('law_name', '')
            if doc_id:
                doc_ids.add(doc_id)
            stats.chunks_count += 1
        
        stats.documents_count = len(doc_ids)
        stats.total_requests = stats.chunks_count
        
        # Calculate input tokens (from prompt text)
        total_input_chars = 0
        for req in requests:
            request_obj = req.get('request', {})
            contents = request_obj.get('contents', [])
            for content in contents:
                for part in content.get('parts', []):
                    total_input_chars += len(part.get('text', ''))
            
            # System instruction
            sys_inst = request_obj.get('system_instruction', {})
            for part in sys_inst.get('parts', []):
                total_input_chars += len(part.get('text', ''))
        
        # Estimate tokens: ~4 chars per token for Vietnamese
        stats.total_input_tokens = total_input_chars // 4
        
        # Estimate output tokens: ~800 tokens per article (based on test runs)
        stats.estimated_output_tokens = stats.total_requests * BatchStatistics.AVG_OUTPUT_TOKENS
        
        # Calculate estimated cost
        stats.estimate_cost()
        
        return stats
    
    def _save_batch_statistics(
        self,
        stats: BatchStatistics,
        output_dir: Optional[str] = None,
    ) -> Path:
        """
        Save batch statistics to a JSON file.
        
        Args:
            stats: BatchStatistics object
            output_dir: Output directory (default: local_batch_dir)
            
        Returns:
            Path to saved statistics file
        """
        output_dir = Path(output_dir or self.config.local_batch_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        
        stats_file = output_dir / f"{stats.job_name}_stats.json"
        
        with open(stats_file, 'w', encoding='utf-8') as f:
            json.dump(stats.to_dict(), f, ensure_ascii=False, indent=2)
        
        logger.info(f"📊 Saved batch statistics: {stats_file}")
        return stats_file
    
    def parse_batch_results_with_stats(
        self,
        results: List[Dict[str, Any]],
        job_name: str = "",
    ) -> Tuple[List[Dict[str, Any]], BatchStatistics]:
        """
        Parse batch output results and calculate actual statistics.
        
        Args:
            results: List of batch output result dicts (from download)
            job_name: Job name for statistics
            
        Returns:
            Tuple of (parsed_entities_relations, statistics)
        """
        stats = BatchStatistics(job_name=job_name or "results")
        stats.total_requests = len(results)
        
        parsed_results = []
        total_entities = 0
        total_relationships = 0
        successful = 0
        
        for result in results:
            # Extract token usage from response
            response = result.get('response', {})
            usage = response.get('usageMetadata', {})
            
            stats.actual_input_tokens += usage.get('promptTokenCount', 0)
            stats.actual_output_tokens += usage.get('candidatesTokenCount', 0)
            stats.thinking_tokens += usage.get('thoughtsTokenCount', 0)
            
            # Extract metadata from prompt
            request = result.get('request', {})
            contents = request.get('contents', [])
            prompt_text = ''
            if contents:
                parts = contents[0].get('parts', [])
                if parts:
                    prompt_text = parts[0].get('text', '')
            
            source_metadata = self._extract_metadata_from_prompt(prompt_text)
            
            # Parse the actual content
            try:
                candidates = response.get('candidates', [])
                if candidates:
                    content = candidates[0].get('content', {})
                    parts = content.get('parts', [])
                    if parts:
                        text = parts[0].get('text', '')
                        
                        # Try parsing as delimiter format first (NO_DESCRIPTION mode)
                        if '<|#|>' in text:
                            data = self._parse_delimiter_format(text)
                        else:
                            # Try JSON parsing for other modes
                            clean_text = self._clean_response_text(text)
                            if clean_text:
                                data = json.loads(clean_text)
                            else:
                                data = {'entities': [], 'relationships': []}
                        
                        raw_entities = data.get('entities', [])
                        raw_relationships = data.get('relationships', [])
                        
                        # Build source_ids in standard format:
                        # "Điều X. Title - Law Name"
                        article_num = source_metadata.get('article_number', '')
                        article_title = source_metadata.get('article_title', '')
                        law_name = source_metadata.get('law_name', '')
                        
                        if article_num and article_title and law_name:
                            source_id_str = f"{article_num}. {article_title} - {law_name}"
                        elif article_num and law_name:
                            source_id_str = f"{article_num} - {law_name}"
                        else:
                            source_id_str = article_num or law_name or ''
                        
                        source_ids_list = [source_id_str] if source_id_str else []
                        
                        # Build entity_type_map (name -> type) for relationship ID lookup
                        entity_type_map = {}
                        entities = []
                        for ent in raw_entities:
                            ent_name = ent.get('name', '')
                            ent_type = ent.get('type', 'UNKNOWN')
                            entity_type_map[ent_name] = ent_type
                            
                            # Generate entity ID: md5("{name}_{type}")[:12]
                            ent_id = hashlib.md5(
                                f"{ent_name}_{ent_type}".encode()
                            ).hexdigest()[:12]
                            
                            entities.append({
                                'id': ent_id,
                                'name': ent_name,
                                'entity_type': ent_type,
                                'description': ent.get('description', ''),
                                'source_ids': source_ids_list,
                            })
                        
                        # Map relationships with proper IDs
                        relationships = []
                        for rel in raw_relationships:
                            src_name = rel.get('source', '')
                            tgt_name = rel.get('target', '')
                            
                            # Lookup entity types for ID generation
                            src_type = entity_type_map.get(src_name, 'UNKNOWN')
                            tgt_type = entity_type_map.get(tgt_name, 'UNKNOWN')
                            
                            src_id = hashlib.md5(
                                f"{src_name}_{src_type}".encode()
                            ).hexdigest()[:12]
                            tgt_id = hashlib.md5(
                                f"{tgt_name}_{tgt_type}".encode()
                            ).hexdigest()[:12]
                            
                            relationships.append({
                                'source_id': src_id,
                                'target_id': tgt_id,
                                'relation_type': rel.get('relation', 'RELATED_TO'),
                                'description': rel.get('description', ''),
                                'keywords': [rel.get('relation', '')],
                                'source_ids': source_ids_list,
                                'weight': 1.0,
                            })
                        
                        total_entities += len(entities)
                        total_relationships += len(relationships)
                        successful += 1
                        
                        parsed_results.append({
                            'entities': entities,
                            'relationships': relationships,
                            'source': source_metadata,
                        })
            except (json.JSONDecodeError, KeyError, IndexError) as e:
                logger.debug(f"Parse error: {e}")
        
        stats.chunks_count = successful
        stats.total_requests = successful
        stats.calculate_actual_cost()
        
        logger.info(f"📊 Parsed {successful}/{len(results)} results")
        logger.info(f"   Entities: {total_entities}, Relationships: {total_relationships}")
        logger.info(f"   Actual cost: ${stats.actual_cost_usd:.4f}")
        
        return parsed_results, stats
    
    def _clean_response_text(self, text: str) -> str:
        """Clean response text to extract JSON"""
        if not text:
            return ""
        
        # Remove markdown code blocks
        text = re.sub(r'^```(?:json)?\s*', '', text, flags=re.MULTILINE)
        text = re.sub(r'\s*```$', '', text, flags=re.MULTILINE)
        
        # Find JSON object
        text = text.strip()
        start = text.find('{')
        end = text.rfind('}')
        
        if start >= 0 and end > start:
            return text[start:end + 1]
        
        return text
    
    def _parse_delimiter_format(self, text: str) -> Dict[str, List]:
        """
        Parse the <|#|> delimiter format used in NO_DESCRIPTION mode.
        
        Format:
            entity<|#|>Name<|#|>Type
            relationship<|#|>Source<|#|>Target<|#|>Relation
            <|COMPLETE|>
        
        Returns:
            Dict with 'entities' and 'relationships' lists
        """
        entities = []
        relationships = []
        
        # Remove completion marker
        text = text.replace('<|COMPLETE|>', '').strip()
        
        for line in text.split('\n'):
            line = line.strip()
            if not line:
                continue
            
            parts = line.split('<|#|>')
            
            if len(parts) >= 3 and parts[0].lower() == 'entity':
                # entity<|#|>Name<|#|>Type[<|#|>Description]
                entity = {
                    'name': parts[1].strip(),
                    'type': parts[2].strip().upper(),
                }
                if len(parts) > 3 and parts[3].strip():
                    entity['description'] = parts[3].strip()
                entities.append(entity)
                
            elif len(parts) >= 4 and parts[0].lower() == 'relationship':
                # relationship<|#|>Source<|#|>Target<|#|>Relation[<|#|>Description]
                rel = {
                    'source': parts[1].strip(),
                    'target': parts[2].strip(),
                    'relation': parts[3].strip(),
                }
                if len(parts) > 4 and parts[4].strip():
                    rel['description'] = parts[4].strip()
                relationships.append(rel)
        
        return {'entities': entities, 'relationships': relationships}
    
    def _extract_metadata_from_prompt(self, prompt_text: str) -> Dict[str, str]:
        """
        Extract metadata (law_name, chapter, article) from prompt text.
        
        Prompt format:
            ---THÔNG TIN VĂN BẢN---
            Văn bản: GIÁO DỤC ĐẠI HỌC
            Chương: NHIỆM VỤ VÀ QUYỀN HẠN...
            
            ---ĐIỀU LUẬT CẦN PHÂN TÍCH---
            Điều 3. Áp dụng Luật giáo dục đại học
            ...
        
        Returns:
            Dict with law_name, chapter, article_number, article_title
        """
        metadata = {
            'law_name': '',
            'chapter': '',
            'article_number': '',
            'article_title': '',
        }
        
        if not prompt_text:
            return metadata
        
        # Extract law name: "Văn bản: XXX"
        match = re.search(r'Văn bản:\s*(.+?)(?:\n|$)', prompt_text)
        if match:
            metadata['law_name'] = match.group(1).strip()
        
        # Extract chapter: "Chương: XXX"
        match = re.search(r'Chương:\s*(.+?)(?:\n|$)', prompt_text)
        if match:
            metadata['chapter'] = match.group(1).strip()
        
        # Extract article info from "---ĐIỀU LUẬT CẦN PHÂN TÍCH---" section
        # Format: "Điều X. Title" or just article text
        article_section = re.search(
            r'---ĐIỀU LUẬT CẦN PHÂN TÍCH---\s*\n(.*?)(?:---YÊU CẦU---|$)', 
            prompt_text, 
            re.DOTALL
        )
        if article_section:
            article_text = article_section.group(1).strip()
            
            # Try to find "Điều X. Title"
            dieu_match = re.search(r'(Điều\s+\d+[a-z]?)\.\s*(.+?)(?:\n|$)', article_text)
            if dieu_match:
                metadata['article_number'] = dieu_match.group(1).strip()
                metadata['article_title'] = dieu_match.group(2).strip()
            else:
                # Fallback: first line as article reference
                first_line = article_text.split('\n')[0].strip()
                if first_line:
                    metadata['article_number'] = first_line[:100]
        
        return metadata
    
    def save_batch_results_stats(
        self,
        stats: BatchStatistics,
        output_dir: Optional[str] = None,
    ) -> Path:
        """
        Save batch results statistics to output folder.
        
        Args:
            stats: BatchStatistics with actual values
            output_dir: Output directory (default: local_output_dir)
            
        Returns:
            Path to saved file
        """
        output_dir = Path(output_dir or self.config.local_output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        
        results_file = output_dir / f"{stats.job_name}_results_stats.json"
        
        with open(results_file, 'w', encoding='utf-8') as f:
            json.dump(stats.to_dict(), f, ensure_ascii=False, indent=2)
        
        logger.info(f"📈 Saved results statistics: {results_file}")
        return results_file
    
    # ==================== Job Status & Results ====================
    
    def check_job_status(self, job_name: str) -> Dict[str, Any]:
        """
        Check status of a batch job.
        
        Args:
            job_name: Full job name from BatchJobInfo
            
        Returns:
            Job status dictionary
        """
        job = self.client.batches.get(name=job_name)
        
        status = {
            "name": job.name,
            "state": str(job.state),
            "model": job.model,
        }
        
        # Add completion info if available
        if hasattr(job, 'completion_stats'):
            status['completion_stats'] = {
                'total': getattr(job, 'total_requests', 0),
                'completed': getattr(job, 'completed_requests', 0),
                'failed': getattr(job, 'failed_requests', 0),
            }
        
        return status
    
    def list_batch_jobs(self, limit: int = 20) -> List[Dict[str, Any]]:
        """List recent batch jobs"""
        jobs = list(self.client.batches.list())[:limit]
        
        return [
            {
                "name": job.name,
                "state": str(job.state),
                "model": job.model,
            }
            for job in jobs
        ]
    
    def download_batch_results(
        self,
        output_uri: str,
        local_dir: Optional[str] = None,
        job_name: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Download batch results from GCS.
        
        Args:
            output_uri: GCS URI of output folder
            local_dir: Local directory to save results
            job_name: Job name for local filename
            
        Returns:
            List of result dictionaries
        """
        local_dir = Path(local_dir or self.config.local_output_dir)
        local_dir.mkdir(parents=True, exist_ok=True)
        
        storage_client = storage.Client(project=self.config.project_id)
        
        # Parse bucket and prefix
        uri_parts = output_uri.replace("gs://", "").split("/", 1)
        bucket_name = uri_parts[0]
        prefix = uri_parts[1] if len(uri_parts) > 1 else ""
        
        bucket = storage_client.bucket(bucket_name)
        blobs = list(bucket.list_blobs(prefix=prefix))
        
        results = []
        all_content = []
        
        for blob in blobs:
            if blob.name.endswith(".jsonl"):
                content = blob.download_as_text()
                all_content.append(content)
                for line in content.strip().split("\n"):
                    if line:
                        results.append(json.loads(line))
        
        # Save locally
        if results:
            filename = f"{job_name or 'batch'}_output.jsonl"
            local_file = local_dir / filename
            local_file.write_text("\n".join(all_content), encoding="utf-8")
            logger.info(f"✓ Downloaded {len(results)} results to: {local_file}")
        
        return results
    
    def wait_for_job(
        self,
        job_name: str,
        poll_interval: int = 60,
        max_wait: int = 86400  # 24 hours
    ) -> str:
        """
        Wait for a batch job to complete.
        
        Args:
            job_name: Full job name
            poll_interval: Seconds between status checks
            max_wait: Maximum wait time in seconds
            
        Returns:
            Final job state
        """
        import time
        
        elapsed = 0
        logger.info(f"Waiting for job: {job_name}")
        
        while elapsed < max_wait:
            status = self.check_job_status(job_name)
            state = status['state']
            
            logger.info(f"  [{elapsed}s] State: {state}")
            
            if "SUCCEEDED" in state:
                logger.info("✓ Job completed successfully!")
                return state
            elif "FAILED" in state or "CANCELLED" in state:
                logger.error(f"✗ Job failed: {state}")
                return state
            
            time.sleep(poll_interval)
            elapsed += poll_interval
        
        logger.warning(f"⚠️  Job still running after {max_wait}s")
        return "TIMEOUT"


# ==================== CLI Interface ====================

def main():
    """CLI interface for batch extractor"""
    import argparse
    
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s'
    )
    
    parser = argparse.ArgumentParser(description="Vertex AI Batch Extractor")
    subparsers = parser.add_subparsers(dest="command", help="Command")
    
    # Create command
    create_parser = subparsers.add_parser("create", help="Create batch job from JSON")
    create_parser.add_argument("input", help="Input JSON file or directory")
    create_parser.add_argument("--prefix", default="legal_extract", help="Job name prefix")
    
    # Status command
    status_parser = subparsers.add_parser("status", help="Check job status")
    status_parser.add_argument("job_name", help="Full job name")
    
    # List command
    list_parser = subparsers.add_parser("list", help="List batch jobs")
    list_parser.add_argument("-n", type=int, default=10, help="Number of jobs")
    
    # Download command
    download_parser = subparsers.add_parser("download", help="Download batch results")
    download_parser.add_argument("output_uri", help="GCS output URI")
    download_parser.add_argument("-o", "--output", help="Local output directory")
    download_parser.add_argument("--name", help="Job name for local filename")
    
    args = parser.parse_args()
    
    if not args.command:
        parser.print_help()
        return
    
    extractor = BatchExtractor()
    
    if args.command == "create":
        result = extractor.create_batch_job_from_json(args.input, args.prefix)
        print(f"\n{'='*60}")
        print(f"Batch Submission Result")
        print(f"{'='*60}")
        print(f"  Documents: {result.total_documents}")
        print(f"  Articles: {result.total_articles}")
        print(f"  Total Requests: {result.total_requests}")
        print(f"  Jobs Created: {len(result.jobs)}")
        for job in result.jobs:
            print(f"\n  Job: {job.display_name}")
            print(f"    Name: {job.name}")
            print(f"    State: {job.state}")
            print(f"    Requests: {job.total_requests}")
        print(f"{'='*60}")
        
    elif args.command == "status":
        status = extractor.check_job_status(args.job_name)
        print(json.dumps(status, indent=2))
        
    elif args.command == "list":
        jobs = extractor.list_batch_jobs(args.n)
        print(f"{'='*60}")
        print(f"Recent Batch Jobs ({len(jobs)})")
        print(f"{'='*60}")
        for job in jobs:
            print(f"  {job['state']:15} | {job['name']}")
        print(f"{'='*60}")
        
    elif args.command == "download":
        results = extractor.download_batch_results(
            args.output_uri,
            args.output,
            args.name
        )
        print(f"✓ Downloaded {len(results)} results")


if __name__ == "__main__":
    main()
