#!/usr/bin/env python
"""
Step 3a: Prepare Batch Input Files
===================================
Generate JSONL batch files and estimate cost WITHOUT submitting.

This step:
1. Loads JSON files from data/inputs-append/
2. Generates extraction prompts for each article
3. Creates JSONL batch file(s) locally in data/batch_inputs/
4. Shows cost estimation
5. Saves statistics to data/batch_inputs/{job_name}_stats.json

Input:  data/inputs-append/*.json
Output: data/batch_inputs/{job_name}.jsonl + {job_name}_stats.json

After this step, review the JSONL and cost, then run step3b to submit.

Usage:
    # Prepare batch files
    python scripts/step3a_prepare_batch.py
    
    # With custom prefix
    python scripts/step3a_prepare_batch.py --prefix edu_extract
    
    # With topic context
    python scripts/step3a_prepare_batch.py --topic "giáo dục, đào tạo"
    
    # Force regenerate (overwrite existing JSONL)
    python scripts/step3a_prepare_batch.py --force
"""

import os
import sys
import json
import argparse
import logging
from pathlib import Path
from datetime import datetime

# Add project root (scripts/pipeline/ → scripts/ → project root)
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

# Set credentials
CREDENTIALS_PATH = PROJECT_ROOT / "config" / "application_default_credentials.json"
if CREDENTIALS_PATH.exists():
    os.environ.setdefault("GOOGLE_APPLICATION_CREDENTIALS", str(CREDENTIALS_PATH))

from utils.batch_extractor import BatchExtractor, BatchConfig, ExtractionMode

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


# ==================== Configuration ====================

DEFAULT_INPUT_DIR = PROJECT_ROOT / "data" / "inputs-append"
DEFAULT_BATCH_DIR = PROJECT_ROOT / "data" / "batch_inputs"


# ==================== Main Processing ====================

