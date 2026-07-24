"""
Script to parse all PDF files in raw-pdf folder using Landing AI Parse API (DPT-2 model)
and save the results as JSON files.
Handles large PDFs by splitting them into chunks (max 80 pages per chunk).
"""

import os
import json
import requests
from pathlib import Path
from dotenv import load_dotenv
import time
from pypdf import PdfReader, PdfWriter

# Load environment variables
load_dotenv()

# Configuration
API_KEY = os.getenv('LANDING_AI_API_KEY')
API_URL = 'https://api.va.landing.ai/v1/ade/parse'
MODEL = 'dpt-2-latest'
MAX_PAGES_PER_CHUNK = 80  # Safe limit (API max is 100)
PDF_DIR = Path('D:/project_2026/legal-graph/data/raw-pdf')
OUTPUT_DIR = Path('D:/project_2026/legal-graph/data/parsed-json')
TEMP_DIR = Path('D:/project_2026/legal-graph/data/temp-splits')

# Create directories if they don't exist
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
TEMP_DIR.mkdir(parents=True, exist_ok=True)

def get_pdf_page_count(pdf_path: Path) -> int:
    """Get the number of pages in a PDF file"""
    try:
        reader = PdfReader(pdf_path)
        return len(reader.pages)
    except Exception as e:
        print(f"Error reading PDF {pdf_path.name}: {e}")
        return 0

def split_pdf(pdf_path: Path, max_pages: int = MAX_PAGES_PER_CHUNK) -> list:
    """
    Split a PDF into chunks of max_pages
    
    Args:
        pdf_path: Path to the PDF file
        max_pages: Maximum pages per chunk
        
    Returns:
        list: List of paths to split PDF files
    """
    reader = PdfReader(pdf_path)
    total_pages = len(reader.pages)
    
    if total_pages <= max_pages:
        return [pdf_path]
    
    print(f"  Splitting {pdf_path.name} ({total_pages} pages) into chunks of {max_pages} pages...")
    
    split_files = []
    base_name = pdf_path.stem
    
    for chunk_num, start_page in enumerate(range(0, total_pages, max_pages), 1):
        end_page = min(start_page + max_pages, total_pages)
        
        # Create chunk filename
        chunk_filename = f"{base_name}_chunk{chunk_num}.pdf"
        chunk_path = TEMP_DIR / chunk_filename
        
        # Write chunk
        writer = PdfWriter()
        for page_num in range(start_page, end_page):
            writer.add_page(reader.pages[page_num])
        
        with open(chunk_path, 'wb') as output_file:
            writer.write(output_file)
        
        split_files.append(chunk_path)
        print(f"    Created chunk {chunk_num}: pages {start_page+1}-{end_page} -> {chunk_filename}")
    
    return split_files

def merge_parse_results(results: list) -> dict:
    """
    Merge multiple parse results into one
    
    Args:
        results: List of parse result dictionaries
        
    Returns:
        dict: Merged result
    """
    if not results:
        return None
    
    if len(results) == 1:
        return results[0]
    
    # Merge results
    merged = {
        'markdown': '',
        'chunks': [],
        'grounding': {},
        'metadata': results[0].get('metadata', {})
    }
    
    # Merge markdown
    for result in results:
        if 'markdown' in result:
            merged['markdown'] += result['markdown'] + '\n\n'
    
    # Merge chunks
    for result in results:
        if 'chunks' in result:
            merged['chunks'].extend(result['chunks'])
    
    # Merge grounding
    for result in results:
        if 'grounding' in result:
            merged['grounding'].update(result['grounding'])
    
    return merged

def parse_pdf(pdf_path: Path) -> dict:
    """
    Parse a PDF file using Landing AI Parse API
    
    Args:
        pdf_path: Path to the PDF file
        
    Returns:
        dict: Parsed response from the API
    """
    print(f"Parsing: {pdf_path.name}")
    
    headers = {
        'Authorization': f'Bearer {API_KEY}'
    }
    
    files = {
        'document': (pdf_path.name, open(pdf_path, 'rb'), 'application/pdf'),
        'model': (None, MODEL)
    }
    
    try:
        response = requests.post(API_URL, headers=headers, files=files)
        response.raise_for_status()
        
        result = response.json()
        print(f"✓ Successfully parsed: {pdf_path.name}")
        return result
        
    except requests.exceptions.RequestException as e:
        print(f"✗ Error parsing {pdf_path.name}: {str(e)}")
        if hasattr(e.response, 'text'):
            print(f"Response: {e.response.text}")
        return None
    finally:
        files['document'][1].close()

