#!/usr/bin/env python3
"""
Cleanup Duplicate Files Script
==============================
Removes duplicate PDF and related files based on law_number.
Keeps the original file (without suffix like _(1)), removes duplicates.

Usage:
    python scripts/tools/cleanup_duplicates.py --dry-run   # Preview only
    python scripts/tools/cleanup_duplicates.py             # Actually delete
"""

import os
import sys
import json
import glob
import argparse
from pathlib import Path
from collections import defaultdict

PROJECT_ROOT = Path(__file__).parent.parent.parent
DATA_DIR = PROJECT_ROOT / "data"

PDF_DIR = DATA_DIR / "uploads" / "pdf"
METADATA_DIR = DATA_DIR / "metadata"
PARSED_DIR = DATA_DIR / "inputs-append"
BATCH_OUTPUT_DIR = DATA_DIR / "batch_outputs"


def find_duplicates():
    """Find files with duplicate law_numbers"""
    law_number_to_files = defaultdict(list)
    
    for meta_file in METADATA_DIR.glob("*.meta.json"):
        try:
            with open(meta_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
            law_number = data.get('metadata', {}).get('law_number', '')
            source_file = data.get('source_file', '')
            if law_number and source_file:
                law_number_to_files[law_number].append({
                    'meta_file': str(meta_file),
                    'source_file': source_file,
                    'pdf_file': str(PDF_DIR / source_file),
                })
        except Exception as e:
            print(f"Warning: Failed to read {meta_file}: {e}")
    
    # Find duplicates (law_number with > 1 file)
    duplicates = {k: v for k, v in law_number_to_files.items() if len(v) > 1}
    return duplicates


def choose_file_to_keep(files):
    """
    Choose which file to keep from duplicates.
    Strategy: Keep the one WITHOUT suffix like _(1), _(2), etc.
    If all have suffix, keep the one with lowest number.
    """
    import re
    
    def get_suffix_number(filename):
        """Extract suffix number from filename like 'name_(1).pdf' -> 1"""
        match = re.search(r'_\((\d+)\)\.pdf$', filename)
        if match:
            return int(match.group(1))
        return 0  # No suffix = highest priority (keep)
    
    # Sort by suffix number (0 = no suffix = keep)
    sorted_files = sorted(files, key=lambda f: get_suffix_number(f['source_file']))
    
    to_keep = sorted_files[0]
    to_delete = sorted_files[1:]
    
    return to_keep, to_delete


def find_related_files(source_file):
    """Find all related files for a given PDF source file"""
    stem = Path(source_file).stem
    related = []
    
    # Metadata file
    meta_file = METADATA_DIR / f"{stem}.meta.json"
    if meta_file.exists():
        related.append(str(meta_file))
    
    # Parsed JSON file
    parsed_file = PARSED_DIR / f"{stem}.json"
    if parsed_file.exists():
        related.append(str(parsed_file))
    
    # PDF file
    pdf_file = PDF_DIR / source_file
    if pdf_file.exists():
        related.append(str(pdf_file))
    
    return related


def cleanup_duplicates(dry_run=True):
    """Main cleanup function"""
    duplicates = find_duplicates()
    
    print(f"\n{'='*60}")
    print(f"DUPLICATE CLEANUP {'(DRY RUN)' if dry_run else '(LIVE)'}")
    print(f"{'='*60}")
    print(f"Found {len(duplicates)} law_numbers with duplicates")
    
    total_files_to_delete = 0
    all_files_to_delete = []
    
    for law_number, files in duplicates.items():
        to_keep, to_delete = choose_file_to_keep(files)
        
        print(f"\n[{law_number}]")
        print(f"  KEEP: {to_keep['source_file']}")
        
        for f in to_delete:
            related = find_related_files(f['source_file'])
            print(f"  DELETE: {f['source_file']} (+{len(related)-1} related files)")
            all_files_to_delete.extend(related)
            total_files_to_delete += len(related)
    
    print(f"\n{'='*60}")
    print(f"SUMMARY")
    print(f"{'='*60}")
    print(f"Total files to delete: {total_files_to_delete}")
    print(f"  - PDFs: {sum(1 for f in all_files_to_delete if f.endswith('.pdf'))}")
    print(f"  - Metadata: {sum(1 for f in all_files_to_delete if f.endswith('.meta.json'))}")
    print(f"  - Parsed JSON: {sum(1 for f in all_files_to_delete if f.endswith('.json') and not f.endswith('.meta.json'))}")
    
    if dry_run:
        print(f"\n⚠️  DRY RUN - No files deleted")
        print(f"Run without --dry-run to actually delete files")
    else:
        print(f"\n🗑️  Deleting files...")
        deleted = 0
        for f in all_files_to_delete:
            try:
                if os.path.exists(f):
                    os.remove(f)
                    deleted += 1
                    print(f"  Deleted: {Path(f).name}")
            except Exception as e:
                print(f"  Failed to delete {f}: {e}")
        
        print(f"\n✅ Deleted {deleted} files")
    
    return all_files_to_delete


def main():
    parser = argparse.ArgumentParser(description='Cleanup duplicate PDF and related files')
    parser.add_argument('--dry-run', action='store_true', 
                        help='Preview only, do not delete files')
    args = parser.parse_args()
    
    cleanup_duplicates(dry_run=args.dry_run)


if __name__ == "__main__":
    main()
