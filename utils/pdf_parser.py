"""
PDF Parser Utility
==================
Extract text from PDF files using PyMuPDF (fitz).
Supports Vietnamese text and legal documents.

This module provides:
- PDFParser: Main class for PDF text extraction
- PDFDocument/PDFPage: Data classes for parsed content
- extract_articles: Extract articles from legal PDFs
- to_normalized_json: Convert to pipeline-compatible JSON structure

Usage:
    from utils.pdf_parser import PDFParser, parse_pdf
    
    # Parse a PDF file
    parser = PDFParser()
    pdf_doc = parser.parse_file("document.pdf")
    
    # Or use convenience function
    doc_json = parse_pdf("document.pdf")
"""

import re
import logging
from pathlib import Path
from typing import Dict, List, Optional, Any, Union
from dataclasses import dataclass

try:
    import fitz  # PyMuPDF
    HAS_PYMUPDF = True
except ImportError:
    HAS_PYMUPDF = False

logger = logging.getLogger(__name__)


@dataclass
class PDFPage:
    """Represents a parsed PDF page"""
    page_number: int
    text: str
    word_count: int


@dataclass  
class PDFDocument:
    """Represents a parsed PDF document"""
    filename: str
    total_pages: int
    pages: List[PDFPage]
    full_text: str
    word_count: int
    metadata: Dict[str, Any]


