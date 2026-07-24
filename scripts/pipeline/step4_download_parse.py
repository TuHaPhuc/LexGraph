#!/usr/bin/env python
"""
Step 4: Download and Parse Batch Results
========================================
Download batch job results from GCS, parse entities/relationships,
and calculate actual costs.

This step:
1. Checks batch job status (wait if still running)
2. Downloads output from GCS
3. Parses JSON responses to extract entities/relationships
4. Calculates actual token usage and cost
5. Saves parsed results and statistics

Input:  GCS bucket (batch output)
Output: data/batch_outputs/{job_name}_output.jsonl
        data/batch_outputs/{job_name}_parsed.json
        data/batch_outputs/{job_name}_results_stats.json

Usage:
    # Check status of a job
    python scripts/step4_download_parse.py --status --job projects/xxx/batches/xxx
    
    # Download and parse results
    python scripts/step4_download_parse.py --job projects/xxx/batches/xxx
    
    # Wait for job to complete, then download
    python scripts/step4_download_parse.py --job projects/xxx/batches/xxx --wait
    
    # List recent jobs
    python scripts/step4_download_parse.py --list
"""

import os
import sys
import json
import argparse
import logging
import time
import hashlib
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional, Any

# Add project root
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

# Set credentials
CREDENTIALS_PATH = PROJECT_ROOT / "config" / "application_default_credentials.json"
if CREDENTIALS_PATH.exists():
    os.environ.setdefault("GOOGLE_APPLICATION_CREDENTIALS", str(CREDENTIALS_PATH))

from utils.batch_extractor import BatchExtractor, BatchConfig

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


# ==================== Configuration ====================

DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "data" / "batch_outputs"
DEFAULT_BATCH_INPUT_DIR = PROJECT_ROOT / "data" / "batch_inputs"


# ==================== Metadata Index ====================

