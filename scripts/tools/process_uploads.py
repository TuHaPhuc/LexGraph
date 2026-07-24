#!/usr/bin/env python
"""
Process Uploads - Master Pipeline Script
=========================================
Watch upload folders, process DOCX/PDF files, and run extraction pipeline.

Workflow:
    1. Convert DOCX → PDF (if any docx files in uploads/docx/)
    2. Extract PDF → JSON using existing pipeline
    3. Optionally create batch jobs for entity extraction
    4. Move processed files to processed/ folders

Folder Structure:
    data/uploads/docx/     - Drop DOCX files here
    data/uploads/pdf/      - Drop PDF files here (or converted from DOCX)
    data/processed/docx/   - Moved after conversion
    data/processed/pdf/    - Moved after processing

Usage:
    # Process all uploads
    python scripts/process_uploads.py
    
    # Watch mode (continuous)
    python scripts/process_uploads.py --watch
    
    # Process + create batch job
    python scripts/process_uploads.py --batch
    
    # Dry run (no file moves)
    python scripts/process_uploads.py --dry-run
"""

import os
import sys
import json
import shutil
import argparse
import logging
import time
from pathlib import Path
from datetime import datetime
from dataclasses import dataclass, asdict
from typing import List, Dict, Optional, Any

# Add project root
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

# Set credentials
CREDENTIALS_PATH = PROJECT_ROOT / "config" / "application_default_credentials.json"
if CREDENTIALS_PATH.exists():
    os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = str(CREDENTIALS_PATH)

from utils.docx_converter import DocxConverter
# Note: PDF extractor should be imported based on your existing extraction pipeline
# from extraction.pdf_extractor import extract_pdf_to_json  # Example

logger = logging.getLogger(__name__)


# Lazy imports for optional components
def _get_registry():
    """Lazy import document registry"""
    try:
        from core.document_registry import get_document_registry, ProcessingPhase
        return get_document_registry(), ProcessingPhase
    except ImportError:
        return None, None

def _get_metadata_extractor():
    """Lazy import metadata extractor"""
    try:
        from utils.metadata_extractor import MetadataExtractor
        return MetadataExtractor()
    except ImportError:
        return None


# ==================== Configuration ====================

@dataclass
class PipelineConfig:
    """Configuration for upload processing pipeline"""
    # Base directories
    data_dir: Path = Path("data")
    
    # Upload folders
    uploads_docx_dir: Path = None
    uploads_pdf_dir: Path = None
    
    # Processed folders
    processed_docx_dir: Path = None
    processed_pdf_dir: Path = None
    
    # JSON output (for extraction results)
    json_output_dir: Path = None
    
    # Processing options
    move_after_processing: bool = True
    create_batch_job: bool = False
    dry_run: bool = False
    
    # Watch mode
    watch_interval: int = 30  # seconds
    
    def __post_init__(self):
        self.data_dir = Path(self.data_dir)
        
        # Set default paths relative to data_dir
        if self.uploads_docx_dir is None:
            self.uploads_docx_dir = self.data_dir / "uploads" / "docx"
        if self.uploads_pdf_dir is None:
            self.uploads_pdf_dir = self.data_dir / "uploads" / "pdf"
        if self.processed_docx_dir is None:
            self.processed_docx_dir = self.data_dir / "processed" / "docx"
        if self.processed_pdf_dir is None:
            self.processed_pdf_dir = self.data_dir / "processed" / "pdf"
        if self.json_output_dir is None:
            self.json_output_dir = self.data_dir / "inputs-append"
        
        # Ensure directories exist
        for dir_path in [
            self.uploads_docx_dir,
            self.uploads_pdf_dir,
            self.processed_docx_dir,
            self.processed_pdf_dir,
            self.json_output_dir,
        ]:
            Path(dir_path).mkdir(parents=True, exist_ok=True)