def prepare_batch_files(
    input_dir: Path,
    batch_dir: Path,
    extractor: BatchExtractor,
    job_prefix: str = "legal_extract",
    force: bool = False,
) -> dict:
    """
    Generate JSONL batch files locally and estimate cost.
    
    Args:
        input_dir: Directory containing JSON files from step 2
        batch_dir: Directory to save JSONL files
        extractor: BatchExtractor instance
        job_prefix: Prefix for job/file name
        force: Force regenerate even if JSONL exists
        
    Returns:
        Dict with job_name, jsonl_path, stats
    """
    json_files = list(input_dir.glob("*.json"))
    json_files = [f for f in json_files if not f.name.startswith('_')]
    
    if not json_files:
        logger.warning(f"⚠️  No JSON files found in: {input_dir}")
        return {}
    
    # Generate timestamp-based job name
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    job_name = f"{job_prefix}_{timestamp}"
    
    logger.info(f"\n{'='*60}")
    logger.info(f"Step 3a: Prepare Batch Input Files")
    logger.info(f"{'='*60}")
    logger.info(f"Input:     {input_dir}")
    logger.info(f"Output:    {batch_dir}")
    logger.info(f"Job Name:  {job_name}")
    logger.info(f"Files:     {len(json_files)}")
    logger.info(f"Mode:      {extractor.extraction_mode.name}")
    logger.info(f"Thinking:  {extractor.config.thinking_budget} {'(disabled)' if extractor.config.thinking_budget == 0 else '(dynamic)' if extractor.config.thinking_budget == -1 else f'(limit {extractor.config.thinking_budget} tokens)'}")
    if extractor.topic_context:
        logger.info(f"Topic:     {extractor.topic_context}")
    logger.info(f"{'='*60}\n")
    
    # Collect all requests from all JSON documents
    all_requests = []
    doc_count = 0
    original_article_count = 0  # Actual articles before chunking
    chunk_count = 0  # Chunks/requests after chunking
    
    for file_path in sorted(json_files):
        logger.info(f"📄 Scanning: {file_path.name}")
        
        with open(file_path, 'r', encoding='utf-8') as f:
            document = json.load(f)
        
        doc_count += 1
        law_name = document.get('law_metadata', {}).get('law_name', file_path.stem)
        doc_id = file_path.stem
        
        # Count original articles in this document
        doc_articles = 0
        for chapter in document.get('chapters', []):
            for article in chapter.get('articles', []):
                full_content = article.get('full_content', '')
                if full_content and len(full_content) >= 50:
                    doc_articles += 1
        original_article_count += doc_articles
        
        # Generate requests (may be chunked)
        doc_requests = 0
        for request in extractor.generate_article_requests(document, law_name, doc_id):
            all_requests.append(request)
            chunk_count += 1
            doc_requests += 1
        
        logger.info(f"   → {doc_articles} articles → {doc_requests} requests (chunks)")
    
    if not all_requests:
        logger.warning("⚠️  No requests generated!")
        return {}
    
    # Estimate cost
    stats = extractor.estimate_batch_cost(all_requests, job_name)
    stats.documents_count = doc_count
    stats.original_articles_count = original_article_count
    stats.chunks_count = chunk_count
    
    # Split into batches if needed
    max_per_batch = extractor.config.max_requests_per_batch
    batches = []
    for i in range(0, len(all_requests), max_per_batch):
        batches.append(all_requests[i:i + max_per_batch])
    
    # Save JSONL files locally + metadata index for step4 reverse-mapping
    batch_dir.mkdir(parents=True, exist_ok=True)
    jsonl_files = []
    
    # Build metadata index: maps (part_file, line_index) → metadata
    # This allows step4 to map batch output directly to source metadata
    # instead of fragile regex parsing from prompt text
    metadata_index = []
    global_request_idx = 0
    
    for i, batch_requests in enumerate(batches, 1):
        if len(batches) > 1:
            file_name = f"{job_name}_part{i}.jsonl"
        else:
            file_name = f"{job_name}.jsonl"
        
        jsonl_path = batch_dir / file_name
        
        if jsonl_path.exists() and not force:
            logger.info(f"⏭️  JSONL exists: {jsonl_path.name} (use --force to overwrite)")
            jsonl_files.append(jsonl_path)
            # Still collect metadata for index
            for req in batch_requests:
                meta = req.get('_metadata', {})
                metadata_index.append({
                    'index': global_request_idx,
                    'part_file': file_name,
                    'line_in_part': global_request_idx - (i - 1) * max_per_batch,
                    'article_number': meta.get('article_number', ''),
                    'article_title': meta.get('article_title', ''),
                    'law_name': meta.get('law_name', ''),
                    'chapter_name': meta.get('chapter_name', ''),
                    'chunk_index': meta.get('chunk_index', 0),
                    'total_chunks': meta.get('total_chunks', 1),
                    'batch_key': meta.get('batch_key', ''),
                })
                global_request_idx += 1
            continue
        
        # Write JSONL (remove internal metadata fields starting with _)
        line_in_part = 0
        with open(jsonl_path, 'w', encoding='utf-8') as f:
            for req in batch_requests:
                clean_req = {k: v for k, v in req.items() if not k.startswith('_')}
                f.write(json.dumps(clean_req, ensure_ascii=False) + "\n")
                
                # Collect metadata for index
                meta = req.get('_metadata', {})
                metadata_index.append({
                    'index': global_request_idx,
                    'part_file': file_name,
                    'line_in_part': line_in_part,
                    'article_number': meta.get('article_number', ''),
                    'article_title': meta.get('article_title', ''),
                    'law_name': meta.get('law_name', ''),
                    'chapter_name': meta.get('chapter_name', ''),
                    'chunk_index': meta.get('chunk_index', 0),
                    'total_chunks': meta.get('total_chunks', 1),
                    'batch_key': meta.get('batch_key', ''),
                })
                global_request_idx += 1
                line_in_part += 1
        
        jsonl_files.append(jsonl_path)
        logger.info(f"📁 Saved JSONL: {jsonl_path.name} ({len(batch_requests)} requests)")
    
    # Save metadata index
    metadata_index_path = batch_dir / f"{job_name}_metadata_index.json"
    with open(metadata_index_path, 'w', encoding='utf-8') as f:
        json.dump({
            'job_name': job_name,
            'total_requests': len(metadata_index),
            'created_at': datetime.now().isoformat(),
            'requests': metadata_index,
        }, f, ensure_ascii=False, indent=2)
    logger.info(f"📁 Saved metadata index: {metadata_index_path.name} ({len(metadata_index)} entries)")
    
    # Save statistics
    stats_path = batch_dir / f"{job_name}_stats.json"
    stats_dict = stats.to_dict() if hasattr(stats, 'to_dict') else {
        "job_name": job_name,
        "documents_count": doc_count,
        "original_articles_count": original_article_count,
        "chunks_count": chunk_count,
        "total_requests": len(all_requests),
        "total_input_tokens": stats.total_input_tokens,
        "estimated_output_tokens": stats.estimated_output_tokens,
        "estimated_cost_usd": stats.estimated_cost_usd,
    }
    stats_dict["jsonl_files"] = [str(f.name) for f in jsonl_files]
    stats_dict["metadata_index_file"] = str(metadata_index_path.name)
    stats_dict["created_at"] = datetime.now().isoformat()
    
    with open(stats_path, 'w', encoding='utf-8') as f:
        json.dump(stats_dict, f, ensure_ascii=False, indent=2)
    
    logger.info(f"📁 Saved stats: {stats_path.name}")
    
    # Show summary
    print(f"\n{'='*60}")
    print(f"📊 BATCH PREPARATION COMPLETE")
    print(f"{'='*60}")
    print(f"")
    print(f"Job Name:         {job_name}")
    print(f"Documents:        {doc_count}")
    print(f"Original Articles:{original_article_count}")
    print(f"Chunks:           {chunk_count}")
    print(f"Batch Requests:   {len(all_requests)}")
    print(f"JSONL Files:      {len(jsonl_files)}")
    print(f"")
    
    for jf in jsonl_files:
        size_kb = jf.stat().st_size / 1024
        print(f"  📄 {jf.name} ({size_kb:.1f} KB)")
    
    print(f"")
    print(f"Input Tokens:     {stats.total_input_tokens:,}")
    print(f"Est. Output:      {stats.estimated_output_tokens:,}")
    print(f"💰 ESTIMATED COST: ${stats.estimated_cost_usd:.4f}")
    print(f"")
    print(f"{'='*60}")
    print(f"\n📝 Next step: Submit the batch job with:")
    print(f"   python scripts/step3b_submit_batch.py --job {job_name}")
    print(f"")
    print(f"   Or review JSONL first:")
    print(f"   head -1 {jsonl_files[0]} | python -m json.tool")
    print(f"{'='*60}")
    
    return {
        "job_name": job_name,
        "jsonl_files": [str(f) for f in jsonl_files],
        "stats_file": str(stats_path),
        "documents": doc_count,
        "original_articles": original_article_count,
        "chunks": chunk_count,
        "requests": len(all_requests),
        "estimated_cost_usd": stats.estimated_cost_usd,
    }