class PDFParser:
    """
    PDF Parser for legal documents.
    Uses PyMuPDF for efficient text extraction.
    """
    
    def __init__(self):
        if not HAS_PYMUPDF:
            raise ImportError(
                "PyMuPDF not installed. Install with: pip install PyMuPDF"
            )
    
    def parse_file(self, file_path: Union[str, Path]) -> PDFDocument:
        """
        Parse a PDF file and extract text.
        
        Args:
            file_path: Path to PDF file
            
        Returns:
            PDFDocument with extracted text
        """
        file_path = Path(file_path)
        if not file_path.exists():
            raise FileNotFoundError(f"PDF file not found: {file_path}")
        
        doc = fitz.open(str(file_path))
        return self._parse_document(doc, file_path.name)
    
    def parse_bytes(self, content: bytes, filename: str = "document.pdf") -> PDFDocument:
        """
        Parse PDF from bytes.
        
        Args:
            content: PDF content as bytes
            filename: Optional filename for reference
            
        Returns:
            PDFDocument with extracted text
        """
        doc = fitz.open(stream=content, filetype="pdf")
        return self._parse_document(doc, filename)
    
    def extract_first_pages(
        self,
        file_path: Union[str, Path],
        max_pages: int = 2,
    ) -> str:
        """
        Extract text from first N pages only.
        Useful for metadata extraction.
        
        Args:
            file_path: Path to PDF file
            max_pages: Maximum pages to extract (default: 2)
            
        Returns:
            Concatenated text from first pages
        """
        file_path = Path(file_path)
        if not file_path.exists():
            raise FileNotFoundError(f"PDF file not found: {file_path}")
        
        doc = fitz.open(str(file_path))
        text_parts = []
        
        try:
            for page_num in range(min(max_pages, len(doc))):
                page = doc[page_num]
                text = page.get_text("text")
                if text.strip():
                    text_parts.append(self._clean_text(text))
            
            # Also get last page for effective_date
            if len(doc) > max_pages:
                last_page = doc[-1]
                last_text = last_page.get_text("text")
                if last_text.strip():
                    text_parts.append(f"\n--- TRANG CUỐI ({len(doc)}) ---\n" + 
                                     self._clean_text(last_text))
        finally:
            doc.close()
        
        return "\n\n".join(text_parts)
    
    def _parse_document(self, doc: fitz.Document, filename: str) -> PDFDocument:
        """Internal method to parse a PyMuPDF document"""
        pages = []
        all_text = []
        total_words = 0
        
        for page_num in range(len(doc)):
            page = doc[page_num]
            text = page.get_text("text")
            
            # Clean up text
            text = self._clean_text(text)
            word_count = len(text.split())
            total_words += word_count
            
            pages.append(PDFPage(
                page_number=page_num + 1,
                text=text,
                word_count=word_count
            ))
            all_text.append(text)
        
        # Get PDF metadata
        pdf_metadata = {
            "title": doc.metadata.get("title", ""),
            "author": doc.metadata.get("author", ""),
            "subject": doc.metadata.get("subject", ""),
            "creator": doc.metadata.get("creator", ""),
            "producer": doc.metadata.get("producer", ""),
            "creation_date": doc.metadata.get("creationDate", ""),
            "modification_date": doc.metadata.get("modDate", ""),
        }
        
        doc.close()
        
        return PDFDocument(
            filename=filename,
            total_pages=len(pages),
            pages=pages,
            full_text="\n\n".join(all_text),
            word_count=total_words,
            metadata=pdf_metadata
        )
    
    def _clean_text(self, text: str) -> str:
        """Clean extracted text"""
        if not text:
            return ""
        
        # Fix common OCR issues with Vietnamese
        text = text.replace('ủ', 'ủ')
        text = text.replace('Đ', 'Đ')
        
        # Remove excessive whitespace but preserve paragraphs
        text = re.sub(r'[ \t]+', ' ', text)
        text = re.sub(r'\n{3,}', '\n\n', text)
        
        return text.strip()
    
    def extract_articles(self, pdf_doc: PDFDocument) -> List[Dict[str, Any]]:
        """
        Extract articles from parsed PDF document.
        Uses line-anchored pattern to avoid matching article references inside content.
        
        Args:
            pdf_doc: Parsed PDF document
            
        Returns:
            List of extracted articles
        """
        text = pdf_doc.full_text
        articles = []
        
        # Pattern MUST start at beginning of line (^) to avoid matching
        # references like "tại Điều 4" inside article content
        # Use re.MULTILINE so ^ matches start of each line
        article_pattern = r'^\s*(?:Điều|ĐIỀU)\s+(\d+[a-z]?)[.:\s]+(.*)$'
        
        matches = list(re.finditer(article_pattern, text, re.MULTILINE))
        
        for i, match in enumerate(matches):
            article_number = match.group(1)
            raw_title = match.group(2) or ""
            article_title = self._clean_article_title(raw_title)
            
            # Get content until next article or end
            start = match.end()
            end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
            content = text[start:end].strip()
            
            articles.append({
                "article_number": article_number,
                "article_title": article_title,
                "full_content": f"Điều {article_number}. {article_title}\n{content}".strip(),
                "clauses": self._extract_clauses(content)
            })
        
        return articles
    
    def _clean_article_title(self, title: str) -> str:
        """
        Clean article title by removing amendment preambles.
        """
        if not title:
            return ""
        
        title = title.strip()
        
        # Patterns indicating amendment text rather than actual title
        amendment_patterns = [
            r'^như sau\s*:?\s*$',
            r'^được sửa đổi.*$',
            r'^được bổ sung.*$', 
            r'^được thay thế.*$',
            r'^có hiệu lực.*$',
            r'^quy định.*như sau\s*:?\s*$',
        ]
        
        for pattern in amendment_patterns:
            if re.match(pattern, title, re.IGNORECASE):
                return ""
        
        # Remove trailing "như sau" and punctuation
        title = re.sub(r'\s*như sau\s*:?\s*$', '', title, flags=re.IGNORECASE)
        title = re.sub(r'\s*[:.]\s*$', '', title)
        
        return title.strip()
    
    def _extract_clauses(self, content: str) -> List[Dict[str, str]]:
        """Extract clauses from article content"""
        clauses = []
        
        # Pattern for numbered clauses
        clause_pattern = r'(\d+)\.\s+'
        
        parts = re.split(clause_pattern, content)
        
        if len(parts) > 1:
            # Skip first empty part
            for i in range(1, len(parts), 2):
                if i + 1 < len(parts):
                    clause_num = parts[i]
                    clause_text = parts[i + 1].strip()
                    clauses.append({
                        "clause_number": clause_num,
                        "content": clause_text
                    })
        
        return clauses
    
    def extract_chapters(self, text: str) -> List[Dict[str, Any]]:
        """
        Extract chapter structure from text.
        
        Args:
            text: Full document text
            
        Returns:
            List of chapter dicts with title and position info
        """
        chapter_pattern = r'(?:Chương|CHƯƠNG)\s*([IVXLCDM\d]+)[.:\s]*([^\n]+)?'
        chapter_matches = list(re.finditer(chapter_pattern, text))
        
        chapters = []
        for i, match in enumerate(chapter_matches):
            chapter_num = match.group(1)
            chapter_title = (match.group(2) or "").strip()
            
            start_pos = match.start()
            end_pos = chapter_matches[i + 1].start() if i + 1 < len(chapter_matches) else len(text)
            
            chapters.append({
                "chapter_number": chapter_num,
                "chapter_title": chapter_title,
                "start_pos": start_pos,
                "end_pos": end_pos,
            })
        
        return chapters
    
    def to_normalized_json(
        self,
        pdf_doc: PDFDocument,
        law_metadata: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        """
        Convert PDF document to normalized JSON structure
        compatible with the extraction pipeline.
        
        Args:
            pdf_doc: Parsed PDF document
            law_metadata: Optional pre-extracted metadata
            
        Returns:
            Normalized document structure ready for batch extraction
        """
        articles = self.extract_articles(pdf_doc)
        text = pdf_doc.full_text
        
        # Build chapters with articles
        chapter_info = self.extract_chapters(text)
        
        if chapter_info:
            chapters = []
            for chap in chapter_info:
                # Find articles in this chapter range
                chapter_articles = []
                chap_text = text[chap["start_pos"]:chap["end_pos"]]
                
                for art in articles:
                    art_marker = f"Điều {art['article_number']}"
                    if art_marker in chap_text or f"ĐIỀU {art['article_number']}" in chap_text:
                        chapter_articles.append(art)
                
                chapters.append({
                    "chapter_number": chap["chapter_number"],
                    "chapter_title": chap["chapter_title"],
                    "articles": chapter_articles,
                })
        else:
            # No chapters found, put all articles in one
            chapters = [{
                "chapter_number": "",
                "chapter_title": "",
                "articles": articles,
            }]
        
        # Use provided metadata or extract basic info from text
        if law_metadata:
            meta = law_metadata
        else:
            meta = self._extract_basic_metadata(text[:3000])
        
        # Count total articles
        total_articles = sum(len(ch.get("articles", [])) for ch in chapters)
        
        return {
            "law_metadata": {
                "law_type": meta.get("law_type", ""),
                "law_number": meta.get("law_number", ""),
                "law_name": meta.get("law_name", ""),
                "issuer": meta.get("issuer", ""),
                "issued_date": meta.get("issued_date", ""),
                "effective_date": meta.get("effective_date", ""),
                "expiry_date": meta.get("expiry_date", ""),
                "source_file": pdf_doc.filename,
                "total_pages": pdf_doc.total_pages,
                "word_count": pdf_doc.word_count,
            },
            "chapters": chapters,
            "total_articles": total_articles,
            "source_format": "pdf",
        }
    
    def _extract_basic_metadata(self, text: str) -> Dict[str, str]:
        """Extract basic metadata using regex (fallback)"""
        result = {
            "law_type": "",
            "law_number": "",
            "law_name": "",
            "issuer": "",
            "issued_date": "",
            "effective_date": "",
            "expiry_date": "",
        }
        
        # Detect law_type
        type_patterns = [
            (r'\bLUẬT\b(?:\s+SỐ)?', 'Luật'),
            (r'\bBỘ\s+LUẬT\b', 'Bộ luật'),
            (r'\bNGHỊ\s+ĐỊNH\b', 'Nghị định'),
            (r'\bTHÔNG\s+TƯ\b', 'Thông tư'),
            (r'\bQUYẾT\s+ĐỊNH\b', 'Quyết định'),
        ]
        
        for pattern, law_type in type_patterns:
            if re.search(pattern, text, re.IGNORECASE):
                result["law_type"] = law_type
                break
        
        # Extract law_number
        number_patterns = [
            r'[Ss]ố[:\s]+(\d+[-/]\d{4}[-/][A-Z0-9\-]+)',
            r'(\d+[-/]\d{4}[-/](?:QH|NĐ|TT|QĐ)[A-Z0-9\-]*)',
        ]
        
        for pattern in number_patterns:
            match = re.search(pattern, text)
            if match:
                result["law_number"] = match.group(1).strip()
                break
        
        return result


# ==================== Convenience Functions ====================

def parse_pdf(
    file_path: Union[str, Path, bytes],
    filename: str = "document.pdf",
    law_metadata: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """
    Parse PDF and return normalized JSON structure.
    
    Args:
        file_path: Path to PDF file or bytes content
        filename: Filename (used when passing bytes)
        law_metadata: Optional pre-extracted metadata
        
    Returns:
        Normalized document structure
    """
    parser = PDFParser()
    
    if isinstance(file_path, bytes):
        pdf_doc = parser.parse_bytes(file_path, filename)
    else:
        pdf_doc = parser.parse_file(file_path)
    
    return parser.to_normalized_json(pdf_doc, law_metadata)


def check_pdf_support() -> bool:
    """Check if PDF support is available"""
    return HAS_PYMUPDF


def extract_pdf_text(file_path: Union[str, Path]) -> str:
    """
    Simple function to extract full text from PDF.
    
    Args:
        file_path: Path to PDF file
        
    Returns:
        Full text content
    """
    parser = PDFParser()
    pdf_doc = parser.parse_file(file_path)
    return pdf_doc.full_text
