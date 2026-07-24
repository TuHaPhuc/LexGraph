"""
Convert DOCX to JSON - CLI Tool
================================
Batch convert Vietnamese legal documents from DOCX to JSON.

Usage:
    python scripts/convert_docx_to_json.py                    # Use default paths from settings
    python scripts/convert_docx_to_json.py data/raw data/inputs  # Custom paths
"""

import sys
import json
import logging
from pathlib import Path
from typing import List, Dict, Optional

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent))

from docx_parser.parser import LegalDocumentParser
from config.settings import RAW_DOCX_PATH, INPUT_DATA_PATH


# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('conversion.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


class DOCXToJSONConverter:
    """Batch converter for legal documents"""
    
    def __init__(self, input_dir: str, output_dir: str):
        self.input_dir = Path(input_dir)
        self.output_dir = Path(output_dir)
        self.parser = LegalDocumentParser()
        self.stats = {
            'total_files': 0,
            'successful': 0,
            'failed': 0,
            'results': []
        }
    
    def find_docx_files(self) -> List[Path]:
        """Find all DOCX files in input directory"""
        docx_files = list(self.input_dir.glob('*.docx'))
        # Filter out temp files
        docx_files = [f for f in docx_files if not f.name.startswith('~$')]
        return sorted(docx_files)
    
    def convert_single_file(self, docx_path: Path) -> Dict:
        """Convert single DOCX file"""
        try:
            logger.info(f"\n{'='*70}")
            logger.info(f"Converting: {docx_path.name}")
            logger.info(f"{'='*70}")
            
            # Generate output filename
            output_name = docx_path.stem + '.json'
            output_path = self.output_dir / output_name
            
            # Parse and save
            result = self.parser.parse_and_save(
                str(docx_path),
                str(output_path),
                pretty=True
            )
            
            # Collect statistics with full metadata
            metadata = result['law_metadata']
            
            stats = {
                'filename': docx_path.name,
                'law_metadata': metadata,
                'status': 'SUCCESS'
            }
            
            logger.info(f"✓ SUCCESS: {metadata['total_chapters']} chapters, {metadata['total_articles']} articles")
            
            self.stats['successful'] += 1
            return stats
            
        except Exception as e:
            logger.error(f"✗ FAILED: {docx_path.name}")
            logger.error(f"  Error: {str(e)}", exc_info=True)
            
            stats = {
                'filename': docx_path.name,
                'status': 'FAILED',
                'error': str(e)
            }
            
            self.stats['failed'] += 1
            return stats
    
    def convert_all(self):
        """Convert all DOCX files in input directory"""
        # Find files
        docx_files = self.find_docx_files()
        self.stats['total_files'] = len(docx_files)
        
        logger.info(f"\n{'#'*70}")
        logger.info(f"DOCX to JSON Conversion")
        logger.info(f"{'#'*70}")
        logger.info(f"Input directory:  {self.input_dir}")
        logger.info(f"Output directory: {self.output_dir}")
        logger.info(f"Files found:      {len(docx_files)}")
        logger.info(f"{'#'*70}\n")
        
        # Create output directory
        self.output_dir.mkdir(parents=True, exist_ok=True)
        
        # Convert each file
        for docx_path in docx_files:
            stats = self.convert_single_file(docx_path)
            self.stats['results'].append(stats)
        
        # Print summary
        self._print_summary()
        
        # Save statistics
        self._save_statistics()
    
    def _print_summary(self):
        """Print conversion summary"""
        logger.info(f"\n{'='*70}")
        logger.info("CONVERSION SUMMARY")
        logger.info(f"{'='*70}")
        logger.info(f"Total files:     {self.stats['total_files']}")
        logger.info(f"Successful:      {self.stats['successful']}")
        logger.info(f"Failed:          {self.stats['failed']}")
        logger.info(f"{'='*70}\n")
        
        # Detailed results
        logger.info("DETAILED RESULTS:")
        logger.info(f"{'='*70}")
        
        for result in self.stats['results']:
            if result['status'] == 'SUCCESS':
                metadata = result['law_metadata']
                logger.info(f"✓ {result['filename']}")
                logger.info(f"  {metadata['law_type']} số {metadata['law_number']}")
                logger.info(f"  {metadata['law_name'][:60]}...")
                logger.info(f"  → {metadata['total_chapters']} chapters, {metadata['total_articles']} articles\n")
            else:
                logger.info(f"✗ {result['filename']}")
                logger.info(f"  Error: {result['error']}\n")
        
        logger.info(f"{'='*70}")
        
        # Total statistics
        total_chapters = sum(r['law_metadata']['total_chapters'] for r in self.stats['results'] if r['status'] == 'SUCCESS')
        total_articles = sum(r['law_metadata']['total_articles'] for r in self.stats['results'] if r['status'] == 'SUCCESS')
        
        logger.info(f"TOTAL EXTRACTED:")
        logger.info(f"  Chapters:  {total_chapters}")
        logger.info(f"  Articles:  {total_articles}")
        logger.info(f"{'='*70}\n")
    
    def _save_statistics(self):
        """Save conversion statistics to JSON"""
        stats_path = self.output_dir / '_conversion_statistics.json'
        
        with open(stats_path, 'w', encoding='utf-8') as f:
            json.dump(self.stats, f, ensure_ascii=False, indent=2)
        
        logger.info(f"Statistics saved to: {stats_path}")


def main():
    """Main CLI entry point"""
    import argparse
    
    parser = argparse.ArgumentParser(
        description='Convert Vietnamese legal documents from DOCX to JSON',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=f"""
Examples:
  # Use default paths: {RAW_DOCX_PATH} -> {INPUT_DATA_PATH}
  python scripts/convert_docx_to_json.py
  
  # Convert all DOCX files in data/raw to data/inputs
  python scripts/convert_docx_to_json.py data/raw data/inputs
  
  # Convert with custom paths
  python scripts/convert_docx_to_json.py ./raw_docs ./output_json
        """
    )
    
    parser.add_argument(
        'input_dir',
        type=str,
        nargs='?',
        default=RAW_DOCX_PATH,
        help=f'Directory containing DOCX files (default: {RAW_DOCX_PATH})'
    )
    
    parser.add_argument(
        'output_dir',
        type=str,
        nargs='?',
        default=INPUT_DATA_PATH,
        help=f'Directory to save JSON files (default: {INPUT_DATA_PATH})'
    )
    
    parser.add_argument(
        '-s', '--single',
        type=str,
        metavar='FILE',
        help='Convert single file instead of batch'
    )
    
    args = parser.parse_args()
    
    # Ensure directories exist
    Path(args.input_dir).mkdir(parents=True, exist_ok=True)
    Path(args.output_dir).mkdir(parents=True, exist_ok=True)
    
    logger.info(f"Input directory: {args.input_dir}")
    logger.info(f"Output directory: {args.output_dir}")
    
    if args.single:
        # Single file conversion
        converter = DOCXToJSONConverter(args.input_dir, args.output_dir)
        docx_path = Path(args.input_dir) / args.single
        
        if not docx_path.exists():
            logger.error(f"File not found: {docx_path}")
            sys.exit(1)
        
        result = converter.convert_single_file(docx_path)
        
        if result['status'] == 'FAILED':
            sys.exit(1)
    else:
        # Batch conversion
        converter = DOCXToJSONConverter(args.input_dir, args.output_dir)
        converter.convert_all()
        
        if converter.stats['failed'] > 0:
            sys.exit(1)


if __name__ == '__main__':
    main()
