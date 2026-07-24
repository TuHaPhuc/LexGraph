#!/usr/bin/env python
"""
Master Pipeline Orchestrator
=============================
Single entry point to process legal PDF documents into Neo4j knowledge graph.

WORKFLOW:
  1. Drop PDFs into  data/uploads/pdf/
  2. Run:  python scripts/pipeline/run_pipeline.py
  3. Script automatically detects what each document needs and runs only required steps.

Smart processing:
  - Already in graph with entities → SKIP
  - Has metadata + parsed JSON + batch output but not in graph → step5 only (load)
  - Has metadata + parsed JSON but no batch output → step3 (batch) + step5
  - Has metadata but no parsed JSON → step2 + step3 + step5
  - No metadata → step1 (metadata) + step2 + step3 + step5

Usage:
    # Full automatic pipeline (recommended)
    python scripts/pipeline/run_pipeline.py

    # Scan only — show status of all documents
    python scripts/pipeline/run_pipeline.py --scan

    # Run specific step
    python scripts/pipeline/run_pipeline.py --step 1    # metadata only
    python scripts/pipeline/run_pipeline.py --step 2    # parse only
    python scripts/pipeline/run_pipeline.py --step 3    # batch prepare only
    python scripts/pipeline/run_pipeline.py --step 5    # load to neo4j only

    # Force reprocess all
    python scripts/pipeline/run_pipeline.py --force

    # Dry run (show what would be done)
    python scripts/pipeline/run_pipeline.py --dry-run
"""

import os
import sys
import json
import argparse
import logging
from pathlib import Path
from datetime import datetime
from typing import List, Dict

# Add project root
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

# Set credentials
from scripts.pipeline.pipeline_config import (
    PATHS, WORKSPACE, CREDENTIALS_PATH, PROJECT_ROOT,
    normalize_law_number, scan_all_documents, print_pipeline_status,
    DocStatus,
)

if CREDENTIALS_PATH.exists():
    os.environ.setdefault("GOOGLE_APPLICATION_CREDENTIALS", str(CREDENTIALS_PATH))

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


# ==================== Step Runners ====================

def run_step1_metadata(docs: Dict[str, DocStatus], force: bool = False, dry_run: bool = False) -> int:
    """
    Run step 1: Extract metadata from PDFs that don't have .meta.json yet.
    Strategy: Try vbpl.vn first (free + richer data), fallback to Gemini LLM.
    Returns number of files processed.
    """
    # Find PDFs needing metadata
    no_meta_docs = {k: v for k, v in docs.items() if k.startswith("_no_meta_")}
    
    # Also find PDFs with metadata but force=True
    if force:
        pdfs_to_process = [d.pdf_path for d in docs.values() if d.pdf_path]
    else:
        pdfs_to_process = [d.pdf_path for d in no_meta_docs.values() if d.pdf_path]
    
    if not pdfs_to_process:
        logger.info("✅ Step 1: No PDFs need metadata extraction")
        return 0
    
    logger.info(f"\n{'='*60}")
    logger.info(f"  STEP 1: Extract Metadata ({len(pdfs_to_process)} files)")
    logger.info(f"  Strategy: vbpl.vn first → Gemini fallback")
    logger.info(f"{'='*60}")
    
    if dry_run:
        for p in pdfs_to_process:
            logger.info(f"  [DRY RUN] Would process: {p.name}")
        return 0
    
    output_dir = PATHS["metadata_dir"]
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # Use step1_vbpl_metadata (vbpl.vn first, Gemini fallback)
    from scripts.pipeline.step1_vbpl_metadata import process_single_pdf
    from utils.vbpl_scraper import VBPLScraper
    
    scraper = VBPLScraper(delay=0.5)
    
    processed = 0
    stats = {"ok_vbpl": 0, "ok_gemini": 0, "failed": 0}
    try:
        for pdf_path in sorted(pdfs_to_process):
            try:
                result = process_single_pdf(
                    pdf_path=pdf_path,
                    output_dir=output_dir,
                    scraper=scraper,
                    force=force,
                    no_fallback=False,
                    dry_run=False,
                )
                status = result.get("status", "")
                if status == "ok-vbpl":
                    stats["ok_vbpl"] += 1
                    processed += 1
                elif status == "ok-gemini":
                    stats["ok_gemini"] += 1
                    processed += 1
                elif status.startswith("failed"):
                    stats["failed"] += 1
                    logger.error(f"  ❌ {pdf_path.name}: {status}")
                elif status in ("skip-exists", "skip-complete"):
                    processed += 1  # already has metadata
            except Exception as e:
                logger.error(f"  ❌ {pdf_path.name}: {e}")
                stats["failed"] += 1
    finally:
        scraper.close()
    
    logger.info(f"  ✅ Step 1 complete: {processed}/{len(pdfs_to_process)} processed")
    logger.info(f"     vbpl.vn: {stats['ok_vbpl']} | Gemini: {stats['ok_gemini']} | Failed: {stats['failed']}")
    return processed


