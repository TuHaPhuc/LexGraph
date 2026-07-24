#!/usr/bin/env python
"""
Step 1 (VBPL): Extract Metadata from vbpl.vn
=============================================

Alternative to step1_extract_metadata.py — scrapes metadata from the
National Legal Document Database (vbpl.vn) instead of using Gemini LLM.

Benefits:
- FREE: No API costs (vbpl.vn is a public government database)
- RICHER: Gets dates, signer, signer_title, validity_status, field, scope
- ACCURATE: Official data vs LLM inference

Fallback: If a document is NOT found on vbpl.vn, falls back to Gemini LLM
extraction (NOT regex). Failed lookups are clearly logged so users can
manually review and fix them if needed.

Input:  data/uploads/pdf/*.pdf
Output: data/metadata/{filename}.meta.json  (same format as step1_extract_metadata.py)

Usage:
    # Update all existing PDFs (skip already processed unless --force)
    python scripts/pipeline/step1_vbpl_metadata.py

    # Force re-extract all
    python scripts/pipeline/step1_vbpl_metadata.py --force

    # Only process files with empty/missing metadata fields
    python scripts/pipeline/step1_vbpl_metadata.py --only-incomplete

    # Dry run: show what would be processed, no network calls
    python scripts/pipeline/step1_vbpl_metadata.py --dry-run

    # Process single file
    python scripts/pipeline/step1_vbpl_metadata.py --input "Luật-13-2012-QH13.pdf"

    # Disable Gemini fallback (only vbpl.vn, skip if not found)
    python scripts/pipeline/step1_vbpl_metadata.py --no-fallback

    # Update JSON files in data/inputs-append/ with new metadata
    python scripts/pipeline/step1_vbpl_metadata.py --update-json
"""

import os
import sys
import json
import argparse
import logging
import time
from pathlib import Path
from datetime import datetime
from typing import Dict, Optional, List, Tuple

# Add project root
PROJECT_ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

# Set credentials for Gemini fallback
CREDENTIALS_PATH = PROJECT_ROOT / "config" / "application_default_credentials.json"
if CREDENTIALS_PATH.exists():
    os.environ.setdefault("GOOGLE_APPLICATION_CREDENTIALS", str(CREDENTIALS_PATH))

from utils.vbpl_scraper import VBPLScraper, filename_to_keyword

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


# ==================== Configuration ====================

DEFAULT_INPUT_DIR = PROJECT_ROOT / "data" / "uploads" / "pdf"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "data" / "metadata"
DEFAULT_JSON_DIR = PROJECT_ROOT / "data" / "inputs-append"

# Core metadata fields (same as step1_extract_metadata.py)
CORE_FIELDS = ['law_type', 'law_number', 'law_name', 'issuer', 'issued_date',
               'effective_date', 'expiry_date', 'signer', 'subject']


# ==================== Helper Functions ====================

def suggest_filename(metadata: Dict[str, str], extension: str = ".json") -> str:
    """Generate standardized filename from metadata (same logic as MetadataExtractor)."""
    import re

    law_number = metadata.get("law_number", "unknown")
    law_type = metadata.get("law_type", "")
    law_name = metadata.get("law_name", "")

    law_number_clean = law_number.replace("/", "-").replace("\\", "-")

    type_map = {
        "Luật": "Luat",
        "Bộ luật": "BoLuat",
        "Nghị định": "ND",
        "Thông tư": "TT",
        "Quyết định": "QD",
        "Nghị quyết": "NQ",
        "Văn bản hợp nhất": "VBHN",
        "Pháp lệnh": "PL",
    }
    law_type_short = type_map.get(law_type, law_type.replace(" ", "-"))

    if law_name:
        words = law_name.split()[:4]
        name_short = "-".join(words)[:30]
        name_short = re.sub(r'[^\w\-]', '', name_short)
    else:
        name_short = "vietnam-law"

    parts = [law_number_clean]
    if law_type_short:
        parts.append(law_type_short)
    if name_short:
        parts.append(name_short)

    return "_".join(parts) + extension


