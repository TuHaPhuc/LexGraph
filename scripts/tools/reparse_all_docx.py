"""
Re-parse all DOCX files to JSON after fixing the duplicate article bug.
"""
import sys
import shutil
from pathlib import Path
from datetime import datetime

# Add parent to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from scripts.docx_parser.parser import LegalDocumentParser

def main():
    # Paths
    raw_dir = Path("data/raw")
    inputs_dir = Path("data/inputs")
    backup_dir = Path(f"data/inputs_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}")
    
    # Backup existing JSON files
    if inputs_dir.exists():
        print(f"📦 Backing up existing JSON files to: {backup_dir}")
        shutil.copytree(inputs_dir, backup_dir)
        print(f"   ✓ Backup complete")
    
    # Get all DOCX files
    docx_files = list(raw_dir.glob("*.docx"))
    print(f"\n📄 Found {len(docx_files)} DOCX files to parse\n")
    
    # Parse each file
    parser = LegalDocumentParser()
    success = 0
    failed = []
    
    for docx_path in sorted(docx_files):
        try:
            # Output JSON with same name
            json_name = docx_path.stem + ".json"
            output_path = inputs_dir / json_name
            
            print(f"Processing: {docx_path.name}")
            result = parser.parse_and_save(str(docx_path), str(output_path))
            
            # Verify no duplicates
            chapters = result.get('chapters', [])
            if result.get('parts'):
                chapters = [c for p in result['parts'] for c in p['chapters']]
            
            # Check for duplicate articles
            all_articles = []
            for ch in chapters:
                for art in ch.get('articles', []):
                    all_articles.append(art.get('article_number', ''))
            
            duplicates = [a for a in all_articles if all_articles.count(a) > 1]
            if duplicates:
                print(f"   ⚠️  Warning: Found duplicate articles: {set(duplicates)}")
            else:
                print(f"   ✓ No duplicate articles")
            
            success += 1
            
        except Exception as e:
            print(f"   ❌ Error: {e}")
            failed.append((docx_path.name, str(e)))
    
    # Summary
    print(f"\n{'='*60}")
    print(f"SUMMARY: {success}/{len(docx_files)} files parsed successfully")
    if failed:
        print(f"\nFailed files:")
        for name, err in failed:
            print(f"  - {name}: {err}")
    print(f"{'='*60}")

if __name__ == "__main__":
    main()