def run_step2_parse(docs: Dict[str, DocStatus], force: bool = False, dry_run: bool = False) -> int:
    """
    Run step 2: Parse PDFs to JSON for documents that have metadata but no parsed JSON.
    Returns number of files processed.
    """
    to_parse = []
    for ln, doc in docs.items():
        if ln.startswith("_"):
            continue
        if doc.has_metadata and (not doc.has_parsed or force):
            if doc.pdf_path and doc.pdf_path.exists():
                to_parse.append(doc)
    
    if not to_parse:
        logger.info("✅ Step 2: No PDFs need parsing")
        return 0
    
    logger.info(f"\n{'='*60}")
    logger.info(f"  STEP 2: Parse PDFs to JSON ({len(to_parse)} files)")
    logger.info(f"{'='*60}")
    
    if dry_run:
        for doc in to_parse:
            logger.info(f"  [DRY RUN] Would parse: {doc.filename_stem} [{doc.law_number}]")
        return 0
    
    from scripts.pipeline.step2_pdf_to_json import parse_pdf_to_json
    
    output_dir = PATHS["parsed_dir"]
    metadata_dir = PATHS["metadata_dir"]
    output_dir.mkdir(parents=True, exist_ok=True)
    
    processed = 0
    for doc in sorted(to_parse, key=lambda d: d.filename_stem):
        try:
            result = parse_pdf_to_json(
                pdf_path=doc.pdf_path,
                output_dir=output_dir,
                metadata_dir=metadata_dir,
                force=force,
            )
            if result and result.exists():
                # Post-process: ensure law_name consistency with metadata
                _fix_parsed_law_name(result, doc)
                processed += 1
        except Exception as e:
            logger.error(f"  ❌ {doc.filename_stem}: {e}")
    
    logger.info(f"  ✅ Step 2 complete: {processed}/{len(to_parse)} processed")
    return processed


def _fix_parsed_law_name(parsed_path: Path, doc: DocStatus):
    """
    Ensure parsed JSON's law_name matches metadata (not ALL CAPS from PDF parser).
    This fixes the law_name inconsistency that caused source_id mismatches.
    """
    if not doc.meta_path or not doc.meta_path.exists():
        return
    
    try:
        with open(doc.meta_path) as f:
            meta = json.load(f).get("metadata", {})
        
        meta_law_name = meta.get("law_name", "")
        if not meta_law_name:
            return
        
        with open(parsed_path) as f:
            parsed = json.load(f)
        
        current_law_name = parsed.get("law_metadata", {}).get("law_name", "")
        
        # If they differ (e.g., CAPS vs proper case), prefer metadata's version
        if current_law_name and current_law_name.upper() == meta_law_name.upper() and current_law_name != meta_law_name:
            parsed["law_metadata"]["law_name"] = meta_law_name
            with open(parsed_path, 'w', encoding='utf-8') as f:
                json.dump(parsed, f, ensure_ascii=False, indent=2)
            logger.info(f"  🔧 Fixed law_name: '{current_law_name}' → '{meta_law_name}'")
    except Exception as e:
        logger.debug(f"  Could not fix law_name for {parsed_path.name}: {e}")