def find_metadata_index(batch_input_dir: Path) -> Optional[Dict[str, Any]]:
    """
    Find the most recent metadata index file from step3a.
    
    The metadata_index.json contains exact article/law/chapter info
    for every request, eliminating the need to regex-parse prompts.
    
    Returns:
        Loaded metadata index dict, or None if not found.
    """
    index_files = sorted(batch_input_dir.glob("*_metadata_index.json"), reverse=True)
    
    if not index_files:
        return None
    
    # Use the most recent one
    index_path = index_files[0]
    logger.info(f"📋 Found metadata index: {index_path.name}")
    
    try:
        with open(index_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        logger.warning(f"Failed to load metadata index: {e}")
        return None


def build_prompt_key(prompt_text: str) -> str:
    """
    Build a deterministic key from prompt text for matching
    batch output results to metadata index entries.
    """
    return hashlib.md5(prompt_text.encode()).hexdigest()[:16]


# ==================== Job Status ====================

def check_job_status(extractor: BatchExtractor, job_name: str) -> dict:
    """
    Check and display batch job status.
    
    Args:
        extractor: BatchExtractor instance
        job_name: Full job name
        
    Returns:
        Status dict
    """
    status = extractor.check_job_status(job_name)
    
    print(f"\n{'='*60}")
    print(f"📊 JOB STATUS")
    print(f"{'='*60}")
    print(f"")
    print(f"Name:  {status.get('name', 'N/A')}")
    print(f"State: {status.get('state', 'N/A')}")
    print(f"Model: {status.get('model', 'N/A')}")
    
    if 'completion_stats' in status:
        stats = status['completion_stats']
        print(f"")
        print(f"Progress:")
        print(f"  Total:     {stats.get('total', 0)}")
        print(f"  Completed: {stats.get('completed', 0)}")
        print(f"  Failed:    {stats.get('failed', 0)}")
    
    print(f"{'='*60}")
    
    return status


def wait_for_job(
    extractor: BatchExtractor,
    job_name: str,
    poll_interval: int = 60,
    max_wait: int = 86400,
) -> str:
    """
    Wait for a job to complete.
    
    Args:
        extractor: BatchExtractor instance
        job_name: Full job name
        poll_interval: Seconds between checks
        max_wait: Maximum wait time
        
    Returns:
        Final job state
    """
    logger.info(f"⏳ Waiting for job to complete...")
    logger.info(f"   Polling every {poll_interval}s (max {max_wait}s)")
    
    elapsed = 0
    while elapsed < max_wait:
        status = extractor.check_job_status(job_name)
        state = status.get('state', '')
        
        logger.info(f"   [{elapsed}s] State: {state}")
        
        if "SUCCEEDED" in state:
            logger.info("✅ Job completed successfully!")
            return state
        elif "FAILED" in state:
            logger.error("❌ Job failed!")
            return state
        elif "CANCELLED" in state:
            logger.warning("⚠️  Job was cancelled")
            return state
        
        time.sleep(poll_interval)
        elapsed += poll_interval
    
    logger.warning(f"⚠️  Timeout after {max_wait}s")
    return "TIMEOUT"


def list_recent_jobs(extractor: BatchExtractor, limit: int = 10):
    """
    List recent batch jobs.
    
    Args:
        extractor: BatchExtractor instance
        limit: Number of jobs to show
    """
    jobs = extractor.list_batch_jobs(limit=limit)
    
    print(f"\n{'='*60}")
    print(f"📋 RECENT BATCH JOBS ({len(jobs)})")
    print(f"{'='*60}")
    
    for job in jobs:
        state = job.get('state', 'UNKNOWN')
        name = job.get('name', 'N/A')
        
        # Color-code state
        if 'SUCCEEDED' in state:
            status_icon = '✅'
        elif 'FAILED' in state:
            status_icon = '❌'
        elif 'RUNNING' in state or 'PENDING' in state:
            status_icon = '⏳'
        else:
            status_icon = '❓'
        
        print(f"  {status_icon} {state:15} | {name}")
    
    print(f"{'='*60}")


# ==================== Download & Parse ====================

def download_and_parse(
    extractor: BatchExtractor,
    job_name: str,
    output_dir: Path,
    batch_input_dir: Path = DEFAULT_BATCH_INPUT_DIR,
) -> dict:
    """
    Download batch results and parse entities/relationships.
    
    Improved flow:
    1. Download raw JSONL from GCS
    2. Try to load metadata_index from step3a (exact metadata mapping)
    3. Parse LLM output → entities + relationships
    4. Attach source metadata from index (or fallback to prompt parsing)
    5. Validate: discard entities without id/name/entity_type
    6. Validate: discard relationships without source_id/target_id
    7. Ground-truth source_ids: guaranteed from metadata index
    8. Save clean _parsed.json ready for step5
    
    Args:
        extractor: BatchExtractor instance
        job_name: Full job name
        output_dir: Local output directory
        batch_input_dir: Directory with batch input JSONL + metadata index
        
    Returns:
        Summary dict
    """
    # Get job info to find output URI
    job = extractor.client.batches.get(name=job_name)
    output_dest = job.dest
    
    # Extract GCS URI from BatchJobDestination object
    if hasattr(output_dest, 'gcs_uri'):
        output_uri = output_dest.gcs_uri
    else:
        output_uri = str(output_dest) if output_dest else None
    
    if not output_uri:
        logger.error("No output URI found for job")
        return {}
    
    # Extract display name for local filename
    display_name = job_name.split('/')[-1] if '/' in job_name else job_name
    
    logger.info(f"\n{'='*60}")
    logger.info(f"Step 4: Download and Parse Results")
    logger.info(f"{'='*60}")
    logger.info(f"Job:    {job_name}")
    logger.info(f"Output: {output_uri}")
    logger.info(f"{'='*60}\n")
    
    # ── Load metadata index from step3a ──────────────────────────────
    metadata_index = find_metadata_index(batch_input_dir)
    index_lookup = {}
    if metadata_index:
        # Build lookup by request index
        for entry in metadata_index.get('requests', []):
            idx = entry.get('index', -1)
            index_lookup[idx] = entry
        logger.info(f"📋 Metadata index loaded: {len(index_lookup)} entries")
    else:
        logger.warning("⚠️  No metadata index found — falling back to prompt parsing")
        logger.warning("   Run step3a with latest code to generate metadata_index.json")
    
    # ── Download results ─────────────────────────────────────────────
    logger.info("📥 Downloading results from GCS...")
    results = extractor.download_batch_results(
        output_uri=output_uri,
        local_dir=str(output_dir),
        job_name=display_name,
    )
    
    if not results:
        logger.warning("No results downloaded!")
        return {}
    
    logger.info(f"   Downloaded {len(results)} results")
    
    # ── Parse + validate with metadata index ─────────────────────────
    logger.info("🔍 Parsing entities and relationships...")
    
    parsed_results = []
    validation_stats = {
        "total_responses": len(results),
        "parse_success": 0,
        "parse_fail": 0,
        "entities_raw": 0,
        "entities_valid": 0,
        "entities_no_id": 0,
        "entities_no_name": 0,
        "entities_no_type": 0,
        "relationships_raw": 0,
        "relationships_valid": 0,
        "relationships_no_src": 0,
        "relationships_no_tgt": 0,
        "relationships_no_type": 0,
        "metadata_from_index": 0,
        "metadata_from_prompt": 0,
    }
    
    # Token stats for cost calculation
    total_input_tokens = 0
    total_output_tokens = 0
    total_thinking_tokens = 0
    
    for result_idx, result in enumerate(results):
        # Token usage
        response = result.get('response', {})
        usage = response.get('usageMetadata', {})
        total_input_tokens += usage.get('promptTokenCount', 0)
        total_output_tokens += usage.get('candidatesTokenCount', 0)
        total_thinking_tokens += usage.get('thoughtsTokenCount', 0)
        
        # ── Get source metadata ─────────────────────────────────────
        # Priority: metadata index (exact) > prompt parsing (regex, fragile)
        source_metadata = None
        if result_idx in index_lookup:
            meta = index_lookup[result_idx]
            source_metadata = {
                'law_name': meta.get('law_name', ''),
                'chapter': meta.get('chapter_name', ''),
                'article_number': meta.get('article_number', ''),
                'article_title': meta.get('article_title', ''),
            }
            validation_stats["metadata_from_index"] += 1
        else:
            # Fallback: parse from prompt text
            request = result.get('request', {})
            contents = request.get('contents', [])
            prompt_text = ''
            if contents:
                parts = contents[0].get('parts', [])
                if parts:
                    prompt_text = parts[0].get('text', '')
            source_metadata = extractor._extract_metadata_from_prompt(prompt_text)
            validation_stats["metadata_from_prompt"] += 1
        
        # Build source_id string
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
        
        # ── Parse LLM response ──────────────────────────────────────
        try:
            candidates = response.get('candidates', [])
            if not candidates:
                validation_stats["parse_fail"] += 1
                continue
            
            content = candidates[0].get('content', {})
            parts = content.get('parts', [])
            if not parts:
                validation_stats["parse_fail"] += 1
                continue
            
            text = parts[0].get('text', '')
            
            # Parse delimiter format
            if '<|#|>' in text:
                data = extractor._parse_delimiter_format(text)
            else:
                clean_text = extractor._clean_response_text(text)
                if clean_text:
                    data = json.loads(clean_text)
                else:
                    data = {'entities': [], 'relationships': []}
            
            raw_entities = data.get('entities', [])
            raw_relationships = data.get('relationships', [])
            
            validation_stats["entities_raw"] += len(raw_entities)
            validation_stats["relationships_raw"] += len(raw_relationships)
            
            # ── Validate entities ────────────────────────────────────
            entity_type_map = {}  # name → type
            entities = []
            for ent in raw_entities:
                ent_name = ent.get('name', '').strip()
                ent_type = (ent.get('type', '') or ent.get('entity_type', '')).strip().upper()
                
                # Validate required fields
                if not ent_name or len(ent_name) < 2:
                    validation_stats["entities_no_name"] += 1
                    continue
                if not ent_type:
                    validation_stats["entities_no_type"] += 1
                    continue
                
                # Generate deterministic ID
                ent_id = hashlib.md5(
                    f"{ent_name}_{ent_type}".encode()
                ).hexdigest()[:12]
                
                entity_type_map[ent_name] = ent_type
                
                entities.append({
                    'id': ent_id,
                    'name': ent_name,
                    'entity_type': ent_type,
                    'description': ent.get('description', ''),
                    'source_ids': source_ids_list,
                })
                validation_stats["entities_valid"] += 1
            
            # ── Validate relationships ───────────────────────────────
            relationships = []
            valid_entity_names = set(entity_type_map.keys())
            
            for rel in raw_relationships:
                src_name = rel.get('source', '').strip()
                tgt_name = rel.get('target', '').strip()
                rel_type = (rel.get('relation', '') or rel.get('relation_type', '')).strip()
                
                if not src_name or src_name not in valid_entity_names:
                    validation_stats["relationships_no_src"] += 1
                    continue
                if not tgt_name or tgt_name not in valid_entity_names:
                    validation_stats["relationships_no_tgt"] += 1
                    continue
                if not rel_type:
                    validation_stats["relationships_no_type"] += 1
                    continue
                
                # Same entity → skip
                if src_name == tgt_name:
                    continue
                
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
                    'relation_type': rel_type,
                    'description': rel.get('description', ''),
                    'keywords': [rel_type],
                    'source_ids': source_ids_list,
                    'weight': 1.0,
                })
                validation_stats["relationships_valid"] += 1
            
            if entities:
                validation_stats["parse_success"] += 1
                parsed_results.append({
                    'entities': entities,
                    'relationships': relationships,
                    'source': source_metadata,
                })
        
        except (json.JSONDecodeError, KeyError, IndexError) as e:
            validation_stats["parse_fail"] += 1
            logger.debug(f"Parse error at result {result_idx}: {e}")
    
    # ── Save parsed results ──────────────────────────────────────────
    total_entities = sum(len(r.get('entities', [])) for r in parsed_results)
    total_relationships = sum(len(r.get('relationships', [])) for r in parsed_results)
    
    parsed_file = output_dir / f"{display_name}_parsed.json"
    with open(parsed_file, 'w', encoding='utf-8') as f:
        json.dump({
            "job_name": display_name,
            "parsed_at": datetime.now().isoformat(),
            "summary": {
                "total_results": len(results),
                "successful_parses": validation_stats["parse_success"],
                "total_entities": total_entities,
                "total_relationships": total_relationships,
            },
            "validation": validation_stats,
            "results": parsed_results,
        }, f, ensure_ascii=False, indent=2)
    
    logger.info(f"   Saved: {parsed_file.name}")
    
    # ── Save statistics ──────────────────────────────────────────────
    # Build stats manually for cost calculation
    from utils.batch_extractor import BatchStatistics
    stats = BatchStatistics(job_name=display_name)
    stats.actual_input_tokens = total_input_tokens
    stats.actual_output_tokens = total_output_tokens
    stats.thinking_tokens = total_thinking_tokens
    stats.total_requests = len(results)
    stats.chunks_count = validation_stats["parse_success"]
    stats.calculate_actual_cost()
    extractor.save_batch_results_stats(stats, str(output_dir))
    
    # ── Summary ──────────────────────────────────────────────────────
    print(f"\n{'='*60}")
    print(f"✅ RESULTS SUMMARY")
    print(f"{'='*60}")
    print(f"")
    print(f"Total Results:     {len(results)}")
    print(f"Successful Parses: {validation_stats['parse_success']}")
    if validation_stats['parse_fail'] > 0:
        print(f"Failed Parses:     {validation_stats['parse_fail']}")
    print(f"Parse Rate:        {validation_stats['parse_success']/max(len(results),1)*100:.1f}%")
    print(f"")
    print(f"📋 Metadata Source:")
    print(f"   From index:  {validation_stats['metadata_from_index']}")
    print(f"   From prompt: {validation_stats['metadata_from_prompt']} {'(fallback)' if validation_stats['metadata_from_index'] > 0 else ''}")
    print(f"")
    print(f"📊 Extraction Results:")
    print(f"   Entities:      {total_entities:,} valid / {validation_stats['entities_raw']:,} raw")
    if validation_stats['entities_no_name'] or validation_stats['entities_no_type']:
        print(f"   Filtered:      {validation_stats['entities_no_name']} no name, {validation_stats['entities_no_type']} no type")
    print(f"   Relationships: {total_relationships:,} valid / {validation_stats['relationships_raw']:,} raw")
    if validation_stats['relationships_no_src'] or validation_stats['relationships_no_tgt']:
        print(f"   Filtered:      {validation_stats['relationships_no_src']} no src, {validation_stats['relationships_no_tgt']} no tgt, {validation_stats['relationships_no_type']} no type")
    print(f"")
    print(f"📈 Token Usage:")
    print(f"   Input:    {total_input_tokens:,}")
    print(f"   Output:   {total_output_tokens:,}")
    print(f"   Thinking: {total_thinking_tokens:,} (free)" if stats.thinking_tokens == 0 else f"   Thinking: {total_thinking_tokens:,}")
    print(f"")
    print(f"💰 ACTUAL COST: ${stats.actual_cost_usd:.4f}")
    print(f"{'='*60}")
    print(f"\n📁 Output files:")
    print(f"   {output_dir / f'{display_name}_output.jsonl'}")
    print(f"   {parsed_file}")
    print(f"   {output_dir / f'{display_name}_results_stats.json'}")
    print(f"\n📝 Next step: Load to Neo4j with:")
    print(f"   python scripts/step5_load_neo4j.py --input {parsed_file}")
    
    return {
        "job_name": display_name,
        "results_count": len(results),
        "parsed_count": validation_stats["parse_success"],
        "entities": total_entities,
        "relationships": total_relationships,
        "actual_cost": stats.actual_cost_usd,
        "validation": validation_stats,
    }


