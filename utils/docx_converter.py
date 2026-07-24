"""
DOCX to PDF Converter for Legal Knowledge Graph
===============================================
Convert DOCX files to PDF using LibreOffice (Linux) or docx2pdf (Windows).

The project pipeline works with PDF files for parsing via Landing AI,
so DOCX files need to be converted first.

Usage:
    from utils.docx_converter import DocxConverter
    
    converter = DocxConverter()
    pdf_path = converter.convert_to_pdf("document.docx", output_dir="data/raw-pdf")
"""

import os
import sys
import subprocess
import shutil
import logging
from pathlib import Path
from typing import Optional, List, Tuple
from dataclasses import dataclass, field
from datetime import datetime

logger = logging.getLogger(__name__)


@dataclass
class ConversionResult:
    """Result of a single file conversion"""
    source_path: str
    output_path: Optional[str]
    success: bool
    error: Optional[str] = None
    processing_time: float = 0.0
    
    def to_dict(self):
        return {
            "source_path": self.source_path,
            "output_path": self.output_path,
            "success": self.success,
            "error": self.error,
            "processing_time": round(self.processing_time, 2),
        }


@dataclass
class BatchConversionResult:
    """Result of batch conversion"""
    total_files: int
    successful: int
    failed: int
    results: List[ConversionResult] = field(default_factory=list)
    processed_at: str = field(default_factory=lambda: datetime.now().isoformat())
    
    def to_dict(self):
        return {
            "total_files": self.total_files,
            "successful": self.successful,
            "failed": self.failed,
            "results": [r.to_dict() for r in self.results],
            "processed_at": self.processed_at,
        }


class DocxConverter:
    """
    DOCX to PDF converter using LibreOffice.
    
    On Linux: Uses `libreoffice --headless` command
    On Windows: Can use docx2pdf library as alternative
    
    Attributes:
        output_dir: Default directory for PDF output
        keep_original: Whether to keep original DOCX after conversion
    """
    
    def __init__(
        self,
        output_dir: str = "data/raw-pdf",
        keep_original: bool = True,
        libreoffice_path: Optional[str] = None
    ):
        """
        Initialize converter.
        
        Args:
            output_dir: Default output directory for PDFs
            keep_original: Keep original DOCX files (default: True)
            libreoffice_path: Custom path to LibreOffice executable
        """
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.keep_original = keep_original
        
        # Find LibreOffice
        self.libreoffice_path = libreoffice_path or self._find_libreoffice()
        
        if not self.libreoffice_path:
            logger.warning(
                "LibreOffice not found. Install with: sudo apt install libreoffice"
            )
    
    def _find_libreoffice(self) -> Optional[str]:
        """Find LibreOffice executable"""
        # Common locations
        candidates = [
            "libreoffice",  # System PATH
            "/usr/bin/libreoffice",
            "/usr/bin/soffice",
            "/snap/bin/libreoffice",
            "soffice",
        ]
        
        for candidate in candidates:
            if shutil.which(candidate):
                logger.debug(f"Found LibreOffice at: {candidate}")
                return candidate
        
        return None
    
    def is_available(self) -> bool:
        """Check if LibreOffice is available"""
        return self.libreoffice_path is not None
    
    def convert_to_pdf(
        self,
        docx_path: str,
        output_dir: Optional[str] = None,
        output_filename: Optional[str] = None
    ) -> ConversionResult:
        """
        Convert DOCX to PDF.
        
        Args:
            docx_path: Path to DOCX file
            output_dir: Optional output directory (defaults to self.output_dir)
            output_filename: Optional custom output filename (without extension)
            
        Returns:
            ConversionResult with success status and output path
        """
        import time
        start_time = time.time()
        
        docx_path = Path(docx_path)
        
        if not docx_path.exists():
            return ConversionResult(
                source_path=str(docx_path),
                output_path=None,
                success=False,
                error=f"File not found: {docx_path}"
            )
        
        if not self.is_available():
            return ConversionResult(
                source_path=str(docx_path),
                output_path=None,
                success=False,
                error="LibreOffice not available"
            )
        
        # Determine output path
        output_dir = Path(output_dir) if output_dir else self.output_dir
        output_dir.mkdir(parents=True, exist_ok=True)
        
        if output_filename:
            output_name = f"{output_filename}.pdf"
        else:
            output_name = docx_path.stem + ".pdf"
        
        output_path = output_dir / output_name
        
        try:
            # Run LibreOffice conversion
            cmd = [
                self.libreoffice_path,
                "--headless",
                "--convert-to", "pdf",
                "--outdir", str(output_dir),
                str(docx_path)
            ]
            
            logger.info(f"Converting: {docx_path.name} → {output_name}")
            
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=300  # 5 minutes timeout
            )
            
            if result.returncode != 0:
                error_msg = result.stderr or result.stdout or "Unknown error"
                return ConversionResult(
                    source_path=str(docx_path),
                    output_path=None,
                    success=False,
                    error=f"LibreOffice error: {error_msg}",
                    processing_time=time.time() - start_time
                )
            
            # LibreOffice outputs with same stem name, rename if needed
            actual_output = output_dir / (docx_path.stem + ".pdf")
            if actual_output != output_path and actual_output.exists():
                actual_output.rename(output_path)
            
            if not output_path.exists():
                return ConversionResult(
                    source_path=str(docx_path),
                    output_path=None,
                    success=False,
                    error="PDF file not created",
                    processing_time=time.time() - start_time
                )
            
            logger.info(f"✓ Converted: {output_path.name}")
            
            return ConversionResult(
                source_path=str(docx_path),
                output_path=str(output_path),
                success=True,
                processing_time=time.time() - start_time
            )
            
        except subprocess.TimeoutExpired:
            return ConversionResult(
                source_path=str(docx_path),
                output_path=None,
                success=False,
                error="Conversion timed out (5 minutes)",
                processing_time=time.time() - start_time
            )
        except Exception as e:
            return ConversionResult(
                source_path=str(docx_path),
                output_path=None,
                success=False,
                error=str(e),
                processing_time=time.time() - start_time
            )
    
    def convert_batch(
        self,
        input_dir: str,
        output_dir: Optional[str] = None,
        move_processed: bool = True,
        processed_dir: Optional[str] = None
    ) -> BatchConversionResult:
        """
        Convert all DOCX files in a directory.
        
        Args:
            input_dir: Directory containing DOCX files
            output_dir: Output directory for PDFs
            move_processed: Move processed DOCX files to another directory
            processed_dir: Directory for processed files
            
        Returns:
            BatchConversionResult with all conversion results
        """
        input_dir = Path(input_dir)
        output_dir = Path(output_dir) if output_dir else self.output_dir
        
        # Find DOCX files
        docx_files = list(input_dir.glob("*.docx"))
        # Filter out temp files
        docx_files = [f for f in docx_files if not f.name.startswith("~$")]
        
        if not docx_files:
            logger.info(f"No DOCX files found in: {input_dir}")
            return BatchConversionResult(
                total_files=0,
                successful=0,
                failed=0,
            )
        
        logger.info(f"Found {len(docx_files)} DOCX files to convert")
        
        results = []
        successful = 0
        failed = 0
        
        for docx_file in docx_files:
            result = self.convert_to_pdf(str(docx_file), str(output_dir))
            results.append(result)
            
            if result.success:
                successful += 1
                
                # Move processed file
                if move_processed and processed_dir:
                    processed_path = Path(processed_dir)
                    processed_path.mkdir(parents=True, exist_ok=True)
                    dest = processed_path / docx_file.name
                    shutil.move(str(docx_file), str(dest))
                    logger.info(f"  Moved to: {dest}")
            else:
                failed += 1
                logger.error(f"  Failed: {result.error}")
        
        batch_result = BatchConversionResult(
            total_files=len(docx_files),
            successful=successful,
            failed=failed,
            results=results,
        )
        
        logger.info(
            f"\n✓ Batch conversion complete: "
            f"{successful}/{len(docx_files)} successful, {failed} failed"
        )
        
        return batch_result