def save_metadata(
    metadata: Dict[str, str],
    source_file: str,
    output_dir: Path,
    extraction_source: str = "vbpl.vn",
) -> Path:
    """Save metadata to .meta.json file (compatible with step1_extract_metadata.py format)."""
    output_dir.mkdir(parents=True, exist_ok=True)

    record = {
        "source_file": source_file,
        "extracted_at": datetime.now().isoformat(),
        "extraction_source": extraction_source,
        "metadata": metadata,
        "suggested_filename": suggest_filename(metadata),
    }

    stem = Path(source_file).stem
    output_file = output_dir / f"{stem}.meta.json"

    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(record, f, ensure_ascii=False, indent=2)

    return output_file


def load_existing_metadata(meta_file: Path) -> Optional[Dict]:
    """Load existing .meta.json if it exists."""
    if not meta_file.exists():
        return None
    try:
        with open(meta_file, 'r', encoding='utf-8') as f:
            return json.load(f)
    except (json.JSONDecodeError, IOError):
        return None


def is_metadata_incomplete(meta: Dict) -> bool:
    """Check if existing metadata has empty core fields that vbpl.vn could fill."""
    metadata = meta.get("metadata", {})
    important_fields = ['issued_date', 'effective_date', 'signer', 'issuer']
    empty_count = sum(1 for f in important_fields if not metadata.get(f))
    return empty_count >= 2  # 2+ empty important fields = incomplete


def merge_metadata(existing: Dict[str, str], new: Dict[str, str]) -> Dict[str, str]:
    """
    Merge new metadata into existing, only overwriting empty fields or enriching.
    Preserves any field that the existing metadata already has.
    """
    result = dict(existing)
    for key, value in new.items():
        if not value:
            continue
        # Overwrite if field is empty in existing
        if not result.get(key):
            result[key] = value
        # For law_name: prefer non-UPPERCASE version
        elif key == 'law_name' and result[key] == result[key].upper() and value != value.upper():
            result[key] = value
    return result


# ==================== Gemini Fallback ====================

def fallback_to_gemini(pdf_path: Path) -> Tuple[Optional[Dict[str, str]], str]:
    """
    Fall back to Gemini LLM extraction when vbpl.vn doesn't have the document.

    Returns:
        (metadata_dict, status_message)
        metadata_dict is None if Gemini also fails.
    """
    try:
        from utils.metadata_extractor import MetadataExtractor, RateLimitError

        extractor = MetadataExtractor(model_id="gemini-2.0-flash-lite")
        metadata = extractor.extract_from_pdf(str(pdf_path), force_llm=True)

        if metadata and any(metadata.get(f) for f in ['law_type', 'law_number', 'law_name']):
            return metadata, "gemini-fallback"
        else:
            return None, "gemini-fallback-empty"

    except ImportError:
        logger.error("   ❌ Cannot import MetadataExtractor for Gemini fallback")
        return None, "gemini-unavailable"

    except Exception as e:
        error_name = type(e).__name__
        if 'RateLimit' in error_name:
            logger.warning(f"   ⏳ Gemini rate limited: {e}")
            return None, "gemini-rate-limited"
        logger.error(f"   ❌ Gemini error: {e}")
        return None, f"gemini-error:{error_name}"


# ==================== Core Processing ====================