def save_result(result: dict, pdf_name: str):
    """
    Save parsing result to JSON file
    
    Args:
        result: The parsed result from API
        pdf_name: Original PDF filename
    """
    if result is None:
        return
    
    # Create output filename (replace .pdf with .json)
    output_filename = pdf_name.replace('.pdf', '_parsed.json')
    output_path = OUTPUT_DIR / output_filename
    
    # Save to JSON file
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    
    print(f"  Saved to: {output_path}")
    
    # Also save markdown to separate file if available
    if 'markdown' in result:
        markdown_filename = pdf_name.replace('.pdf', '_parsed.md')
        markdown_path = OUTPUT_DIR / markdown_filename
        with open(markdown_path, 'w', encoding='utf-8') as f:
            f.write(result['markdown'])
        print(f"  Saved markdown to: {markdown_path}")

def main():
    """
    Main function to parse all PDF files
    """
    print("=" * 80)
    print("Landing AI PDF Parser - DPT-2")
    print("=" * 80)
    print(f"Input directory: {PDF_DIR}")
    print(f"Output directory: {OUTPUT_DIR}")
    print(f"Model: {MODEL}")
    print("=" * 80)
    
    if not API_KEY:
        print("ERROR: LANDING_AI_API_KEY not found in .env file")
        return
    
    # Get all PDF files
    pdf_files = list(PDF_DIR.glob('*.pdf'))
    
    if not pdf_files:
        print(f"No PDF files found in {PDF_DIR}")
        return
    
    print(f"\nFound {len(pdf_files)} PDF files to parse\n")
    
    # Process each PDF
    successful = 0
    failed = 0
    
    for i, pdf_path in enumerate(pdf_files, 1):
        print(f"\n[{i}/{len(pdf_files)}] Processing: {pdf_path.name}")
        print("-" * 80)
        
        # Check if already processed
        output_filename = pdf_path.name.replace('.pdf', '_parsed.json')
        output_path = OUTPUT_DIR / output_filename
        if output_path.exists():
            print(f"  ⊙ Already processed, skipping...")
            successful += 1
            continue
        
        # Check page count
        page_count = get_pdf_page_count(pdf_path)
        print(f"  Pages: {page_count}")
        
        if page_count == 0:
            print(f"  ✗ Failed to read PDF")
            failed += 1
            continue
        
        # Split PDF if necessary
        chunks = split_pdf(pdf_path, MAX_PAGES_PER_CHUNK)
        print(f"  Processing {len(chunks)} chunk(s)...")
        
        # Parse each chunk
        chunk_results = []
        all_chunks_successful = True
        
        for chunk_idx, chunk_path in enumerate(chunks, 1):
            if len(chunks) > 1:
                print(f"\n  Parsing chunk {chunk_idx}/{len(chunks)}: {chunk_path.name}")
            
            result = parse_pdf(chunk_path)
            
            if result:
                chunk_results.append(result)
            else:
                all_chunks_successful = False
                break
            
            # Small delay between chunk parsing
            if chunk_idx < len(chunks):
                time.sleep(5)
        
        # Clean up temporary chunk files
        if len(chunks) > 1:
            for chunk_path in chunks:
                if chunk_path != pdf_path and chunk_path.exists():
                    chunk_path.unlink()
                    print(f"  Cleaned up: {chunk_path.name}")
        
        # Merge results and save
        if all_chunks_successful and chunk_results:
            merged_result = merge_parse_results(chunk_results)
            save_result(merged_result, pdf_path.name)
            successful += 1
            print(f"  ✓ Successfully processed {pdf_path.name}")
        else:
            failed += 1
            print(f"  ✗ Failed to process {pdf_path.name}")
        
        # Delay between different PDF files
        if i < len(pdf_files):
            time.sleep(5)
    
    # Summary
    print("\n" + "=" * 80)
    print("SUMMARY")
    print("=" * 80)
    print(f"Total files: {len(pdf_files)}")
    print(f"Successfully parsed: {successful}")
    print(f"Failed: {failed}")
    print(f"Output directory: {OUTPUT_DIR}")
    print("=" * 80)

if __name__ == "__main__":
    main()