def check_libreoffice():
    """Check if LibreOffice is installed and return version"""
    converter = DocxConverter()
    
    if not converter.is_available():
        print("❌ LibreOffice not found!")
        print("   Install with: sudo apt install libreoffice")
        return False
    
    # Get version
    try:
        result = subprocess.run(
            [converter.libreoffice_path, "--version"],
            capture_output=True,
            text=True
        )
        version = result.stdout.strip()
        print(f"✓ LibreOffice found: {version}")
        return True
    except Exception as e:
        print(f"⚠️  LibreOffice found but error getting version: {e}")
        return True


if __name__ == "__main__":
    import argparse
    
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s'
    )
    
    parser = argparse.ArgumentParser(description="Convert DOCX to PDF")
    parser.add_argument("input", nargs="?", help="Input DOCX file or directory")
    parser.add_argument("-o", "--output", help="Output directory", default="data/raw-pdf")
    parser.add_argument("--check", action="store_true", help="Check LibreOffice installation")
    parser.add_argument("--move", action="store_true", help="Move processed files")
    parser.add_argument("--processed-dir", help="Directory for processed files", default="data/processed/docx")
    
    args = parser.parse_args()
    
    if args.check:
        check_libreoffice()
        sys.exit(0)
    
    if not args.input:
        parser.print_help()
        sys.exit(1)
    
    converter = DocxConverter(output_dir=args.output)
    
    input_path = Path(args.input)
    
    if input_path.is_dir():
        result = converter.convert_batch(
            str(input_path),
            args.output,
            move_processed=args.move,
            processed_dir=args.processed_dir
        )
        print(f"\nTotal: {result.total_files}, Success: {result.successful}, Failed: {result.failed}")
    else:
        result = converter.convert_to_pdf(str(input_path), args.output)
        if result.success:
            print(f"✓ Converted: {result.output_path}")
        else:
            print(f"✗ Failed: {result.error}")