def process_single_pdf(
    pdf_path: Path,
    output_dir: Path,
    scraper: VBPLScraper,
    force: bool = False,
    only_incomplete: bool = False,
    no_fallback: bool = False,
    dry_run: bool = False,
) -> Dict:
    """
    Process a single PDF file.

    Returns:
        Result dict with keys: file, status, source, metadata
    """
    filename = pdf_path.name
    stem = pdf_path.stem
    meta_file = output_dir / f"{stem}.meta.json"

    result = {
        "file": filename,
        "status": "unknown",
        "source": None,
        "metadata": None,
    }

    # Check existing metadata
    existing = load_existing_metadata(meta_file)
    if existing and not force:
        if only_incomplete and not is_metadata_incomplete(existing):
            result["status"] = "skip-complete"
            return result
        elif not only_incomplete:
            result["status"] = "skip-exists"
            return result

    # Parse keyword from filename
    keyword = filename_to_keyword(filename)

    if dry_run:
        result["status"] = "dry-run"
        result["keyword"] = keyword or "(cannot parse)"
        logger.info(f"  🔍 [DRY-RUN] {filename} → keyword: {keyword or '(cannot parse)'}")
        return result

    # === Step 1: Try vbpl.vn ===
    vbpl_metadata = None
    if keyword:
        logger.info(f"📄 {filename}")
        vbpl_metadata = scraper.extract_metadata(filename)

    if vbpl_metadata:
        # Success: vbpl.vn had the document
        # Keep only core fields for compatibility + add extended fields
        final_meta = {}
        for field in CORE_FIELDS:
            final_meta[field] = vbpl_metadata.get(field, '')

        # Add extended fields from vbpl.vn
        for ext_field in ['validity_status', 'field', 'scope', 'signer_title', 'sector']:
            if vbpl_metadata.get(ext_field):
                final_meta[ext_field] = vbpl_metadata[ext_field]

        # If existing metadata has some fields, preserve them
        if existing:
            final_meta = merge_metadata(existing.get("metadata", {}), final_meta)

        saved = save_metadata(final_meta, filename, output_dir, extraction_source="vbpl.vn")
        logger.info(f"   💾 Saved: {saved.name}")

        result["status"] = "ok-vbpl"
        result["source"] = "vbpl.vn"
        result["metadata"] = final_meta
        return result

    # === Step 2: Fallback to Gemini (NOT regex) ===
    if not keyword:
        logger.warning(f"📄 {filename}")
        logger.warning(f"   ⚠️  CANNOT PARSE filename → keyword. Need manual review.")

    if no_fallback:
        logger.warning(f"   ⚠️  NOT FOUND on vbpl.vn (fallback disabled)")
        result["status"] = "not-found-no-fallback"
        # Still save what we have if there's existing metadata
        if existing:
            result["status"] = "skip-keep-existing"
            result["metadata"] = existing.get("metadata", {})
        return result

    logger.info(f"   🔄 Falling back to Gemini LLM extraction...")
    gemini_meta, gemini_status = fallback_to_gemini(pdf_path)

    if gemini_meta:
        # Merge with existing if applicable
        if existing:
            gemini_meta = merge_metadata(existing.get("metadata", {}), gemini_meta)

        saved = save_metadata(gemini_meta, filename, output_dir, extraction_source="gemini-fallback")
        logger.info(f"   💾 Saved (Gemini fallback): {saved.name}")
        logger.warning(f"   ⚠️  MANUAL REVIEW RECOMMENDED: {filename} — extracted via Gemini, not official database")

        result["status"] = "ok-gemini"
        result["source"] = "gemini-fallback"
        result["metadata"] = gemini_meta
    else:
        logger.error(f"   ❌ FAILED: Both vbpl.vn and Gemini could not extract metadata")
        logger.error(f"   ❌ STATUS: {gemini_status}")
        logger.error(f"   ❌ MANUAL FIX NEEDED: {filename}")

        result["status"] = f"failed:{gemini_status}"
        result["source"] = None

    return result