def run_step3_batch_prepare(docs: Dict[str, DocStatus], force: bool = False, dry_run: bool = False) -> dict:
    """
    Run step 3a: Prepare batch input JSONL for documents that need extraction.
    Only includes parsed JSONs that are NOT already in graph with entities.
    
    Returns dict with job_name and file list.
    """
    # Find docs that have parsed JSON but need batch extraction
    # Skip docs that already have batch output (they only need step5 load)
    to_batch = []
    for ln, doc in docs.items():
        if ln.startswith("_"):
            continue
        if doc.has_parsed and doc.parsed_path:
            if force or (not doc.in_batch_output and not doc.has_entities):
                to_batch.append(doc)
    
    if not to_batch:
        logger.info("✅ Step 3: No documents need batch extraction")
        return {}
    
    logger.info(f"\n{'='*60}")
    logger.info(f"  STEP 3: Prepare Batch Input ({len(to_batch)} documents)")
    logger.info(f"{'='*60}")
    
    for doc in to_batch:
        logger.info(f"  📄 {doc.filename_stem} [{doc.law_number}]")
    
    if dry_run:
        logger.info(f"  [DRY RUN] Would prepare batch for {len(to_batch)} documents")
        return {"dry_run": True, "count": len(to_batch)}
    
    # Create a temporary directory with symlinks to only the needed files
    # OR pass specific file list to batch extractor
    from utils.batch_extractor import BatchExtractor, BatchConfig, ExtractionMode
    
    config = BatchConfig(thinking_budget=0)
    extractor = BatchExtractor(
        config=config,
        extraction_mode=ExtractionMode.NO_DESCRIPTION,
    )
    
    batch_dir = PATHS["batch_input_dir"]
    batch_dir.mkdir(parents=True, exist_ok=True)
    
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    job_name = f"legal_extract_{timestamp}"
    
    # Collect all requests from selected files only
    all_requests = []
    doc_count = 0
    original_article_count = 0
    
    for doc in sorted(to_batch, key=lambda d: d.filename_stem):
        parsed_path = doc.parsed_path
        try:
            with open(parsed_path) as f:
                document = json.load(f)
            
            law_name = document.get("law_metadata", {}).get("law_name", parsed_path.stem)
            doc_id = parsed_path.stem
            doc_count += 1
            
            # Count articles
            for chapter in document.get("chapters", []):
                for article in chapter.get("articles", []):
                    if article.get("full_content", "") and len(article.get("full_content", "")) >= 50:
                        original_article_count += 1
            
            # Generate requests
            for request in extractor.generate_article_requests(document, law_name, doc_id):
                all_requests.append(request)
                
        except Exception as e:
            logger.error(f"  ❌ Error processing {parsed_path.name}: {e}")
    
    if not all_requests:
        logger.warning("  ⚠️ No batch requests generated")
        return {}
    
    # Estimate cost
    stats = extractor.estimate_batch_cost(all_requests, job_name)
    
    # Save JSONL
    max_per_batch = extractor.config.max_requests_per_batch
    batches = []
    for i in range(0, len(all_requests), max_per_batch):
        batches.append(all_requests[i:i + max_per_batch])
    
    jsonl_files = []
    metadata_index = []
    global_idx = 0
    
    for i, batch_requests in enumerate(batches, 1):
        if len(batches) > 1:
            file_name = f"{job_name}_part{i}.jsonl"
        else:
            file_name = f"{job_name}.jsonl"
        
        jsonl_path = batch_dir / file_name
        line_in_part = 0
        
        with open(jsonl_path, 'w', encoding='utf-8') as f:
            for req in batch_requests:
                clean_req = {k: v for k, v in req.items() if not k.startswith('_')}
                f.write(json.dumps(clean_req, ensure_ascii=False) + "\n")
                
                meta = req.get('_metadata', {})
                metadata_index.append({
                    'index': global_idx,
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
                global_idx += 1
                line_in_part += 1
        
        jsonl_files.append(jsonl_path)
        logger.info(f"  📁 Saved: {jsonl_path.name} ({len(batch_requests)} requests)")
    
    # Save metadata index
    metadata_index_path = batch_dir / f"{job_name}_metadata_index.json"
    with open(metadata_index_path, 'w', encoding='utf-8') as f:
        json.dump({
            'job_name': job_name,
            'total_requests': len(metadata_index),
            'created_at': datetime.now().isoformat(),
            'requests': metadata_index,
        }, f, ensure_ascii=False, indent=2)
    
    # Save ready file for step3b
    ready_info = {
        "job_name": job_name,
        "jsonl_files": [str(f) for f in jsonl_files],
        "metadata_index_file": str(metadata_index_path),
        "documents": doc_count,
        "original_articles": original_article_count,
        "requests": len(all_requests),
        "estimated_cost_usd": stats.estimated_cost_usd,
        "created_at": datetime.now().isoformat(),
    }
    
    ready_path = batch_dir / f"{job_name}_ready.json"
    with open(ready_path, 'w', encoding='utf-8') as f:
        json.dump(ready_info, f, ensure_ascii=False, indent=2)
    
    print(f"\n  {'='*55}")
    print(f"  📊 BATCH PREPARATION COMPLETE")
    print(f"  {'='*55}")
    print(f"  Job:       {job_name}")
    print(f"  Documents: {doc_count}")
    print(f"  Articles:  {original_article_count}")
    print(f"  Requests:  {len(all_requests)}")
    print(f"  💰 Cost:   ${stats.estimated_cost_usd:.4f}")
    print(f"  {'='*55}")
    print(f"\n  📝 Next: Submit batch job:")
    print(f"     python scripts/pipeline/step3b_submit_batch.py --job {job_name}")
    
    return ready_info


def run_step5_load(docs: Dict[str, DocStatus], force: bool = False, dry_run: bool = False) -> int:
    """
    Run step 5: Load extracted entities to Neo4j.
    Only loads documents that have batch output but are not yet in graph.
    
    Returns number of documents loaded.
    """
    # Find docs needing load
    to_load_law_names = set()
    for ln, doc in docs.items():
        if ln.startswith("_"):
            continue
        if doc.in_batch_output and (not doc.has_entities or force):
            if doc.law_name:
                to_load_law_names.add(doc.law_name)
    
    if not to_load_law_names:
        logger.info("✅ Step 5: No documents need loading to Neo4j")
        return 0
    
    logger.info(f"\n{'='*60}")
    logger.info(f"  STEP 5: Load to Neo4j ({len(to_load_law_names)} documents)")
    logger.info(f"{'='*60}")
    
    for name in sorted(to_load_law_names):
        logger.info(f"  📄 {name}")
    
    if dry_run:
        logger.info(f"  [DRY RUN] Would load {len(to_load_law_names)} documents")
        return 0
    
    # Find which _parsed.json files contain these law_names 
    batch_output_dir = PATHS["batch_output_dir"]
    parsed_files = sorted(batch_output_dir.glob("*_parsed.json"))
    
    if not parsed_files:
        logger.warning("  ⚠️ No _parsed.json files found in batch outputs")
        return 0
    
    # Load each parsed file (step5 handles dedup internally with MERGE)
    from scripts.pipeline.step5_load_neo4j import load_parsed_json, load_neo4j_storage
    storage = load_neo4j_storage()
    
    if not storage:
        logger.error("  ❌ Cannot connect to Neo4j")
        return 0
    
    loaded = 0
    for parsed_file in parsed_files:
        try:
            stats = load_parsed_json(
                input_file=parsed_file,
                storage=storage,
                dry_run=False,
                batch_size=5000,
            )
            loaded += stats.get("entities_loaded", 0) > 0
        except Exception as e:
            logger.error(f"  ❌ Error loading {parsed_file.name}: {e}")
    
    logger.info(f"  ✅ Step 5 complete: processed {len(parsed_files)} batch files")
    return loaded


# ==================== Fix Existing Data ====================

def fix_existing_law_names(dry_run: bool = False) -> int:
    """
    One-time fix: Update parsed JSON files where law_name doesn't match metadata.
    Handles:
    - ALL CAPS vs proper case: "GIÁO DỤC ĐẠI HỌC" → "Giáo dục đại học"
    - Prefix stripped: "PHÒNG, CHỐNG..." → "Luật phòng, chống..."
    - Empty law_name in parsed JSON
    """
    meta_dir = PATHS["metadata_dir"]
    parsed_dir = PATHS["parsed_dir"]
    
    if not meta_dir.exists() or not parsed_dir.exists():
        return 0
    
    fixed = 0
    checked = 0
    
    # Common law_type prefixes that might be in metadata but not in parsed JSON
    LAW_PREFIXES = ['Luật ', 'Bộ luật ', 'Nghị định ', 'Nghị quyết ', 'Quyết định ', 'Thông tư ']
    
    def strip_law_prefix(name: str) -> str:
        """Remove law_type prefix from name for comparison."""
        for prefix in LAW_PREFIXES:
            if name.startswith(prefix):
                return name[len(prefix):]
        return name
    
    for meta_path in sorted(meta_dir.glob("*.meta.json")):
        stem = meta_path.stem.replace(".meta", "")
        parsed_path = parsed_dir / f"{stem}.json"
        
        if not parsed_path.exists():
            continue
        
        try:
            with open(meta_path) as f:
                meta = json.load(f).get("metadata", {})
            meta_name = meta.get("law_name", "")
            
            if not meta_name:
                continue
            
            with open(parsed_path) as f:
                parsed = json.load(f)
            
            current_name = parsed.get("law_metadata", {}).get("law_name", "")
            checked += 1
            
            # Skip if already matching
            if current_name == meta_name:
                continue
            
            # Check if it's a CAPS/prefix mismatch
            meta_stripped = strip_law_prefix(meta_name)
            current_stripped = strip_law_prefix(current_name) if current_name else ""
            
            should_fix = False
            
            # Case 1: Same name but different case (CAPS vs proper)
            if current_name and current_name.upper() == meta_name.upper():
                should_fix = True
            # Case 2: Parsed has CAPS version of stripped meta name
            elif current_name and current_stripped.upper() == meta_stripped.upper():
                should_fix = True
            # Case 3: Parsed is empty but meta has name
            elif not current_name and meta_name:
                should_fix = True
            
            if should_fix:
                if not dry_run:
                    parsed["law_metadata"]["law_name"] = meta_name
                    with open(parsed_path, 'w', encoding='utf-8') as f:
                        json.dump(parsed, f, ensure_ascii=False, indent=2)
                fixed += 1
                logger.info(f"  {'[DRY]' if dry_run else '✅'} {stem}: '{current_name}' → '{meta_name}'")
        
        except Exception as e:
            logger.debug(f"  Error checking {stem}: {e}")
    
    if fixed > 0:
        logger.info(f"\n  Fixed {fixed}/{checked} law_name mismatches")
    else:
        logger.info(f"  ✅ All {checked} law_names consistent")
    
    return fixed


# ==================== Main Orchestrator ====================

def run_pipeline(
    scan_only: bool = False,
    step: int = 0,
    force: bool = False,
    dry_run: bool = False,
    fix_names: bool = False,
):
    """
    Main pipeline orchestrator.
    
    Args:
        scan_only: Only show status, don't process
        step: Run specific step (0 = all)
        force: Force reprocess all
        dry_run: Show what would be done
        fix_names: Fix existing law_name inconsistencies
    """
    print(f"\n{'='*65}")
    print(f"  LEGAL GRAPH PIPELINE")
    print(f"  {'='*65}")
    print(f"  Workspace:    {WORKSPACE}")
    print(f"  PDF folder:   {PATHS['pdf_dir']}")
    print(f"  Dry run:      {dry_run}")
    print(f"  Force:        {force}")
    print(f"{'='*65}")
    
    # Fix law_name inconsistencies first
    if fix_names or (step == 0 and not scan_only):
        logger.info("\n🔧 Checking law_name consistency...")
        fix_existing_law_names(dry_run=dry_run)
    
    # Scan all documents
    logger.info("\n🔍 Scanning pipeline status...")
    docs = scan_all_documents()
    stats = print_pipeline_status(docs)
    
    if scan_only:
        return
    
    # Run requested steps
    if step == 0:
        # Auto mode: run all needed steps
        if stats["needs_metadata"] > 0:
            run_step1_metadata(docs, force=force, dry_run=dry_run)
            # Re-scan after step 1
            docs = scan_all_documents()
        
        if stats["needs_parse"] > 0:
            run_step2_parse(docs, force=force, dry_run=dry_run)
            # Re-scan after step 2
            docs = scan_all_documents()
        
        if stats["needs_batch"] > 0:
            result = run_step3_batch_prepare(docs, force=force, dry_run=dry_run)
            if result and not dry_run:
                print(f"\n  ⏸️  BATCH JOB PREPARED")
                print(f"  Submit the batch job, wait for completion, then run:")
                print(f"  python scripts/pipeline/run_pipeline.py --step 5")
                return  # Stop here — user must submit batch and wait
        
        if stats["needs_load"] > 0:
            run_step5_load(docs, force=force, dry_run=dry_run)
        
        if all(v == 0 for k, v in stats.items() if k != "total" and k != "done"):
            print(f"\n  ✅ ALL DOCUMENTS PROCESSED!")
            print(f"     {stats['done']}/{stats['total']} documents in graph")
    
    elif step == 1:
        run_step1_metadata(docs, force=force, dry_run=dry_run)
    elif step == 2:
        run_step2_parse(docs, force=force, dry_run=dry_run)
    elif step == 3:
        run_step3_batch_prepare(docs, force=force, dry_run=dry_run)
    elif step == 5:
        run_step5_load(docs, force=force, dry_run=dry_run)
    else:
        logger.error(f"Unknown step: {step}. Valid: 1, 2, 3, 5")


# ==================== CLI ====================

def main():
    parser = argparse.ArgumentParser(
        description="Master Pipeline Orchestrator — process PDFs to Neo4j graph",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
WORKFLOW:
  1. Put PDFs in data/uploads/pdf/
  2. Run: python scripts/pipeline/run_pipeline.py
  3. When batch is prepared, submit it:
     python scripts/pipeline/step3b_submit_batch.py --job JOB_NAME
  4. After batch completes, download results:
     python scripts/pipeline/step4_download_parse.py --job JOB_FULL_NAME --wait
  5. Load to graph:
     python scripts/pipeline/run_pipeline.py --step 5

Examples:
  python scripts/pipeline/run_pipeline.py --scan          # Show status only
  python scripts/pipeline/run_pipeline.py                  # Run all needed steps
  python scripts/pipeline/run_pipeline.py --step 1         # Metadata only
  python scripts/pipeline/run_pipeline.py --step 2         # Parse only
  python scripts/pipeline/run_pipeline.py --step 3         # Batch prepare only
  python scripts/pipeline/run_pipeline.py --step 5         # Load to Neo4j only
  python scripts/pipeline/run_pipeline.py --dry-run        # Show what would be done
  python scripts/pipeline/run_pipeline.py --fix-names      # Fix law_name CAPS issue
        """
    )
    
    parser.add_argument("--scan", action="store_true", help="Show pipeline status only")
    parser.add_argument("--step", type=int, default=0, help="Run specific step (1/2/3/5)")
    parser.add_argument("--force", "-f", action="store_true", help="Force reprocess all")
    parser.add_argument("--dry-run", action="store_true", help="Show what would be done")
    parser.add_argument("--fix-names", action="store_true", help="Fix law_name CAPS mismatches")
    parser.add_argument("-v", "--verbose", action="store_true", help="Verbose logging")
    
    args = parser.parse_args()
    
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)
    
    run_pipeline(
        scan_only=args.scan,
        step=args.step,
        force=args.force,
        dry_run=args.dry_run,
        fix_names=args.fix_names,
    )


if __name__ == "__main__":
    main()
