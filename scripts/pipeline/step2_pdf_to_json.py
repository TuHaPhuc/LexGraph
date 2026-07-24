#!/usr/bin/env python
"""
Step 2: Parse PDF to JSON
=========================
Convert PDF legal documents to structured JSON format.

This step:
1. Reads metadata from step 1 (data/metadata/*.meta.json)
2. Parses PDF to extract chapters and articles
3. Combines metadata with parsed content
4. Saves normalized JSON structure

Input:  data/uploads/pdf/*.pdf + data/metadata/*.meta.json
Output: data/inputs-append/{filename}.json

JSON Structure:
{
    "law_metadata": {
        "law_type": "Luật",
        "law_number": "45/2019/QH14",
        "law_name": "Luật Lao động",
        "issuer": "Quốc hội",
        "issued_date": "2019-11-20",
        "effective_date": "2021-01-01",
        ...
    },
    "chapters": [
        {
            "chapter_number": "I",
            "chapter_title": "QUY ĐỊNH CHUNG",
            "articles": [
                {
                    "article_number": "1",
                    "article_title": "Phạm vi điều chỉnh",
                    "full_content": "Điều 1. Phạm vi điều chỉnh\n..."
                }
            ]
        }
    ],
    "total_articles": 220,
    "source_format": "pdf"
}

Usage:
    # Parse all PDFs
    python scripts/step2_pdf_to_json.py
    
    # Parse specific PDF
    python scripts/step2_pdf_to_json.py --input document.pdf
    
    # Force re-parse (ignore existing JSON)
    python scripts/step2_pdf_to_json.py --force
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

from utils.pdf_parser import PDFParser, check_pdf_support

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


# ==================== Configuration ====================

DEFAULT_PDF_DIR = PROJECT_ROOT / "data" / "uploads" / "pdf"
DEFAULT_METADATA_DIR = PROJECT_ROOT / "data" / "metadata"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "data" / "inputs-append"


# ==================== Metadata Loading ====================

def load_metadata_for_pdf(pdf_name: str, metadata_dir: Path) -> dict:
    """
    Load metadata for a PDF file from step 1.
    
    Args:
        pdf_name: PDF filename (e.g., "document.pdf")
        metadata_dir: Directory containing .meta.json files
        
    Returns:
        Metadata dict or empty dict if not found
    """
    stem = Path(pdf_name).stem
    meta_file = metadata_dir / f"{stem}.meta.json"
    
    if not meta_file.exists():
        logger.warning(f"   ⚠️  Metadata not found: {meta_file.name}")
        logger.warning(f"      Run step1_extract_metadata.py first!")
        return {}
    
    with open(meta_file, 'r', encoding='utf-8') as f:
        record = json.load(f)
    
    return record.get("metadata", {})


# ==================== PDF Parsing ====================

def parse_pdf_to_json(
    pdf_path: Path,
    output_dir: Path,
    metadata_dir: Path,
    force: bool = False,
) -> Path:
    """
    Parse a single PDF file to JSON.
    
    Args:
        pdf_path: Path to PDF file
        output_dir: Directory to save JSON
        metadata_dir: Directory containing metadata files
        force: Force re-parse even if JSON exists
        
    Returns:
        Path to output JSON file
    """
    logger.info(f"📄 Processing: {pdf_path.name}")
    
    # Check for existing JSON
    output_file = output_dir / f"{pdf_path.stem}.json"
    if output_file.exists() and not force:
        logger.info(f"   ⏭️  Skip (exists): {output_file.name}")
        return output_file
    
    # Load metadata from step 1
    metadata = load_metadata_for_pdf(pdf_path.name, metadata_dir)
    
    # Parse PDF
    parser = PDFParser()
    pdf_doc = parser.parse_file(pdf_path)
    
    logger.info(f"   📖 Pages: {pdf_doc.total_pages}")
    logger.info(f"   📝 Words: {pdf_doc.word_count:,}")
    
    # Convert to normalized JSON with metadata
    doc_json = parser.to_normalized_json(pdf_doc, law_metadata=metadata)
    
    # Add processing info
    doc_json["processing_info"] = {
        "parsed_at": datetime.now().isoformat(),
        "source_file": pdf_path.name,
        "parser": "PyMuPDF",
        "metadata_source": "step1_extract_metadata",
    }
    
    # Save JSON
    output_dir.mkdir(parents=True, exist_ok=True)
    
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(doc_json, f, ensure_ascii=False, indent=2)
    
    # Summary
    total_articles = doc_json.get("total_articles", 0)
    chapters = len(doc_json.get("chapters", []))
    
    logger.info(f"   ✅ Chapters: {chapters}")
    logger.info(f"   ✅ Articles: {total_articles}")
    logger.info(f"   📁 Saved: {output_file.name}")
    
    return output_file


def process_pdf_directory(
    pdf_dir: Path,
    output_dir: Path,
    metadata_dir: Path,
    force: bool = False,
) -> dict:
    """
    Process all PDF files in a directory.
    
    Args:
        pdf_dir: Directory containing PDF files
        output_dir: Directory to save JSON files
        metadata_dir: Directory containing metadata files
        force: Force re-parse
        
    Returns:
        Summary dict
    """
    pdf_files = list(pdf_dir.glob("*.pdf"))
    
    if not pdf_files:
        logger.warning(f"⚠️  No PDF files found in: {pdf_dir}")
        return {"processed": 0, "skipped": 0, "errors": 0}
    
    logger.info(f"\n{'='*60}")
    logger.info(f"Step 2: Parse PDF to JSON")
    logger.info(f"{'='*60}")
    logger.info(f"PDF Input:  {pdf_dir}")
    logger.info(f"Metadata:   {metadata_dir}")
    logger.info(f"Output:     {output_dir}")
    logger.info(f"Files:      {len(pdf_files)} PDF(s)")
    logger.info(f"Force:      {force}")
    logger.info(f"{'='*60}\n")
    
    results = {
        "processed": 0,
        "skipped": 0,
        "errors": 0,
        "files": [],
    }
    
    for pdf_path in sorted(pdf_files):
        try:
            output_file = parse_pdf_to_json(
                pdf_path=pdf_path,
                output_dir=output_dir,
                metadata_dir=metadata_dir,
                force=force,
            )
            
            if output_file.exists():
                results["processed"] += 1
                results["files"].append({
                    "input": pdf_path.name,
                    "output": output_file.name,
                })
                
        except Exception as e:
            logger.error(f"   ❌ Error: {e}")
            results["errors"] += 1
    
    # Summary
    logger.info(f"\n{'='*60}")
    logger.info(f"Summary: {results['processed']} processed, {results['errors']} errors")
    logger.info(f"{'='*60}")
    
    return results


# ==================== CLI ====================

def main():
    parser = argparse.ArgumentParser(
        description="Step 2: Parse PDF to JSON",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python scripts/step2_pdf_to_json.py
  python scripts/step2_pdf_to_json.py --input document.pdf
  python scripts/step2_pdf_to_json.py --force
  python scripts/step2_pdf_to_json.py --pdf-dir data/uploads/pdf/
        """
    )
    
    parser.add_argument(
        "--input", "-i",
        help="Input PDF file (for single file processing)",
    )
    parser.add_argument(
        "--pdf-dir",
        help="Directory containing PDF files",
        default=str(DEFAULT_PDF_DIR),
    )
    parser.add_argument(
        "--metadata-dir",
        help="Directory containing metadata files from step 1",
        default=str(DEFAULT_METADATA_DIR),
    )
    parser.add_argument(
        "--output", "-o",
        help="Output JSON directory",
        default=str(DEFAULT_OUTPUT_DIR),
    )
    parser.add_argument(
        "--force", "-f",
        action="store_true",
        help="Force re-parse (overwrite existing JSON)",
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
    
    output_dir = Path(args.output)
    metadata_dir = Path(args.metadata_dir)
    
    if args.input:
        # Single file
        pdf_path = Path(args.input)
        if not pdf_path.exists():
            logger.error(f"PDF file not found: {pdf_path}")
            sys.exit(1)
        
        parse_pdf_to_json(
            pdf_path=pdf_path,
            output_dir=output_dir,
            metadata_dir=metadata_dir,
            force=args.force,
        )
    else:
        # Directory
        pdf_dir = Path(args.pdf_dir)
        if not pdf_dir.exists():
            logger.error(f"PDF directory not found: {pdf_dir}")
            sys.exit(1)
        
        process_pdf_directory(
            pdf_dir=pdf_dir,
            output_dir=output_dir,
            metadata_dir=metadata_dir,
            force=args.force,
        )


if __name__ == "__main__":
    main()