def process_directory(
    input_dir: Path,
    output_dir: Path,
    scraper: VBPLScraper,
    force: bool = False,
    only_incomplete: bool = False,
    no_fallback: bool = False,
    dry_run: bool = False,
) -> Dict:
    """Process all PDFs in a directory."""
    pdf_files = sorted(input_dir.glob("*.pdf"))

    # Filter out temp files
    pdf_files = [f for f in pdf_files if not f.name.startswith('~$')]

    if not pdf_files:
        logger.warning(f"⚠️  No PDF files found in: {input_dir}")
        return {"total": 0, "results": []}

    output_dir.mkdir(parents=True, exist_ok=True)

    logger.info(f"\n{'='*70}")
    logger.info(f"Step 1 (VBPL): Extract Metadata from vbpl.vn")
    logger.info(f"{'='*70}")
    logger.info(f"Input:    {input_dir}")
    logger.info(f"Output:   {output_dir}")
    logger.info(f"Files:    {len(pdf_files)} PDF(s)")
    logger.info(f"Mode:     {'DRY RUN' if dry_run else 'LIVE'}")
    logger.info(f"Force:    {force}")
    logger.info(f"Fallback: {'Gemini LLM' if not no_fallback else 'DISABLED'}")
    logger.info(f"{'='*70}\n")

    stats = {
        "total": len(pdf_files),
        "ok_vbpl": 0,
        "ok_gemini": 0,
        "skip_exists": 0,
        "skip_complete": 0,
        "failed": 0,
        "not_found": 0,
        "results": [],
        "needs_review": [],
    }

    for i, pdf_path in enumerate(pdf_files, 1):
        result = process_single_pdf(
            pdf_path=pdf_path,
            output_dir=output_dir,
            scraper=scraper,
            force=force,
            only_incomplete=only_incomplete,
            no_fallback=no_fallback,
            dry_run=dry_run,
        )

        stats["results"].append(result)

        status = result["status"]
        if status == "ok-vbpl":
            stats["ok_vbpl"] += 1
        elif status == "ok-gemini":
            stats["ok_gemini"] += 1
            stats["needs_review"].append(result["file"])
        elif status in ("skip-exists", "skip-keep-existing"):
            stats["skip_exists"] += 1
        elif status == "skip-complete":
            stats["skip_complete"] += 1
        elif status == "not-found-no-fallback":
            stats["not_found"] += 1
            stats["needs_review"].append(result["file"])
        elif status.startswith("failed"):
            stats["failed"] += 1
            stats["needs_review"].append(result["file"])

        # Progress every 50 files
        if i % 50 == 0:
            logger.info(f"\n--- Progress: {i}/{len(pdf_files)} ---\n")

    # Final summary
    print_summary(stats, dry_run)
    return stats


def print_summary(stats: Dict, dry_run: bool):
    """Print final processing summary."""
    logger.info(f"\n{'='*70}")
    logger.info(f"{'SUMMARY (DRY RUN)' if dry_run else 'SUMMARY'}")
    logger.info(f"{'='*70}")
    logger.info(f"Total files:            {stats['total']}")
    logger.info(f"✅ OK (vbpl.vn):        {stats['ok_vbpl']}")
    logger.info(f"✅ OK (Gemini fallback): {stats['ok_gemini']}")
    logger.info(f"⏭️  Skipped (exists):    {stats['skip_exists']}")
    logger.info(f"⏭️  Skipped (complete):  {stats['skip_complete']}")
    logger.info(f"⚠️  Not found:           {stats['not_found']}")
    logger.info(f"❌ Failed:              {stats['failed']}")
    logger.info(f"{'='*70}")

    if stats["needs_review"]:
        logger.info(f"\n📋 FILES NEEDING MANUAL REVIEW ({len(stats['needs_review'])}):")
        for f in stats["needs_review"]:
            logger.info(f"   • {f}")
        logger.info("")


# ==================== Update JSON ====================

def update_json_files(metadata_dir: Path, json_dir: Path):
    """Update existing JSON files in data/inputs-append/ with new metadata."""
    meta_files = list(metadata_dir.glob("*.meta.json"))
    logger.info(f"📂 Found {len(meta_files)} metadata files")

    updated = 0
    for meta_file in meta_files:
        try:
            with open(meta_file, 'r', encoding='utf-8') as f:
                record = json.load(f)
        except (json.JSONDecodeError, IOError):
            continue

        source = record.get("source_file", "")
        stem = Path(source).stem
        metadata = record.get("metadata", {})

        json_file = json_dir / f"{stem}.json"
        if not json_file.exists():
            continue

        try:
            with open(json_file, 'r', encoding='utf-8') as f:
                doc = json.load(f)

            meta_key = "law_metadata" if "law_metadata" in doc else "metadata"
            if meta_key not in doc:
                doc["law_metadata"] = {}
                meta_key = "law_metadata"

            changed = False
            for key, value in metadata.items():
                if value and not doc[meta_key].get(key):
                    doc[meta_key][key] = value
                    changed = True

            if changed:
                with open(json_file, 'w', encoding='utf-8') as f:
                    json.dump(doc, f, ensure_ascii=False, indent=2)
                logger.info(f"   ✅ Updated: {json_file.name}")
                updated += 1

        except Exception as e:
            logger.error(f"   ❌ Error updating {json_file.name}: {e}")

    logger.info(f"\n✅ Updated {updated}/{len(meta_files)} JSON files")