@dataclass
class ProcessingResult:
    """Result of upload processing"""
    docx_converted: int = 0
    pdf_processed: int = 0
    json_created: int = 0
    files_moved: int = 0
    batch_job_created: bool = False
    batch_job_name: str = ""
    errors: List[str] = None
    duration_seconds: float = 0.0
    
    def __post_init__(self):
        if self.errors is None:
            self.errors = []
    
    def to_dict(self):
        return asdict(self)


# ==================== Main Pipeline Class ====================

class UploadProcessor:
    """
    Process uploaded documents through the extraction pipeline.
    
    Correct Workflow:
    1. DOCX → PDF (save for OCR later)
    2. Extract metadata from PDF page 1 (Gemini 2.0 Flash-Lite)
    3. PDF → JSON (parse structure)
    4. Update JSON with extracted metadata
    5. Create batch job for entity extraction
    6. Move processed files
    """
    
    def __init__(self, config: Optional[PipelineConfig] = None):
        """
        Initialize upload processor.
        
        Args:
            config: PipelineConfig instance
        """
        self.config = config or PipelineConfig()
        self.docx_converter = DocxConverter()
        
        logger.info(f"UploadProcessor initialized")
        logger.info(f"  Uploads DOCX: {self.config.uploads_docx_dir}")
        logger.info(f"  Uploads PDF: {self.config.uploads_pdf_dir}")
    
    # ==================== Main Processing ====================
    
    def process_all(self) -> ProcessingResult:
        """
        Process all pending uploads.
        
        CORRECT Pipeline Order:
        1. DOCX → PDF conversion (keep PDF for OCR later)
        2. Collect all PDF files
        3. Extract metadata from PDF page 1 (Gemini 2.0 Flash-Lite) ← NEW ORDER
        4. PDF → JSON extraction (using existing parser)
        5. Update JSON with extracted metadata ← NEW
        6. Dedup check (skip already-processed files)
        7. Batch job creation (with semantic chunking)
        8. Move processed files
        
        Returns:
            ProcessingResult with statistics
        """
        start_time = datetime.now()
        result = ProcessingResult()
        
        logger.info("="*60)
        logger.info("Starting upload processing pipeline (CORRECT ORDER)")
        logger.info("="*60)
        
        # Initialize document registry for dedup
        registry, ProcessingPhase = _get_registry()
        if registry:
            logger.info(f"Document registry loaded: {len(registry.list_all())} documents tracked")
        
        # Step 1: Convert DOCX files to PDF (keep PDF for OCR later)
        converted_pdfs = self._convert_docx_files(result)
        
        # Step 2: Get all PDF files (uploaded + converted)
        pdf_files = self._collect_pdf_files(converted_pdfs)
        
        # Step 3: Extract metadata from PDF page 1 (BEFORE JSON parsing)
        pdf_metadata = {}
        if pdf_files:
            pdf_metadata = self._extract_metadata_from_pdfs(pdf_files, result)
        
        # Step 4: Extract PDFs to JSON (with dedup check)
        if pdf_files:
            self._extract_pdfs_to_json(pdf_files, result, registry, ProcessingPhase)
        
        # Step 5: Update JSON files with extracted metadata
        if pdf_metadata and result.json_created > 0:
            self._update_json_with_metadata(pdf_metadata, result)
        
        # Step 6: Create batch job if requested (with chunking + dedup)
        if self.config.create_batch_job and result.json_created > 0:
            self._create_batch_job(result)
        
        # Step 7: Move processed files
        if self.config.move_after_processing and not self.config.dry_run:
            self._move_processed_files(result)
        
        result.duration_seconds = (datetime.now() - start_time).total_seconds()
        
        logger.info("="*60)
        logger.info(f"Pipeline complete in {result.duration_seconds:.2f}s")
        logger.info("="*60)
        
        return result
    
    def watch_and_process(self) -> None:
        """
        Continuously watch for new uploads and process them.
        """
        logger.info(f"Starting watch mode (interval: {self.config.watch_interval}s)")
        logger.info("Press Ctrl+C to stop")
        
        try:
            while True:
                # Check for pending files
                docx_count = len(list(Path(self.config.uploads_docx_dir).glob("*.docx")))
                pdf_count = len(list(Path(self.config.uploads_pdf_dir).glob("*.pdf")))
                
                if docx_count > 0 or pdf_count > 0:
                    logger.info(f"Found {docx_count} DOCX, {pdf_count} PDF files to process")
                    result = self.process_all()
                    
                    # Print summary
                    print(f"\n✓ Processed: {result.docx_converted} DOCX, "
                          f"{result.pdf_processed} PDF → {result.json_created} JSON")
                    if result.errors:
                        print(f"  Errors: {len(result.errors)}")
                else:
                    logger.debug("No files to process, waiting...")
                
                time.sleep(self.config.watch_interval)
                
        except KeyboardInterrupt:
            logger.info("Watch mode stopped by user")
    
    # ==================== Processing Steps ====================
    
    def _convert_docx_files(self, result: ProcessingResult) -> List[Path]:
        """
        Convert DOCX files to PDF.
        
        Returns:
            List of converted PDF paths
        """
        docx_dir = Path(self.config.uploads_docx_dir)
        docx_files = list(docx_dir.glob("*.docx"))
        
        if not docx_files:
            logger.info("No DOCX files to convert")
            return []
        
        logger.info(f"Converting {len(docx_files)} DOCX files to PDF...")
        
        converted_pdfs = []
        pdf_output_dir = Path(self.config.uploads_pdf_dir)
        
        for docx_file in docx_files:
            if self.config.dry_run:
                logger.info(f"  [DRY RUN] Would convert: {docx_file.name}")
                result.docx_converted += 1
                continue
            
            try:
                conversion_result = self.docx_converter.convert_to_pdf(
                    str(docx_file),
                    output_dir=str(pdf_output_dir)
                )
                
                if conversion_result.success:
                    converted_pdfs.append(Path(conversion_result.output_path))
                    result.docx_converted += 1
                    logger.info(f"  ✓ Converted: {docx_file.name}")
                else:
                    result.errors.append(f"DOCX conversion failed: {docx_file.name} - {conversion_result.error}")
                    logger.error(f"  ✗ Failed: {docx_file.name}")
                    
            except Exception as e:
                result.errors.append(f"DOCX conversion error: {docx_file.name} - {str(e)}")
                logger.exception(f"  ✗ Error converting {docx_file.name}")
        
        return converted_pdfs
    
    def _collect_pdf_files(self, converted_pdfs: List[Path]) -> List[Path]:
        """
        Collect all PDF files (uploaded + converted).
        
        Returns:
            List of PDF file paths
        """
        pdf_dir = Path(self.config.uploads_pdf_dir)
        
        # Get uploaded PDFs
        uploaded_pdfs = list(pdf_dir.glob("*.pdf"))
        
        # Combine with converted (avoid duplicates)
        all_pdfs = set(uploaded_pdfs) | set(converted_pdfs)
        
        logger.info(f"Found {len(all_pdfs)} PDF files to process")
        
        return sorted(all_pdfs)
    
    def _extract_pdfs_to_json(
        self,
        pdf_files: List[Path],
        result: ProcessingResult,
        registry=None,
        ProcessingPhase=None,
    ) -> None:
        """
        Extract PDFs to JSON using existing extraction pipeline.
        Includes dedup check: skip files already in registry.
        """
        logger.info(f"Extracting {len(pdf_files)} PDFs to JSON...")
        
        json_output_dir = Path(self.config.json_output_dir)
        
        for pdf_file in pdf_files:
            # Dedup check via registry
            if registry and ProcessingPhase:
                json_file = json_output_dir / f"{pdf_file.stem}.json"
                if json_file.exists():
                    try:
                        with open(json_file, 'r', encoding='utf-8') as f:
                            doc_data = json.load(f)
                        content_str = json.dumps(doc_data, ensure_ascii=False)
                        if not registry.needs_processing(json_file, ProcessingPhase.EXTRACTED, content_str):
                            logger.info(f"  [SKIP] Already processed: {pdf_file.name}")
                            continue
                    except Exception:
                        pass  # If error, proceed with processing
            
            if self.config.dry_run:
                logger.info(f"  [DRY RUN] Would extract: {pdf_file.name}")
                result.pdf_processed += 1
                result.json_created += 1
                continue
            
            try:
                result.pdf_processed += 1
                
                json_file = json_output_dir / f"{pdf_file.stem}.json"
                if json_file.exists():
                    result.json_created += 1
                    
                    # Register in registry if available
                    if registry and ProcessingPhase:
                        try:
                            with open(json_file, 'r', encoding='utf-8') as f:
                                doc_data = json.load(f)
                            registry.register_parsed(pdf_file, json_file, doc_data)
                        except Exception as e:
                            logger.warning(f"  Registry update failed: {e}")
                    
                    logger.info(f"  ✓ JSON exists: {json_file.name}")
                else:
                    logger.warning(
                        f"  ⚠️  PDF extraction not implemented. "
                        f"Please run your existing extraction on: {pdf_file.name}"
                    )
                    
            except Exception as e:
                result.errors.append(f"PDF extraction error: {pdf_file.name} - {str(e)}")
                logger.exception(f"  ✗ Error extracting {pdf_file.name}")
    
    def _extract_metadata_from_pdfs(
        self,
        pdf_files: List[Path],
        result: ProcessingResult,
    ) -> Dict[str, Dict[str, str]]:
        """
        Extract metadata from PDF files BEFORE JSON parsing.
        
        Uses PyMuPDF to read first page text, then Gemini 2.0 Flash-Lite
        for structured metadata extraction.
        
        Args:
            pdf_files: List of PDF file paths
            result: ProcessingResult to update
            
        Returns:
            Dict mapping PDF stem (filename without extension) to metadata dict
        """
        extractor = _get_metadata_extractor()
        if extractor is None:
            logger.warning("Metadata extractor not available, skipping PDF metadata extraction")
            return {}
        
        logger.info(f"Extracting metadata from {len(pdf_files)} PDF files...")
        
        pdf_metadata = {}
        
        for pdf_file in pdf_files:
            try:
                if self.config.dry_run:
                    logger.info(f"  [DRY RUN] Would extract metadata: {pdf_file.name}")
                    continue
                
                metadata = extractor.extract_from_pdf(str(pdf_file))
                
                if metadata:
                    pdf_metadata[pdf_file.stem] = metadata
                    dates = f"issued={metadata.get('issued_date', '?')}, effective={metadata.get('effective_date', '?')}"
                    logger.info(f"  ✓ {pdf_file.name}: {dates}")
                else:
                    logger.warning(f"  ⚠️ No metadata found: {pdf_file.name}")
                    
            except Exception as e:
                result.errors.append(f"PDF metadata error: {pdf_file.name} - {str(e)}")
                logger.error(f"  ✗ {pdf_file.name}: {e}")
        
        return pdf_metadata
    
    def _update_json_with_metadata(
        self,
        pdf_metadata: Dict[str, Dict[str, str]],
        result: ProcessingResult,
    ) -> None:
        """
        Update JSON files with metadata extracted from PDFs.
        
        Args:
            pdf_metadata: Dict mapping PDF stem to metadata dict
            result: ProcessingResult to update
        """
        if not pdf_metadata:
            return
        
        extractor = _get_metadata_extractor()
        if extractor is None:
            return
        
        json_dir = Path(self.config.json_output_dir)
        logger.info(f"Updating {len(pdf_metadata)} JSON files with PDF metadata...")
        
        for stem, metadata in pdf_metadata.items():
            json_file = json_dir / f"{stem}.json"
            
            if not json_file.exists():
                logger.warning(f"  JSON not found for: {stem}")
                continue
            
            try:
                if self.config.dry_run:
                    logger.info(f"  [DRY RUN] Would update: {json_file.name}")
                    continue
                
                if extractor.update_json_metadata(str(json_file), metadata):
                    logger.info(f"  ✓ Updated: {json_file.name}")
                else:
                    logger.warning(f"  ⚠️ Update failed: {json_file.name}")
                    
            except Exception as e:
                result.errors.append(f"JSON update error: {json_file.name} - {str(e)}")
                logger.error(f"  ✗ {json_file.name}: {e}")

    def _extract_metadata(self, result: ProcessingResult, registry=None) -> None:
        """
        Extract metadata (dates) from JSON files using Gemini Flash-Lite.
        Updates both JSON files and registry.
        """
        extractor = _get_metadata_extractor()
        if extractor is None:
            logger.info("Metadata extractor not available, skipping")
            return
        
        json_dir = Path(self.config.json_output_dir)
        json_files = sorted(json_dir.glob("*.json"))
        json_files = [f for f in json_files if not f.name.startswith('_')]
        
        if not json_files:
            return
        
        logger.info(f"Extracting metadata from {len(json_files)} JSON files...")
        
        for jf in json_files:
            try:
                metadata = extractor.extract_from_json(str(jf))
                
                if metadata and (metadata.get("issued_date") or metadata.get("effective_date")):
                    # Update registry if available
                    if registry:
                        from core.document_registry import DocumentRegistry
                        doc_id = DocumentRegistry.generate_doc_id(jf)
                        registry.update_metadata(
                            doc_id,
                            issued_date=metadata.get("issued_date"),
                            effective_date=metadata.get("effective_date"),
                            expiry_date=metadata.get("expiry_date"),
                            issuer=metadata.get("issuer"),
                        )
                    
                    logger.info(
                        f"  ✓ {jf.name}: issued={metadata.get('issued_date')}, "
                        f"effective={metadata.get('effective_date')}"
                    )
                else:
                    logger.info(f"  - {jf.name}: no dates found")
                    
            except Exception as e:
                logger.warning(f"  ✗ Metadata extraction failed for {jf.name}: {e}")
    
    def _create_batch_job(self, result: ProcessingResult) -> None:
        """Create batch job for entity extraction"""
        try:
            from utils.batch_extractor import BatchExtractor
            
            logger.info("Creating batch job for entity extraction...")
            
            extractor = BatchExtractor()
            job_result = extractor.create_batch_job_from_json(
                str(self.config.json_output_dir)
            )
            
            if job_result.jobs:
                result.batch_job_created = True
                result.batch_job_name = job_result.jobs[0].name
                logger.info(f"  ✓ Batch job created: {result.batch_job_name}")
            else:
                logger.warning("  ⚠️  No batch job created (no requests)")
                
        except Exception as e:
            result.errors.append(f"Batch job creation error: {str(e)}")
            logger.exception("  ✗ Error creating batch job")
    
    def _move_processed_files(self, result: ProcessingResult) -> None:
        """Move processed files to processed/ folders"""
        logger.info("Moving processed files...")
        
        # Move DOCX files
        docx_dir = Path(self.config.uploads_docx_dir)
        processed_docx_dir = Path(self.config.processed_docx_dir)
        
        for docx_file in docx_dir.glob("*.docx"):
            try:
                dest = processed_docx_dir / docx_file.name
                shutil.move(str(docx_file), str(dest))
                result.files_moved += 1
                logger.info(f"  → Moved DOCX: {docx_file.name}")
            except Exception as e:
                result.errors.append(f"Move error: {docx_file.name} - {str(e)}")
        
        # Move PDF files
        pdf_dir = Path(self.config.uploads_pdf_dir)
        processed_pdf_dir = Path(self.config.processed_pdf_dir)
        
        for pdf_file in pdf_dir.glob("*.pdf"):
            try:
                dest = processed_pdf_dir / pdf_file.name
                shutil.move(str(pdf_file), str(dest))
                result.files_moved += 1
                logger.info(f"  → Moved PDF: {pdf_file.name}")
            except Exception as e:
                result.errors.append(f"Move error: {pdf_file.name} - {str(e)}")
    
    # ==================== Status Methods ====================
    
    def get_status(self) -> Dict[str, Any]:
        """Get current status of upload folders"""
        return {
            "uploads": {
                "docx": len(list(Path(self.config.uploads_docx_dir).glob("*.docx"))),
                "pdf": len(list(Path(self.config.uploads_pdf_dir).glob("*.pdf"))),
            },
            "processed": {
                "docx": len(list(Path(self.config.processed_docx_dir).glob("*.docx"))),
                "pdf": len(list(Path(self.config.processed_pdf_dir).glob("*.pdf"))),
            },
            "json_files": len(list(Path(self.config.json_output_dir).glob("*.json"))),
        }


