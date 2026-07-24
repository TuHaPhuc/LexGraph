#!/usr/bin/env python
"""
Step 3b: Submit Batch Job to Vertex AI
======================================
Upload prepared JSONL to GCS and submit batch prediction job.

This step:
1. Reads JSONL file(s) prepared by step3a
2. Uploads to GCS bucket
3. Submits Vertex AI batch prediction job
4. Saves job info for step4 to monitor

Input:  data/batch_inputs/{job_name}.jsonl (from step3a)
Output: GCS batch job + data/batch_inputs/{job_name}_submitted.json

Usage:
    # Submit the latest prepared batch
    python scripts/step3b_submit_batch.py
    
    # Submit specific job by name
    python scripts/step3b_submit_batch.py --job legal_extract_20260302_010000
    
    # Submit specific JSONL file
    python scripts/step3b_submit_batch.py --jsonl data/batch_inputs/legal_extract_20260302.jsonl
    
    # Require confirmation
    python scripts/step3b_submit_batch.py --confirm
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

from google import genai
from google.genai import types
from google.cloud import storage

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


# ==================== Configuration ====================

DEFAULT_BATCH_DIR = PROJECT_ROOT / "data" / "batch_inputs"

# Must match BatchConfig in batch_extractor.py
PROJECT_ID = "project-cc522a37-361b-4c41-8c3"
LOCATION = "us-east1"
MODEL_ID = "gemini-2.5-flash"
GCS_BUCKET = "vertex-batch-storage-001"
GCS_INPUT_PREFIX = "input"
GCS_OUTPUT_PREFIX = "output"


# ==================== Helper Functions ====================

def find_latest_ready_job(batch_dir: Path) -> dict:
    """
    Find the most recent *_ready.json file from step3a.
    
    Returns:
        Job info dict or empty dict
    """
    ready_files = sorted(batch_dir.glob("*_ready.json"), reverse=True)
    
    if not ready_files:
        return {}
    
    with open(ready_files[0], 'r', encoding='utf-8') as f:
        return json.load(f)


def find_jsonl_for_job(batch_dir: Path, job_name: str) -> list:
    """Find JSONL files for a given job name"""
    # Try exact match
    exact = batch_dir / f"{job_name}.jsonl"
    if exact.exists():
        return [exact]
    
    # Try multi-part
    parts = sorted(batch_dir.glob(f"{job_name}_part*.jsonl"))
    if parts:
        return parts
    
    return []


def upload_to_gcs(local_path: Path, bucket_name: str, blob_prefix: str) -> str:
    """
    Upload file to GCS.
    
    Args:
        local_path: Local file path
        bucket_name: GCS bucket name
        blob_prefix: Prefix path in bucket
        
    Returns:
        GCS URI (gs://bucket/path)
    """
    storage_client = storage.Client(project=PROJECT_ID)
    bucket = storage_client.bucket(bucket_name)
    
    blob_name = f"{blob_prefix}/{local_path.name}"
    blob = bucket.blob(blob_name)
    blob.upload_from_filename(str(local_path), content_type="application/jsonl")
    
    gcs_uri = f"gs://{bucket_name}/{blob_name}"
    logger.info(f"  ☁️  Uploaded: {gcs_uri}")
    
    return gcs_uri


def submit_batch_job(
    jsonl_path: Path,
    job_name: str,
    confirm: bool = False,
) -> dict:
    """
    Upload JSONL to GCS and submit Vertex AI batch job.
    
    Args:
        jsonl_path: Path to local JSONL file
        job_name: Display name for the batch job
        confirm: Ask for confirmation before submit
        
    Returns:
        Job result dict
    """
    # Count requests in JSONL
    with open(jsonl_path, 'r', encoding='utf-8') as f:
        request_count = sum(1 for _ in f)
    
    file_size_mb = jsonl_path.stat().st_size / (1024 * 1024)
    
    print(f"\n{'='*60}")
    print(f"📤 BATCH JOB SUBMISSION")
    print(f"{'='*60}")
    print(f"")
    print(f"Job Name:    {job_name}")
    print(f"JSONL File:  {jsonl_path.name}")
    print(f"Requests:    {request_count}")
    print(f"File Size:   {file_size_mb:.2f} MB")
    print(f"Model:       {MODEL_ID}")
    print(f"GCS Bucket:  {GCS_BUCKET}")
    print(f"{'='*60}")
    
    if confirm:
        response = input(f"\n❓ Submit batch job? (y/N): ")
        if response.lower() != 'y':
            logger.info("❌ Cancelled by user")
            return {}
    
    # Step 1: Upload JSONL to GCS
    logger.info(f"\n🚀 Step 1/2: Uploading to GCS...")
    input_uri = upload_to_gcs(jsonl_path, GCS_BUCKET, GCS_INPUT_PREFIX)
    output_uri = f"gs://{GCS_BUCKET}/{GCS_OUTPUT_PREFIX}/{job_name}/"
    
    # Step 2: Submit batch job
    logger.info(f"🚀 Step 2/2: Submitting batch job...")
    
    client = genai.Client(
        vertexai=True,
        project=PROJECT_ID,
        location=LOCATION,
    )
    
    batch_job = client.batches.create(
        model=MODEL_ID,
        src=input_uri,
        config=types.CreateBatchJobConfig(
            display_name=job_name,
            dest=output_uri,
        )
    )
    
    job_result = {
        "name": batch_job.name,
        "display_name": job_name,
        "state": str(batch_job.state),
        "input_uri": input_uri,
        "output_uri": output_uri,
        "created_at": datetime.now().isoformat(),
        "total_requests": request_count,
        "model": MODEL_ID,
        "jsonl_file": str(jsonl_path.name),
    }
    
    print(f"\n{'='*60}")
    print(f"✅ BATCH JOB SUBMITTED SUCCESSFULLY")
    print(f"{'='*60}")
    print(f"")
    print(f"Job Name:    {batch_job.name}")
    print(f"Display:     {job_name}")
    print(f"State:       {batch_job.state}")
    print(f"Input:       {input_uri}")
    print(f"Output:      {output_uri}")
    print(f"Requests:    {request_count}")
    print(f"")
    print(f"{'='*60}")
    print(f"\n📝 Next step: Monitor and download results with:")
    print(f"   python scripts/step4_download_parse.py --job {batch_job.name}")
    print(f"{'='*60}")
    
    return job_result


# ==================== CLI ====================

def main():
    parser = argparse.ArgumentParser(
        description="Step 3b: Submit batch job to Vertex AI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python scripts/step3b_submit_batch.py
  python scripts/step3b_submit_batch.py --job legal_extract_20260302_010000
  python scripts/step3b_submit_batch.py --jsonl data/batch_inputs/my_batch.jsonl
  python scripts/step3b_submit_batch.py --confirm
        """
    )
    
    parser.add_argument(
        "--job",
        help="Job name from step3a (finds matching JSONL automatically)",
    )
    parser.add_argument(
        "--jsonl",
        help="Direct path to JSONL file to submit",
    )
    parser.add_argument(
        "--batch-dir",
        help="Batch directory (default: data/batch_inputs/)",
        default=str(DEFAULT_BATCH_DIR),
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
    
    batch_dir = Path(args.batch_dir)
    
    # Determine which JSONL to submit
    if args.jsonl:
        # Direct JSONL path
        jsonl_path = Path(args.jsonl)
        if not jsonl_path.exists():
            logger.error(f"JSONL file not found: {jsonl_path}")
            sys.exit(1)
        jsonl_files = [jsonl_path]
        job_name = jsonl_path.stem
        
    elif args.job:
        # Find JSONL by job name
        jsonl_files = find_jsonl_for_job(batch_dir, args.job)
        if not jsonl_files:
            logger.error(f"No JSONL files found for job: {args.job}")
            logger.info(f"  Looking in: {batch_dir}")
            logger.info(f"  Available: {[f.name for f in batch_dir.glob('*.jsonl')]}")
            sys.exit(1)
        job_name = args.job
        
    else:
        # Auto-detect latest ready job
        ready_info = find_latest_ready_job(batch_dir)
        if not ready_info:
            logger.error("No prepared batch found. Run step3a_prepare_batch.py first!")
            sys.exit(1)
        
        job_name = ready_info.get("job_name", "")
        jsonl_files = find_jsonl_for_job(batch_dir, job_name)
        
        if not jsonl_files:
            # Try from the ready info
            jsonl_paths = ready_info.get("jsonl_files", [])
            jsonl_files = [Path(p) for p in jsonl_paths if Path(p).exists()]
        
        if not jsonl_files:
            logger.error(f"JSONL files not found for job: {job_name}")
            sys.exit(1)
        
        print(f"\n🔍 Auto-detected latest prepared batch: {job_name}")
        print(f"   Documents: {ready_info.get('documents', '?')}")
        print(f"   Requests:  {ready_info.get('requests', '?')}")
        print(f"   Est. Cost: ${ready_info.get('estimated_cost_usd', 0):.4f}")
    
    # Submit each JSONL (usually just one)
    all_results = []
    
    for i, jsonl_path in enumerate(jsonl_files, 1):
        if len(jsonl_files) > 1:
            part_name = f"{job_name}_part{i}"
        else:
            part_name = job_name
        
        result = submit_batch_job(
            jsonl_path=jsonl_path,
            job_name=part_name,
            confirm=args.confirm,
        )
        
        if result:
            all_results.append(result)
    
    # Save submission record
    if all_results:
        submitted_path = batch_dir / f"{job_name}_submitted.json"
        with open(submitted_path, 'w', encoding='utf-8') as f:
            json.dump({
                "job_name": job_name,
                "submitted_at": datetime.now().isoformat(),
                "jobs": all_results,
            }, f, ensure_ascii=False, indent=2)
        
        logger.info(f"\n📁 Submission record: {submitted_path.name}")


if __name__ == "__main__":
    main()