# ==================== CLI ====================

def main():
    parser = argparse.ArgumentParser(
        description="Step 3a: Prepare batch input files (JSONL + cost estimate)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python scripts/step3a_prepare_batch.py
  python scripts/step3a_prepare_batch.py --prefix edu_extract
  python scripts/step3a_prepare_batch.py --topic "giáo dục, đào tạo"
  python scripts/step3a_prepare_batch.py --force
        """
    )
    
    parser.add_argument(
        "--input", "-i",
        help="Input JSON directory (default: data/inputs-append/)",
        default=str(DEFAULT_INPUT_DIR),
    )
    parser.add_argument(
        "--output", "-o",
        help="Output JSONL directory (default: data/batch_inputs/)",
        default=str(DEFAULT_BATCH_DIR),
    )
    parser.add_argument(
        "--prefix",
        help="Job name prefix (default: legal_extract)",
        default="legal_extract",
    )
    parser.add_argument(
        "--topic",
        help="Topic context for extraction prompts",
        default=None,
    )
    parser.add_argument(
        "--mode",
        choices=["full", "no-desc"],
        help="Extraction mode: full / no-desc (40%% token savings)",
        default="no-desc",
    )
    parser.add_argument(
        "--thinking-budget",
        type=int,
        default=0,
        help="Thinking token budget: 0=disabled (default, saves cost), -1=dynamic, 1-24576=limit",
    )
    parser.add_argument(
        "--force", "-f",
        action="store_true",
        help="Force regenerate JSONL (overwrite existing)",
    )
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Verbose logging",
    )
    
    args = parser.parse_args()
    
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)
    
    extraction_mode = ExtractionMode.NO_DESCRIPTION if args.mode == "no-desc" else ExtractionMode.WITH_DESCRIPTION
    
    # Create config with thinking budget
    config = BatchConfig(thinking_budget=args.thinking_budget)
    
    extractor = BatchExtractor(
        config=config,
        extraction_mode=extraction_mode,
        topic_context=args.topic,
    )
    
    logger.info(f"💭 Thinking budget: {args.thinking_budget} {'(disabled)' if args.thinking_budget == 0 else '(dynamic)' if args.thinking_budget == -1 else f'(limit {args.thinking_budget} tokens)'}")
    
    input_dir = Path(args.input)
    batch_dir = Path(args.output)
    
    if not input_dir.exists():
        logger.error(f"Input directory not found: {input_dir}")
        sys.exit(1)
    
    result = prepare_batch_files(
        input_dir=input_dir,
        batch_dir=batch_dir,
        extractor=extractor,
        job_prefix=args.prefix,
        force=args.force,
    )
    
    if result:
        # Save result summary for step3b to pick up
        summary_path = batch_dir / f"{result['job_name']}_ready.json"
        with open(summary_path, 'w', encoding='utf-8') as f:
            json.dump(result, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
