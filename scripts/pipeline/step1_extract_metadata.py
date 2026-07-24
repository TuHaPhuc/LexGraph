#!/usr/bin/env python
"""
Step 1: Extract Metadata from PDF Files
========================================
Extract structured metadata from PDF files using Gemini Flash-Lite.

This is the FIRST step in the pipeline - metadata extraction happens BEFORE
PDF to JSON parsing so we can use metadata to:
- Validate document type
- Suggest standardized filename
- Include metadata in the JSON structure

Input:  data/uploads/pdf/*.pdf
Output: data/metadata/{filename}.meta.json

Each metadata file contains:
- source_file: Original PDF filename
- extracted_at: Timestamp
- metadata: {law_type, law_number, law_name, issuer, issued_date, effective_date, ...}
- suggested_filename: Standardized filename based on metadata

Usage:
    # Process all PDFs in uploads folder
    python scripts/step1_extract_metadata.py
    
    # Process specific PDF file
    python scripts/step1_extract_metadata.py --input data/uploads/pdf/document.pdf
    
    # Process and update existing JSON (if step 2 already ran)
    python scripts/step1_extract_metadata.py --update-json
    
    # Dry run (show what would be extracted, no API calls)
    python scripts/step1_extract_metadata.py --dry-run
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

from utils.metadata_extractor import MetadataExtractor, RateLimitError
from utils.pdf_parser import PDFParser, check_pdf_support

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


# ==================== Main Processing ====================

def extract_metadata_from_pdf(
    pdf_path: Path,
    output_dir: Path,
    extractor: MetadataExtractor,
    dry_run: bool = False,
    force_llm: bool = True,
) -> dict:
    """
    Extract metadata from a single PDF file.
    
    Args:
        pdf_path: Path to PDF file
        output_dir: Directory to save metadata JSON
        extractor: MetadataExtractor instance
        dry_run: If True, only show preview (no API calls)
        
    Returns:
        Extracted metadata dict
    """
    logger.info(f"📄 Processing: {pdf_path.name}")
    
    if dry_run:
        # Just show first page text preview
        parser = PDFParser()
        first_text = parser.extract_first_pages(pdf_path, max_pages=1)
        print(f"\n--- Preview (first 500 chars) ---")
        print(first_text[:500])
        print("--- End Preview ---\n")
        return {}
    
    # Extract metadata using Gemini
    try:
        metadata = extractor.extract_from_pdf(str(pdf_path), force_llm=force_llm)
    except RateLimitError as e:
        logger.warning(f"   ⏳ SKIPPED (rate limit): {pdf_path.name}")
        logger.warning(f"      {e}")
        logger.info(f"      File will be processed on next run.")
        return None  # Return None to signal skip
    
    # Save to metadata file
    meta_file = extractor.save_metadata(
        metadata=metadata,
        source_file=pdf_path.name,
        output_dir=str(output_dir),
    )
    
    # Show summary
    logger.info(f"   ✅ law_type: {metadata.get('law_type', '?')}")
    logger.info(f"   ✅ law_number: {metadata.get('law_number', '?')}")
    logger.info(f"   ✅ issued_date: {metadata.get('issued_date', '?')}")
    logger.info(f"   ✅ effective_date: {metadata.get('effective_date', '?')}")
    logger.info(f"   📁 Saved: {meta_file.name}")
    
    # Show suggested filename
    suggested = extractor.suggest_filename(metadata)
    logger.info(f"   💡 Suggested filename: {suggested}")
    
    return metadata


def update_existing_json(
    metadata_dir: Path,
    json_dir: Path,
    extractor: MetadataExtractor,
):
    """
    Update existing JSON files with extracted metadata.
    
    Args:
        metadata_dir: Directory containing .meta.json files
        json_dir: Directory containing parsed JSON files
        extractor: MetadataExtractor instance
    """
    meta_files = list(metadata_dir.glob("*.meta.json"))
    
    logger.info(f"📂 Found {len(meta_files)} metadata files")
    updated = 0
    
    for meta_file in meta_files:
        with open(meta_file, 'r', encoding='utf-8') as f:
            meta_record = json.load(f)
        
        source_file = meta_record.get("source_file", "")
        stem = Path(source_file).stem
        
        # Find matching JSON file
        json_file = json_dir / f"{stem}.json"
        if not json_file.exists():
            # Try suggested filename
            suggested = meta_record.get("suggested_filename", "")
            if suggested:
                json_file = json_dir / suggested
        
        if json_file.exists():
            metadata = meta_record.get("metadata", {})
            if extractor.update_json_metadata(str(json_file), metadata):
                logger.info(f"   ✅ Updated: {json_file.name}")
                updated += 1
        else:
            logger.warning(f"   ⚠️  JSON not found for: {source_file}")
    
    logger.info(f"\n✅ Updated {updated}/{len(meta_files)} JSON files")


def process_pdf_directory(
    input_dir: Path,
    output_dir: Path,
    extractor: MetadataExtractor,
    dry_run: bool = False,
    force: bool = False,
    force_llm: bool = True,
) -> dict:
    """
    Process all PDF files in a directory.
    
    Args:
        input_dir: Directory containing PDF files
        output_dir: Directory to save metadata files
        extractor: MetadataExtractor instance
        dry_run: If True, only show previews
        force: If True, reprocess even if .meta.json exists
        
    Returns:
        Summary dict with results
    """
    pdf_files = list(input_dir.glob("*.pdf"))
    
    if not pdf_files:
        logger.warning(f"⚠️  No PDF files found in: {input_dir}")
        return {"processed": 0, "skipped": 0, "errors": 0}
    
    # Filter out already processed files (unless force=True)
    if not force:
        new_files = []
        for pdf_path in pdf_files:
            meta_file = output_dir / f"{pdf_path.stem}.meta.json"
            if not meta_file.exists():
                new_files.append(pdf_path)
            else:
                logger.debug(f"⏭️  Skip (already processed): {pdf_path.name}")
        
        skipped = len(pdf_files) - len(new_files)
        pdf_files = new_files
        
        if skipped > 0:
            logger.info(f"⏭️  Skipping {skipped} already processed files")
    else:
        skipped = 0
    
    if not pdf_files:
        logger.info("✅ No new PDF files to process")
        return {"processed": 0, "skipped": skipped, "errors": 0}
    
    logger.info(f"\n{'='*60}")
    logger.info(f"Step 1: Extract Metadata from PDF")
    logger.info(f"{'='*60}")
    logger.info(f"Input:  {input_dir}")
    logger.info(f"Output: {output_dir}")
    logger.info(f"Files:  {len(pdf_files)} new PDF(s) to process")
    if skipped > 0:
        logger.info(f"Skipped: {skipped} (already processed)")
    logger.info(f"{'='*60}\n")
    
    output_dir.mkdir(parents=True, exist_ok=True)
    
    results = {
        "processed": 0,
        "skipped": skipped,
        "errors": 0,
        "rate_limited": 0,
        "files": [],
    }
    
    for pdf_path in sorted(pdf_files):
        try:
            metadata = extract_metadata_from_pdf(
                pdf_path=pdf_path,
                output_dir=output_dir,
                extractor=extractor,
                dry_run=dry_run,
                force_llm=force_llm,
            )
            if metadata is None:
                # Rate limited - file skipped, will retry on next run
                results["rate_limited"] += 1
            else:
                results["processed"] += 1
                results["files"].append({
                    "file": pdf_path.name,
                    "metadata": metadata,
                })
        except Exception as e:
            logger.error(f"   ❌ Error: {e}")
            results["errors"] += 1
    
    # Summary
    logger.info(f"\\n{'='*60}")
    summary = f"Summary: {results['processed']} processed, {results['skipped']} skipped"
    if results['rate_limited'] > 0:
        summary += f", {results['rate_limited']} rate-limited (will retry)"
    if results['errors'] > 0:
        summary += f", {results['errors']} errors"
    logger.info(summary)
    logger.info(f"{'='*60}")
    
    return results


# ==================== CLI ====================

def main():
    parser = argparse.ArgumentParser(
        description="Step 1: Extract metadata from PDF files",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python scripts/step1_extract_metadata.py
  python scripts/step1_extract_metadata.py --input data/uploads/pdf/
  python scripts/step1_extract_metadata.py --input document.pdf
  python scripts/step1_extract_metadata.py --update-json
  python scripts/step1_extract_metadata.py --dry-run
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
        "--model",
        help="Gemini model for extraction (default: gemini-2.0-flash-lite)",
        default="gemini-2.0-flash-lite",
    )
    parser.add_argument(
        "--update-json",
        action="store_true",
        help="Update existing JSON files with extracted metadata",
    )
    parser.add_argument(
        "--json-dir",
        help="JSON directory for --update-json (default: data/inputs-append/)",
        default=str(DEFAULT_JSON_DIR),
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview only, don't make API calls",
    )
    parser.add_argument(
        "--force", "-f",
        action="store_true",
        help="Force reprocess all files (ignore existing .meta.json)",
    )
    parser.add_argument(
        "--no-llm",
        action="store_true",
        help="Use regex only (faster, skip LLM API calls)",
    )
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Verbose logging",
    )
    
    args = parser.parse_args()
    
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)
    
    # Check PDF support
    if not check_pdf_support():
        logger.error("PyMuPDF not installed. Run: pip install PyMuPDF")
        sys.exit(1)
    
    # Initialize extractor
    extractor = MetadataExtractor(model_id=args.model)
    
    input_path = Path(args.input)
    output_dir = Path(args.output)
    
    if args.update_json:
        # Update existing JSON files
        json_dir = Path(args.json_dir)
        update_existing_json(output_dir, json_dir, extractor)
    elif input_path.is_file():
        # Single file
        extract_metadata_from_pdf(
            pdf_path=input_path,
            output_dir=output_dir,
            extractor=extractor,
            dry_run=args.dry_run,
            force_llm=not args.no_llm,
        )
    elif input_path.is_dir():
        # Directory
        process_pdf_directory(
            input_dir=input_path,
            output_dir=output_dir,
            extractor=extractor,
            dry_run=args.dry_run,
            force=args.force,
            force_llm=not args.no_llm,
        )
    else:
        logger.error(f"Input not found: {input_path}")
        sys.exit(1)


if __name__ == "__main__":
    main()
