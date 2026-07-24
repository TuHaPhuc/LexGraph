#!/usr/bin/env python
"""
Step 3: Create Batch Job for Entity Extraction
==============================================
Create and submit Vertex AI batch job to extract entities and relationships
from parsed JSON documents.

This step:
1. Loads JSON files from data/inputs-append/
2. Generates extraction prompts for each article (with semantic chunking)
3. Estimates cost before submission
4. Submits batch job to Vertex AI
5. Saves job info and statistics

Input:  data/inputs-append/*.json
Output: data/batch_inputs/{job_name}.jsonl + {job_name}_stats.json

Usage:
    # Create batch job from all JSON files
    python scripts/step3_create_batch.py
    
    # Estimate cost only (no submission)
    python scripts/step3_create_batch.py --estimate-only
    
    # Require confirmation before submit
    python scripts/step3_create_batch.py --confirm
    
    # Custom job prefix
    python scripts/step3_create_batch.py --prefix edu_extract
    
    # With topic context
    python scripts/step3_create_batch.py --topic "giáo dục, đào tạo, nghề nghiệp"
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

def estimate_batch_cost(
    input_dir: Path,
    extractor: BatchExtractor,
) -> None:
    """
    Estimate batch job cost without submitting.
    
    Args:
        input_dir: Directory containing JSON files
        extractor: BatchExtractor instance
    """
    json_files = list(input_dir.glob("*.json"))
    json_files = [f for f in json_files if not f.name.startswith('_')]
    
    if not json_files:
        logger.warning(f"⚠️  No JSON files found in: {input_dir}")
        return
    
    logger.info(f"\n{'='*60}")
    logger.info(f"Batch Cost Estimation")
    logger.info(f"{'='*60}")
    logger.info(f"Input: {input_dir}")
    logger.info(f"Files: {len(json_files)}")
    logger.info(f"{'='*60}\n")
    
    # Collect all requests (without submitting)
    all_requests = []
    doc_count = 0
    article_count = 0
    
    for file_path in sorted(json_files):
        logger.info(f"📄 Scanning: {file_path.name}")
        
        with open(file_path, 'r', encoding='utf-8') as f:
            document = json.load(f)
        
        doc_count += 1
        law_name = document.get('law_metadata', {}).get('law_name', file_path.stem)
        doc_id = file_path.stem
        
        for request in extractor.generate_article_requests(document, law_name, doc_id):
            all_requests.append(request)
            article_count += 1
    
    if not all_requests:
        logger.warning("No requests generated!")
        return
    
    # Calculate estimate
    stats = extractor.estimate_batch_cost(all_requests, "estimate")
    stats.documents_count = doc_count
    stats.articles_count = article_count
    
    # Show detailed breakdown
    print(f"\n{'='*60}")
    print(f"📊 COST ESTIMATION")
    print(f"{'='*60}")
    print(f"")
    print(f"Documents:        {stats.documents_count}")
    print(f"Articles:         {stats.articles_count}")
    print(f"Batch Requests:   {stats.total_requests}")
    print(f"")
    print(f"Input Tokens:     {stats.total_input_tokens:,}")
    print(f"Est. Output:      {stats.estimated_output_tokens:,}")
    print(f"")
    print(f"💰 ESTIMATED COST: ${stats.estimated_cost_usd:.4f}")
    print(f"")
    print(f"Pricing (Batch API - 50% discount):")
    print(f"  Input:  ${stats.INPUT_PRICE_PER_1M}/1M tokens")
    print(f"  Output: ${stats.OUTPUT_PRICE_PER_1M}/1M tokens")
    print(f"  Model:  gemini-2.5-flash")
    print(f"{'='*60}")


def create_batch_job(
    input_dir: Path,
    extractor: BatchExtractor,
    job_prefix: str = "legal_extract",
    confirm: bool = False,
) -> dict:
    """
    Create and submit batch job.
    
    Args:
        input_dir: Directory containing JSON files
        extractor: BatchExtractor instance
        job_prefix: Prefix for job name
        confirm: Require user confirmation
        
    Returns:
        Submission result dict
    """
    json_files = list(input_dir.glob("*.json"))
    json_files = [f for f in json_files if not f.name.startswith('_')]
    
    if not json_files:
        logger.warning(f"⚠️  No JSON files found in: {input_dir}")
        return {}
    
    logger.info(f"\n{'='*60}")
    logger.info(f"Step 3: Create Batch Job")
    logger.info(f"{'='*60}")
    logger.info(f"Input: {input_dir}")
    logger.info(f"Files: {len(json_files)}")
    logger.info(f"Prefix: {job_prefix}")
    logger.info(f"Mode: {extractor.extraction_mode.name}")
    if extractor.topic_context:
        logger.info(f"Topic: {extractor.topic_context}")
    logger.info(f"{'='*60}\n")
    
    # First, show cost estimate
    all_requests = []
    for file_path in sorted(json_files):
        with open(file_path, 'r', encoding='utf-8') as f:
            document = json.load(f)
        law_name = document.get('law_metadata', {}).get('law_name', file_path.stem)
        doc_id = file_path.stem
        for request in extractor.generate_article_requests(document, law_name, doc_id):
            all_requests.append(request)
    
    stats = extractor.estimate_batch_cost(all_requests, "preview")
    print(f"\n{stats.summary()}\n")
    
    if confirm:
        response = input(f"\n❓ Submit batch job? (y/N): ")
        if response.lower() != 'y':
            logger.info("Cancelled by user")
            return {}
    
    # Submit the job
    logger.info("\n🚀 Submitting batch job...")
    
    result = extractor.create_batch_job_from_json(
        input_path=str(input_dir),
        job_prefix=job_prefix,
        skip_processed=True,
    )
    
    # Show result
    print(f"\n{'='*60}")
    print(f"✅ BATCH JOB SUBMITTED")
    print(f"{'='*60}")
    print(f"")
    print(f"Documents:  {result.total_documents}")
    print(f"Articles:   {result.total_articles}")
    print(f"Requests:   {result.total_requests}")
    print(f"Jobs:       {len(result.jobs)}")
    print(f"")
    
    for job in result.jobs:
        print(f"Job: {job.display_name}")
        print(f"  Name:     {job.name}")
        print(f"  State:    {job.state}")
        print(f"  Input:    {job.input_uri}")
        print(f"  Output:   {job.output_uri}")
        print(f"  Requests: {job.total_requests}")
        print(f"")
    
    if result.statistics:
        print(f"💰 Estimated Cost: ${result.statistics.estimated_cost_usd:.4f}")
    
    print(f"{'='*60}")
    print(f"\n📝 Next step: Monitor job status with:")
    print(f"   python scripts/step4_download_parse.py --job {result.jobs[0].name if result.jobs else 'JOB_NAME'}")
    
    return result.to_dict()


# ==================== CLI ====================

def main():
    parser = argparse.ArgumentParser(
        description="Step 3: Create batch job for entity extraction",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python scripts/step3_create_batch.py
  python scripts/step3_create_batch.py --estimate-only
  python scripts/step3_create_batch.py --confirm
  python scripts/step3_create_batch.py --prefix edu_extract --topic "giáo dục"
        """
    )
    
    parser.add_argument(
        "--input", "-i",
        help="Input JSON directory",
        default=str(DEFAULT_INPUT_DIR),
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
        help="Extraction mode: full (with descriptions) or no-desc (40%% token savings)",
        default="no-desc",
    )
    parser.add_argument(
        "--estimate-only",
        action="store_true",
        help="Only show cost estimate, don't submit",
    )
    parser.add_argument(
        "--confirm",
        action="store_true",
        help="Require confirmation before submit",
    )
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Verbose logging",
    )
    
    args = parser.parse_args()
    
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)
    
    # Set extraction mode
    extraction_mode = ExtractionMode.NO_DESCRIPTION if args.mode == "no-desc" else ExtractionMode.WITH_DESCRIPTION
    
    # Initialize extractor
    extractor = BatchExtractor(
        extraction_mode=extraction_mode,
        topic_context=args.topic,
    )
    
    input_dir = Path(args.input)
    
    if not input_dir.exists():
        logger.error(f"Input directory not found: {input_dir}")
        sys.exit(1)
    
    if args.estimate_only:
        estimate_batch_cost(input_dir, extractor)
    else:
        create_batch_job(
            input_dir=input_dir,
            extractor=extractor,
            job_prefix=args.prefix,
            confirm=args.confirm,
        )


if __name__ == "__main__":
    main()