# ==================== CLI Interface ====================

def main():
    """CLI interface for upload processing"""
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s'
    )
    
    parser = argparse.ArgumentParser(
        description="Process uploaded documents through extraction pipeline"
    )
    
    # Mode
    parser.add_argument(
        "--watch", "-w",
        action="store_true",
        help="Watch mode - continuously process new uploads"
    )
    parser.add_argument(
        "--watch-interval",
        type=int,
        default=30,
        help="Watch interval in seconds (default: 30)"
    )
    
    # Options
    parser.add_argument(
        "--batch", "-b",
        action="store_true",
        help="Create batch job for entity extraction after processing"
    )
    parser.add_argument(
        "--no-move",
        action="store_true",
        help="Don't move files after processing"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Dry run - don't actually process or move files"
    )
    
    # Paths
    parser.add_argument(
        "--data-dir",
        default="data",
        help="Base data directory (default: data)"
    )
    
    # Status
    parser.add_argument(
        "--status", "-s",
        action="store_true",
        help="Show current status and exit"
    )
    
    args = parser.parse_args()
    
    # Configure pipeline
    config = PipelineConfig(
        data_dir=args.data_dir,
        move_after_processing=not args.no_move,
        create_batch_job=args.batch,
        dry_run=args.dry_run,
        watch_interval=args.watch_interval,
    )
    
    processor = UploadProcessor(config)
    
    # Status mode
    if args.status:
        status = processor.get_status()
        print(f"\n{'='*50}")
        print("Upload Processor Status")
        print(f"{'='*50}")
        print(f"  Pending DOCX: {status['uploads']['docx']}")
        print(f"  Pending PDF: {status['uploads']['pdf']}")
        print(f"  Processed DOCX: {status['processed']['docx']}")
        print(f"  Processed PDF: {status['processed']['pdf']}")
        print(f"  JSON files: {status['json_files']}")
        print(f"{'='*50}")
        return
    
    # Watch mode
    if args.watch:
        processor.watch_and_process()
        return
    
    # Single run
    result = processor.process_all()
    
    # Print results
    print(f"\n{'='*60}")
    print("Processing Result")
    print(f"{'='*60}")
    print(f"  DOCX converted: {result.docx_converted}")
    print(f"  PDF processed: {result.pdf_processed}")
    print(f"  JSON created: {result.json_created}")
    print(f"  Files moved: {result.files_moved}")
    
    if result.batch_job_created:
        print(f"  Batch job: {result.batch_job_name}")
    
    print(f"  Duration: {result.duration_seconds:.2f}s")
    
    if result.errors:
        print(f"\n  Errors ({len(result.errors)}):")
        for err in result.errors[:5]:
            print(f"    - {err}")
        if len(result.errors) > 5:
            print(f"    ... and {len(result.errors) - 5} more")
    
    print(f"{'='*60}")


if __name__ == "__main__":
    main()