# ==================== CLI ====================

def main():
    parser = argparse.ArgumentParser(
        description="Step 1 (VBPL): Extract metadata from vbpl.vn",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Process all PDFs (skip existing)
  python scripts/pipeline/step1_vbpl_metadata.py

  # Force re-extract all
  python scripts/pipeline/step1_vbpl_metadata.py --force

  # Only update incomplete metadata (missing dates/signer)
  python scripts/pipeline/step1_vbpl_metadata.py --only-incomplete

  # Dry run
  python scripts/pipeline/step1_vbpl_metadata.py --dry-run

  # Single file
  python scripts/pipeline/step1_vbpl_metadata.py --input "Luật-13-2012-QH13.pdf"

  # No Gemini fallback (vbpl.vn only)
  python scripts/pipeline/step1_vbpl_metadata.py --no-fallback

  # After extraction, update parsed JSONs
  python scripts/pipeline/step1_vbpl_metadata.py --update-json
        """
    )

    parser.add_argument(
        "--input", "-i",
        help="Input PDF file or directory (default: data/uploads/pdf/)",
        default=str(DEFAULT_INPUT_DIR),
    )
    parser.add_argument(
        "--output", "-o",
        help="Output metadata directory (default: data/metadata/)",
        default=str(DEFAULT_OUTPUT_DIR),
    )
    parser.add_argument(
        "--force", "-f",
        action="store_true",
        help="Force re-extract all files (ignore existing .meta.json)",
    )
    parser.add_argument(
        "--only-incomplete",
        action="store_true",
        help="Only process files with incomplete metadata (missing dates, signer, etc.)",
    )
    parser.add_argument(
        "--no-fallback",
        action="store_true",
        help="Disable Gemini LLM fallback — only use vbpl.vn, skip if not found",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview only, no network calls or file changes",
    )
    parser.add_argument(
        "--update-json",
        action="store_true",
        help="Update existing JSON files in data/inputs-append/ with metadata",
    )
    parser.add_argument(
        "--json-dir",
        help="JSON directory for --update-json (default: data/inputs-append/)",
        default=str(DEFAULT_JSON_DIR),
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=0.5,
        help="Delay between vbpl.vn requests in seconds (default: 0.5)",
    )
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Verbose logging",
    )

    args = parser.parse_args()

    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    if args.update_json:
        update_json_files(Path(args.output), Path(args.json_dir))
        return

    # Initialize scraper
    scraper = VBPLScraper(delay=args.delay)

    try:
        input_path = Path(args.input)
        output_dir = Path(args.output)

        if input_path.is_file():
            result = process_single_pdf(
                pdf_path=input_path,
                output_dir=output_dir,
                scraper=scraper,
                force=args.force,
                only_incomplete=args.only_incomplete,
                no_fallback=args.no_fallback,
                dry_run=args.dry_run,
            )
            if result["metadata"]:
                logger.info(f"\nExtracted metadata ({result['source']}):")
                for k, v in result["metadata"].items():
                    if v:
                        logger.info(f"   {k}: {v}")
        elif input_path.is_dir():
            process_directory(
                input_dir=input_path,
                output_dir=output_dir,
                scraper=scraper,
                force=args.force,
                only_incomplete=args.only_incomplete,
                no_fallback=args.no_fallback,
                dry_run=args.dry_run,
            )
        else:
            logger.error(f"Input not found: {input_path}")
            sys.exit(1)
    finally:
        scraper.close()


if __name__ == "__main__":
    main()
