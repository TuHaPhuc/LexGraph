"""
PDF Service for parsing specific pages of legal documents using LandingAI API.
Supports caching to avoid re-parsing the same pages.
"""

import os
import json
import re
import requests
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from pypdf import PdfReader, PdfWriter
import base64
import io
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Configuration
API_KEY = os.getenv('LANDING_AI_API_KEY')
API_URL = 'https://api.va.landing.ai/v1/ade/parse'
MODEL = 'dpt-1'

# Paths
BASE_DIR = Path(__file__).parent.parent
# Multiple PDF directories to search (order matters - first match wins)
PDF_DIRS = [
    BASE_DIR / 'data' / 'raw-pdf',
    BASE_DIR / 'data' / 'raw-pdf-split',
    BASE_DIR / 'data' / 'uploads' / 'pdf',
]
# JSON directories to scan for building supplementary PDF index
JSON_DIRS = [
    BASE_DIR / 'data' / 'inputs',
    BASE_DIR / 'data' / 'inputs-append',
]
INDEX_FILE = BASE_DIR / 'data' / 'pdf-page-index.json'
CACHE_DIR = BASE_DIR / 'data' / 'pdf-cache'

# Create cache directory
CACHE_DIR.mkdir(parents=True, exist_ok=True)


class PDFService:
    """Service for parsing PDF pages and retrieving article content"""
    
    def __init__(self):
        self.index = self._load_index()
        self.pdf_dirs = PDF_DIRS
        # Supplementary index built from JSON files: normalized_law_name -> law data
        self._supplement_by_name: Dict[str, Dict] = {}
        # By law number: normalized_law_num -> law data
        self._supplement_by_num: Dict[str, Dict] = {}
        # Cache: pdf_filename -> { "Điều N": [page_list], ... }
        self._pdf_article_page_cache: Dict[str, Dict[str, List[int]]] = {}
        self._build_supplementary_index()
    
    def _find_pdf_file(self, pdf_file: str) -> Optional[Path]:
        """Search for PDF file in all configured directories.
        
        Returns the first match found, or None if not found.
        """
        for pdf_dir in self.pdf_dirs:
            pdf_path = pdf_dir / pdf_file
            if pdf_path.exists():
                return pdf_path
        return None
    
    def _build_supplementary_index(self):
        """
        Build a supplementary law→PDF mapping by scanning JSON files.

        Each inputs-append JSON has law_metadata with:
          - law_name   : human-readable law name
          - law_number : e.g. "10/2023/TT-BGDĐT"
          - source_file: the matching PDF filename (e.g. "Thông tư-10-2023-TT-BGDĐT.pdf")
          - total_pages: page count of the PDF

        We use these to find the correct PDF when the main index misses a new-DB law.
        """
        import unicodedata

        def norm(s: str) -> str:
            """Lowercase + collapse whitespace (no diacritics removal – keep Vietnamese)"""
            return ' '.join(s.lower().split())

        def norm_num(n: str) -> str:
            """Normalize law number: unify separators, lowercase"""
            return n.replace('-', '/').replace('_', '/').lower()

        loaded = 0
        for json_dir in JSON_DIRS:
            if not json_dir.exists():
                continue
            for fn in json_dir.iterdir():
                if not fn.suffix == '.json' or fn.name.startswith('_'):
                    continue
                try:
                    with open(fn, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                    meta = data.get('law_metadata', {})
                    source_file = (meta.get('source_file') or '').strip()
                    law_name = (meta.get('law_name') or '').strip()
                    law_number = (meta.get('law_number') or '').strip()
                    law_type = (meta.get('law_type') or '').strip()
                    total_pages = meta.get('total_pages', 0) or 0

                    # Only include files with an explicitly declared source_file
                    # (inputs-append new DB).  Old DB inputs/ have empty source_file
                    # and are served correctly by the main page-level index.
                    if not source_file:
                        continue

                    entry = {
                        'pdf_file': source_file,
                        'law_name': law_name,
                        'law_type': law_type,
                        'law_number': law_number,
                        'total_pages': total_pages,
                        # articles: empty dict – page nav not available for these PDFs
                        'articles': {},
                    }

                    # Index by normalized law name
                    if law_name:
                        key = norm(law_name)
                        if key not in self._supplement_by_name:
                            self._supplement_by_name[key] = entry

                        # Also index by "type + name" combo (e.g. "thông tư sửa đổi...")
                        if law_type:
                            combo_key = norm(f"{law_type} {law_name}")
                            if combo_key not in self._supplement_by_name:
                                self._supplement_by_name[combo_key] = entry

                    # Index by law number
                    if law_number:
                        nk = norm_num(law_number)
                        if nk not in self._supplement_by_num:
                            self._supplement_by_num[nk] = entry

                    loaded += 1
                except Exception:
                    pass

        import logging
        logging.getLogger(__name__).info(
            f"📄 Supplementary PDF index: {loaded} JSON files scanned, "
            f"{len(self._supplement_by_name)} by-name entries, "
            f"{len(self._supplement_by_num)} by-number entries"
        )

    def _find_in_supplement(self, article_text: str) -> Optional[Dict]:
        """
        Search the supplementary index for a law matching the article citation text.

        Tries (in order):
          1. Law-number pattern extracted from text   (e.g. 10/2023/TT-BGDĐT)
          2. Full text minus the article number, matched as law name
          3. Token-based partial matching (all significant tokens present)
        """
        def norm(s): return ' '.join(s.lower().split())
        def norm_num(n): return n.replace('-', '/').replace('_', '/').lower()

        # Strip article-number prefix so we work with the law-name portion
        law_part = re.sub(r'^Điều\s+\d+\s*[-–]?\s*', '', article_text, flags=re.IGNORECASE).strip()

        # 1. Match by law number embedded in citation
        num_match = re.search(r'(\d+[/\-]\d+[/\-][A-Za-zÀ-ỹĐđ0-9\-]+)', law_part)
        if num_match:
            nk = norm_num(num_match.group(1))
            if nk in self._supplement_by_num:
                return self._supplement_by_num[nk]
            # Try prefix match (e.g. "10/2023" without suffix)
            for k, v in self._supplement_by_num.items():
                if k.startswith(nk) or nk.startswith(k.split('/')[0] + '/' + k.split('/')[1] if k.count('/') >= 1 else nk):
                    pass  # too risky without full match

        # 2. Exact law-name match
        if law_part:
            key = norm(law_part)
            if key in self._supplement_by_name:
                return self._supplement_by_name[key]

            # 3. Longest-prefix / token overlap
            law_tokens = set(key.split())
            # Remove very short / stop tokens
            stop = {'của','theo','tại','và','về','số','ngày','năm','ban','hành','về việc'}
            law_tokens -= stop
            if len(law_tokens) >= 3:
                best_score = 0
                best_entry = None
                for idx_key, entry in self._supplement_by_name.items():
                    idx_tokens = set(idx_key.split()) - stop
                    if not idx_tokens:
                        continue
                    overlap = len(law_tokens & idx_tokens)
                    score = overlap / max(len(law_tokens), len(idx_tokens))
                    if score > best_score and score >= 0.6:
                        best_score = score
                        best_entry = entry
                if best_entry:
                    return best_entry

        return None

    def _scan_pdf_article_pages(self, pdf_file: str) -> Dict[str, List[int]]:
        """
        Scan a PDF with pypdf to build an article→page mapping.
        Returns {"Điều 1": [3], "Điều 2": [3,4], ...}
        Results are cached per pdf_file so each PDF is only scanned once.
        """
        if pdf_file in self._pdf_article_page_cache:
            return self._pdf_article_page_cache[pdf_file]

        article_pages: Dict[str, List[int]] = {}
        pdf_path = self._find_pdf_file(pdf_file)
        if not pdf_path:
            self._pdf_article_page_cache[pdf_file] = article_pages
            return article_pages

        try:
            reader = PdfReader(pdf_path)
            # Pattern: "Điều" followed by a number at a word boundary
            pattern = re.compile(r'Điều\s*(\d+)\b')
            for page_idx, page in enumerate(reader.pages):
                text = page.extract_text() or ''
                found_nums = set(pattern.findall(text))
                for num in found_nums:
                    key = f"Điều {num}"
                    if key not in article_pages:
                        article_pages[key] = []
                    article_pages[key].append(page_idx + 1)  # 1-indexed

            import logging
            logging.getLogger(__name__).info(
                f"📖 PDF article scan: {pdf_file} → {len(article_pages)} articles found across {len(reader.pages)} pages"
            )
        except Exception as e:
            import logging
            logging.getLogger(__name__).warning(f"Could not scan PDF {pdf_file}: {e}")

        self._pdf_article_page_cache[pdf_file] = article_pages
        return article_pages

    def _load_index(self) -> Dict:
        """Load the PDF page index"""
        if not INDEX_FILE.exists():
            raise FileNotFoundError(f"PDF page index not found: {INDEX_FILE}")
        
        with open(INDEX_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    
    def _get_pages_from_article_data(self, article_data: Dict) -> List[int]:
        """
        Extract page list from article data, supporting both old and new index formats.
        
        Old format: {"pages": [10, 11, 38, 42], "first_page": 10}
        New format: {"start_page": 10, "end_page": 11, "title": "..."}
        
        Returns:
            List of page numbers to extract
        """
        if not isinstance(article_data, dict):
            return article_data if isinstance(article_data, list) else []
        
        # New format: start_page and end_page
        if 'start_page' in article_data:
            start = article_data['start_page']
            end = article_data.get('end_page', start)
            return list(range(start, end + 1))
        
        # Old format: pages array
        if 'pages' in article_data:
            pages = article_data['pages']
            # Filter to only contiguous pages from first_page
            # This avoids including reference pages scattered throughout the document
            first_page = article_data.get('first_page', min(pages) if pages else 1)
            
            # Keep first_page and any immediately following pages
            contiguous_pages = [first_page]
            sorted_pages = sorted(set(pages))
            
            for i, p in enumerate(sorted_pages):
                if p == first_page:
                    continue
                # Include if it's adjacent to the last contiguous page
                if contiguous_pages and p == contiguous_pages[-1] + 1:
                    contiguous_pages.append(p)
                # Or if it's within 2 pages of first_page (likely content, not reference)
                elif p <= first_page + 2 and p not in contiguous_pages:
                    contiguous_pages.append(p)
            
            return sorted(contiguous_pages)
        
        return []
    
    def get_law_by_number(self, law_number: str) -> Optional[Dict]:
        """
        Find a law in the index by its number.
        Supports various formats: 45/2019/QH14, 45-2019-QH14, etc.
        """
        # Normalize the law number for matching
        normalized = law_number.replace('-', '/').replace('_', '/')
        
        for key, data in self.index.items():
            if key == law_number or key == normalized:
                return data
            # Also try to match partial
            if normalized.lower() in key.lower() or key.lower() in normalized.lower():
                return data
        
        return None
    
    def find_pdf_for_article(self, article_text: str) -> Optional[Tuple[Dict, str, List[int]]]:
        """
        Find the PDF and pages for a given article citation.
        
        Args:
            article_text: Citation like "Điều 22 Bộ luật Lao động 2019" or 
                         "Điều 22 Luật số 45/2019/QH14"
        
        Returns:
            Tuple of (law_data, article_number, pages) or None
        """
        # Extract article number
        article_match = re.search(r'Điều\s+(\d+)', article_text, re.IGNORECASE)
        if not article_match:
            return None
        
        article_num = article_match.group(1)
        article_key = f"Điều {article_num}"
        
        # Try to find the law
        # Pattern 1: Law number format (45/2019/QH14)
        law_num_match = re.search(r'(\d+[/-]\d+[/-][A-Z0-9]+)', article_text)
        if law_num_match:
            law_number = law_num_match.group(1).replace('-', '/')
            law_data = self.get_law_by_number(law_number)
            if law_data and article_key in law_data.get('articles', {}):
                return (law_data, article_key, law_data['articles'][article_key])
        
        # Pattern 2: Search by keywords
        keywords = []
        if 'lao động' in article_text.lower():
            keywords.extend(['lao-dong', 'Lao-dong', '45/2019', '45-2019'])
        if 'dân sự' in article_text.lower():
            keywords.extend(['dan-su', 'Dan-su', '91/2015'])
        if 'hình sự' in article_text.lower():
            keywords.extend(['hinh-su', 'Hinh-su', '100/2015'])
        if 'doanh nghiệp' in article_text.lower():
            keywords.extend(['doanh-nghiep', 'Doanh-nghiep', '59/2020'])
        if 'đầu tư' in article_text.lower():
            keywords.extend(['dau-tu', 'Dau-tu', '61/2020'])
        if 'đất đai' in article_text.lower():
            keywords.extend(['dat-dai', 'Dat-dai', '31/2024'])
        if 'thuế' in article_text.lower():
            keywords.extend(['thue', 'Thue', '38/2019'])
        if 'hôn nhân' in article_text.lower() or 'gia đình' in article_text.lower():
            keywords.extend(['hon-nhan', 'Hon-nhan', '52/2014'])
        if 'thương mại' in article_text.lower():
            keywords.extend(['thuong-mai', 'Thuong-mai', '36/2005'])
        if 'chứng khoán' in article_text.lower():
            keywords.extend(['chung-khoan', 'Chung-khoan', '54/2019'])
        if 'nghị định' in article_text.lower():
            # Try to extract decree number
            nd_match = re.search(r'Nghị\s+định\s+(?:số\s+)?(\d+)', article_text, re.IGNORECASE)
            if nd_match:
                nd_num = nd_match.group(1)
                keywords.append(f'{nd_num}-')
        if 'thông tư' in article_text.lower():
            # Try to extract circular number
            tt_match = re.search(r'Thông\s+tư\s+(?:số\s+)?(\d+)', article_text, re.IGNORECASE)
            if tt_match:
                tt_num = tt_match.group(1)
                keywords.append(f'{tt_num}-')
        
        # Try supplementary index by law NUMBER before keyword search (precise match)
        supp_entry = self._find_in_supplement(article_text)
        if supp_entry:
            pdf_file = supp_entry.get('pdf_file', '')
            if pdf_file and self._find_pdf_file(pdf_file):
                # Scan the actual PDF to find the correct page for this article
                scanned = self._scan_pdf_article_pages(pdf_file)
                if article_key in scanned:
                    pages = sorted(scanned[article_key])
                    # Keep contiguous pages (article start + up to 2 following)
                    contiguous = [pages[0]]
                    for p in pages[1:]:
                        if p <= contiguous[-1] + 1:
                            contiguous.append(p)
                    article_data = {'start_page': contiguous[0], 'end_page': contiguous[-1]}
                else:
                    # Fallback: show pages 1-2 if article not found in text scan
                    total = supp_entry.get('total_pages', 1) or 1
                    article_data = {'start_page': 1, 'end_page': min(2, total)}
                return (supp_entry, article_key, article_data)

        # Search main index by keywords (old DB laws with page-level article index)
        if keywords:
            for key, data in self.index.items():
                pdf_file = data.get('pdf_file', '')
                for kw in keywords:
                    if kw.lower() in key.lower() or kw.lower() in pdf_file.lower():
                        if article_key in data.get('articles', {}):
                            return (data, article_key, data['articles'][article_key])

        return None
    
    def get_cache_path(self, pdf_file: str, pages: List[int]) -> Path:
        """Generate cache file path for specific pages"""
        # Create safe filename
        base_name = Path(pdf_file).stem
        # Ensure pages are integers for sorting
        int_pages = sorted(int(p) for p in pages)
        pages_str = '-'.join(map(str, int_pages))
        cache_filename = f"{base_name}_pages_{pages_str}.json"
        return CACHE_DIR / cache_filename
    
    def check_cache(self, pdf_file: str, pages: List[int]) -> Optional[Dict]:
        """Check if parsed result exists in cache"""
        cache_path = self.get_cache_path(pdf_file, pages)
        if cache_path.exists():
            with open(cache_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        return None
    
    def save_to_cache(self, pdf_file: str, pages: List[int], result: Dict):
        """Save parsing result to cache"""
        cache_path = self.get_cache_path(pdf_file, pages)
        with open(cache_path, 'w', encoding='utf-8') as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
    
    def extract_pages(self, pdf_path: Path, pages: List[int]) -> bytes:
        """
        Extract specific pages from a PDF and return as bytes.
        
        Args:
            pdf_path: Path to the source PDF
            pages: List of page numbers (1-indexed)
        
        Returns:
            Bytes of the extracted PDF
        """
        reader = PdfReader(pdf_path)
        writer = PdfWriter()
        
        for page_num in sorted(set(int(p) for p in pages)):
            # Convert 1-indexed to 0-indexed
            idx = page_num - 1
            if 0 <= idx < len(reader.pages):
                writer.add_page(reader.pages[idx])
        
        # Write to bytes buffer
        buffer = io.BytesIO()
        writer.write(buffer)
        buffer.seek(0)
        return buffer.read()
    
    def parse_with_landingai(self, pdf_bytes: bytes, filename: str = "document.pdf") -> Dict:
        """
        Send PDF bytes to LandingAI API for parsing.
        
        Args:
            pdf_bytes: PDF file content as bytes
            filename: Name for the file
        
        Returns:
            Parsed result from API
        """
        if not API_KEY:
            raise ValueError("LANDING_AI_API_KEY not configured")
        
        headers = {
            'Authorization': f'Bearer {API_KEY}'
        }
        
        files = {
            'document': (filename, io.BytesIO(pdf_bytes), 'application/pdf'),
            'model': (None, MODEL)
        }
        
        response = requests.post(API_URL, headers=headers, files=files)
        response.raise_for_status()
        
        return response.json()
    
    # Color mapping for different chunk types (like LandingAI demo)
    CHUNK_TYPE_COLORS = {
        'text': '#22c55e',       # Green
        'table': '#f97316',      # Orange  
        'figure': '#3b82f6',     # Blue
        'logo': '#8b5cf6',       # Purple
        'marginalia': '#ec4899', # Pink
        'attestation': '#06b6d4', # Cyan
        'unknown': '#6b7280',    # Gray
    }
    
    def pdf_pages_to_images_with_boxes(self, pdf_bytes: bytes, chunks: List[Dict] = None) -> List[Dict]:
        """
        Convert PDF pages to base64 images with colored bounding boxes and labels.
        Uses pymupdf (fitz) for rendering.
        
        Args:
            pdf_bytes: PDF content as bytes
            chunks: List of chunks with grounding.box data from LandingAI
        
        Returns:
            List of dicts with page number and base64 image
        """
        try:
            import fitz  # pymupdf
            from PIL import Image, ImageDraw, ImageFont
            
            # Open PDF from bytes
            doc = fitz.open(stream=pdf_bytes, filetype="pdf")
            result = []
            
            # Try to load a font for labels
            try:
                font = ImageFont.truetype("arial.ttf", 20)
                small_font = ImageFont.truetype("arial.ttf", 14)
            except:
                font = ImageFont.load_default()
                small_font = font
            
            for page_idx, page in enumerate(doc):
                # Render page to image (2x zoom for better quality)
                zoom = 2.0
                mat = fitz.Matrix(zoom, zoom)
                pix = page.get_pixmap(matrix=mat)
                
                # Convert to PIL Image
                img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                
                # Draw bounding boxes for this page
                if chunks:
                    draw = ImageDraw.Draw(img)
                    page_chunks = [c for c in chunks if c.get('grounding', {}).get('page') == page_idx]
                    
                    for chunk in page_chunks:
                        box = chunk.get('grounding', {}).get('box')
                        chunk_type = chunk.get('type', 'unknown')
                        
                        if box:
                            # Get color for this type
                            color = self.CHUNK_TYPE_COLORS.get(chunk_type, self.CHUNK_TYPE_COLORS['unknown'])
                            
                            # Box coordinates are ratios (0-1), convert to pixels
                            left = int(box.get('left', 0) * img.width)
                            top = int(box.get('top', 0) * img.height)
                            right = int(box.get('right', 1) * img.width)
                            bottom = int(box.get('bottom', 1) * img.height)
                            
                            # Draw colored rectangle (3px width)
                            for i in range(3):
                                draw.rectangle(
                                    [left - i, top - i, right + i, bottom + i],
                                    outline=color
                                )
                            
                            # Draw semi-transparent fill
                            overlay = Image.new('RGBA', img.size, (0, 0, 0, 0))
                            overlay_draw = ImageDraw.Draw(overlay)
                            # Convert hex to RGB
                            r = int(color[1:3], 16)
                            g = int(color[3:5], 16)
                            b = int(color[5:7], 16)
                            overlay_draw.rectangle([left, top, right, bottom], fill=(r, g, b, 30))
                            img = Image.alpha_composite(img.convert('RGBA'), overlay).convert('RGB')
                            draw = ImageDraw.Draw(img)  # Recreate draw object
                            
                            # Draw label background and text
                            label = chunk_type.upper()
                            label_bbox = draw.textbbox((0, 0), label, font=small_font)
                            label_width = label_bbox[2] - label_bbox[0]
                            label_height = label_bbox[3] - label_bbox[1]
                            
                            # Position label at top-left of box
                            label_x = left
                            label_y = max(0, top - label_height - 4)
                            
                            # Draw label background
                            draw.rectangle(
                                [label_x, label_y, label_x + label_width + 8, label_y + label_height + 4],
                                fill=color
                            )
                            # Draw label text
                            draw.text((label_x + 4, label_y + 2), label, fill='white', font=small_font)
                
                # Convert to base64
                buffer = io.BytesIO()
                img.save(buffer, format='PNG', optimize=True)
                buffer.seek(0)
                base64_img = base64.b64encode(buffer.read()).decode('utf-8')
                
                result.append({
                    'page': page_idx + 1,
                    'image_base64': base64_img,
                    'width': img.width,
                    'height': img.height
                })
            
            doc.close()
            return result
            
        except ImportError as e:
            print(f"pymupdf not available: {e}")
            return []
        except Exception as e:
            print(f"Error converting PDF to images: {e}")
            return []
    
    def pdf_pages_to_images(self, pdf_bytes: bytes) -> List[Dict]:
        """Legacy method - calls new method without boxes"""
        return self.pdf_pages_to_images_with_boxes(pdf_bytes, None)
    
    def parse_article(self, article_citation: str, force_refresh: bool = False) -> Dict:
        """
        Full workflow: find PDF, extract pages, parse with LandingAI, return result.
        
        Args:
            article_citation: Citation text like "Điều 22 Bộ luật Lao động 2019"
            force_refresh: If True, ignore cache and re-parse
        
        Returns:
            Dict with parsed result and metadata
        """
        # Find the PDF and pages
        result = self.find_pdf_for_article(article_citation)
        if not result:
            return {
                'status': 'error',
                'message': f'Could not find PDF for: {article_citation}'
            }
        
        law_data, article_key, article_data = result
        # Extract page list from article data dict (supports both old and new formats)
        pages = self._get_pages_from_article_data(article_data)
        pdf_file = law_data['pdf_file']
        pdf_path = self._find_pdf_file(pdf_file)
        
        if not pages:
            return {
                'status': 'error',
                'message': f'No pages found for article: {article_citation}'
            }
        
        if pdf_path is None:
            return {
                'status': 'error',
                'message': f'PDF file not found in any directory: {pdf_file}'
            }
        
        # Check cache
        if not force_refresh:
            cached = self.check_cache(pdf_file, pages)
            if cached:
                return {
                    'status': 'success',
                    'cached': True,
                    'pdf_file': pdf_file,
                    'article': article_key,
                    'pages': pages,
                    **cached
                }
        
        # Extract pages
        pdf_bytes = self.extract_pages(pdf_path, pages)
        
        # Parse with LandingAI
        try:
            parsed = self.parse_with_landingai(pdf_bytes, f"{Path(pdf_file).stem}_pages.pdf")
        except Exception as e:
            return {
                'status': 'error',
                'message': f'LandingAI parsing failed: {str(e)}'
            }
        
        # Get chunks for bounding boxes
        chunks = parsed.get('chunks', [])
        
        # Convert to images with bounding boxes drawn
        page_images = self.pdf_pages_to_images_with_boxes(pdf_bytes, chunks)
        
        # Prepare result
        api_result = {
            'markdown': parsed.get('markdown', ''),
            'chunks': parsed.get('chunks', []),
            'page_images': page_images
        }
        
        # Save to cache
        self.save_to_cache(pdf_file, pages, api_result)
        
        return {
            'status': 'success',
            'cached': False,
            'pdf_file': pdf_file,
            'article': article_key,
            'pages': pages,
            **api_result
        }
    
    def get_all_laws(self) -> List[Dict]:
        """Return list of all indexed laws"""
        laws = []
        for key, data in self.index.items():
            laws.append({
                'law_number': key,
                'pdf_file': data.get('pdf_file', ''),
                'total_pages': data.get('total_pages', 0),
                'article_count': len(data.get('articles', {}))
            })
        return laws


# Singleton instance
_pdf_service = None

def get_pdf_service() -> PDFService:
    """Get or create the PDF service singleton"""
    global _pdf_service
    if _pdf_service is None:
        _pdf_service = PDFService()
    return _pdf_service