# ==================== CLI ====================

def main():
    parser = argparse.ArgumentParser(
        description="Step 4: Download and parse batch results",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python scripts/step4_download_parse.py --list
  python scripts/step4_download_parse.py --status --job projects/xxx/batches/xxx
  python scripts/step4_download_parse.py --job projects/xxx/batches/xxx
  python scripts/step4_download_parse.py --job projects/xxx/batches/xxx --wait
        """
    )
    
    parser.add_argument(
        "--job",
        help="Full batch job name (from step 3 output)",
    )
    parser.add_argument(
        "--output", "-o",
        help="Output directory for parsed results",
        default=str(DEFAULT_OUTPUT_DIR),
    )
    parser.add_argument(
        "--batch-input-dir",
        help="Directory containing batch input JSONL + metadata index (default: data/batch_inputs/)",
        default=str(DEFAULT_BATCH_INPUT_DIR),
    )
    parser.add_argument(
        "--status",
        action="store_true",
        help="Check job status only (no download)",
    )
    parser.add_argument(
        "--wait",
        action="store_true",
        help="Wait for job to complete before downloading",
    )
    parser.add_argument(
        "--poll-interval",
        type=int,
        default=60,
        help="Polling interval in seconds (for --wait)",
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="List recent batch jobs",
    )
    parser.add_argument(
        "-n",
        type=int,
        default=10,
        help="Number of jobs to list",
    )
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Verbose logging",
    )
    
    args = parser.parse_args()
    
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)
    
    # Initialize extractor
    extractor = BatchExtractor()
    
    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)
    
    if args.list:
        list_recent_jobs(extractor, limit=args.n)
        return
    
    if not args.job:
        logger.error("Please specify --job or use --list to see jobs")
        parser.print_help()
        sys.exit(1)
    
    if args.status:
        check_job_status(extractor, args.job)
        return
    
    if args.wait:
        state = wait_for_job(
            extractor=extractor,
            job_name=args.job,
            poll_interval=args.poll_interval,
        )
        if "SUCCEEDED" not in state:
            logger.error(f"Job did not succeed: {state}")
            sys.exit(1)
    
    # Download and parse
    download_and_parse(
        extractor=extractor,
        job_name=args.job,
        output_dir=output_dir,
        batch_input_dir=Path(args.batch_input_dir),
    )


if __name__ == "__main__":
    main()
