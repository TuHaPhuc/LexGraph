"""
Legal Document Parser - Main Parser Class
==========================================
Parse Vietnamese legal documents from DOCX to structured JSON.
"""

import logging
import re
from pathlib import Path
from typing import Dict, Any, Optional, List
from docx import Document

from .patterns import PatternMatcher
from .extractors import MetadataExtractor, StructureExtractor, TableExtractor

logger = logging.getLogger(__name__)


class LegalDocumentParser:
    """
    Parser for Vietnamese legal documents (DOCX → JSON).
    Handles hierarchical structure: Phần → Chương → Điều → Khoản → Điểm
    Also extracts tables and attaches them to relevant articles.
    """
    
    def __init__(self):
        self.pattern_matcher = PatternMatcher()
        self.metadata_extractor = MetadataExtractor()
        self.structure_extractor = StructureExtractor()
        self.table_extractor = TableExtractor()
        
        # Track extracted tables
        self.doc_tables: List[Dict[str, Any]] = []
        self.used_table_indices: set = set()
        self.pending_table_idx: int = -1  # Index of table to attach to next/current article
    
    def parse_docx(self, docx_path: str) -> Dict[str, Any]:
        """
        Parse DOCX file to structured JSON.
        
        Args:
            docx_path: Path to DOCX file
        
        Returns:
            Structured dictionary with metadata and hierarchical content
            
        Raises:
            ValueError: If file is corrupt or invalid
        """
        from zipfile import BadZipFile
        
        logger.info(f"Parsing: {docx_path}")
        
        # Load DOCX with error handling for corrupt files
        try:
            doc = Document(docx_path)
        except BadZipFile as e:
            logger.error(f"Corrupt DOCX file (BadZipFile): {docx_path}")
            raise ValueError(f"Corrupt DOCX file: {docx_path}. Error: {e}")
        except Exception as e:
            logger.error(f"Failed to load DOCX: {docx_path}. Error: {e}")
            raise ValueError(f"Cannot load DOCX file: {docx_path}. Error: {e}")
        
        # Extract metadata
        metadata = self.metadata_extractor.extract_metadata(doc, docx_path)
        logger.info(f"  Type: {metadata['law_type']}, Number: {metadata['law_number']}")
        
        # Extract all tables from document
        self.doc_tables = self.table_extractor.extract_all_tables(doc)
        self.used_table_indices = set()
        self.pending_table_idx = -1
        if self.doc_tables:
            logger.info(f"  Found {len(self.doc_tables)} data tables in document")
        
        # Reset structure extractor
        self.structure_extractor.reset()
        
        # Parse document structure
        self._parse_structure(doc)
        
        # Handle unused tables - convert to text and add to articles
        self._attach_unused_tables_as_text()
        
        # Get structured result
        structure = self.structure_extractor.get_result()
        
        # Build final JSON
        result = {
            "law_metadata": metadata,
        }
        
        # Add parts if exist
        if structure['parts']:
            result['parts'] = structure['parts']
            # Count totals from parts
            total_chapters = sum(len(p['chapters']) for p in structure['parts'])
            total_articles = sum(
                len(c['articles']) 
                for p in structure['parts'] 
                for c in p['chapters']
            )
        else:
            result['chapters'] = structure['chapters']
            total_chapters = len(structure['chapters'])
            total_articles = sum(len(c['articles']) for c in structure['chapters'])
        
        # Update metadata with counts
        result['law_metadata']['total_chapters'] = total_chapters
        result['law_metadata']['total_articles'] = total_articles
        
        logger.info(f"  ✓ Extracted: {total_chapters} chapters, {total_articles} articles")
        
        return result
    
    def _parse_structure(self, doc: Document):
        """Parse document structure paragraph by paragraph"""
        
        in_content = False  # Flag to skip header/footer
        skip_until_part_or_chapter = True  # Skip until first part or chapter found
        skip_section = False  # Flag to skip appendix sections
        skip_next_as_title = False  # Flag to capture next para as chapter/part title
        pending_chapter_number = None  # Store chapter number when title is on next line
        pending_part_number = None  # Store part number when title is on next line
        
        # Table tracking
        next_table_idx = 0  # Index of next table to potentially attach
        
        paragraphs = doc.paragraphs
        i = 0
        
        while i < len(paragraphs):
            para = paragraphs[i]
            text = para.text.strip()
            
            if not text:
                i += 1
                continue
            
            # Check if entering skip section (Phụ lục, Mục lục, etc.)
            if self.pattern_matcher.should_skip(text):
                skip_section = True
                logger.debug(f"    Skipping section: {text[:50]}...")
                i += 1
                continue
            
            # If in skip section, continue skipping
            if skip_section:
                i += 1
                continue
            
            # Skip initial metadata until we find first part, chapter, or article
            if skip_until_part_or_chapter:
                if self.pattern_matcher.is_part(text) or self.pattern_matcher.is_chapter(text):
                    skip_until_part_or_chapter = False
                    in_content = True
                elif self.pattern_matcher.is_article(text):
                    # Found "Điều" without "Chương" - create a default chapter
                    skip_until_part_or_chapter = False
                    in_content = True
                    self.structure_extractor.create_chapter("Chương mặc định", "Các quy định")
                    logger.debug("    Created default chapter for document without chapters")
                    # Don't increment i, continue to process the article
                else:
                    i += 1
                    continue
            
            # Check structural elements in order
            
            # 1. PHẦN (Part)
            if self.pattern_matcher.is_part(text):
                extracted = self.pattern_matcher.extract_part(text)
                if extracted:
                    part_number, part_name = extracted
                    
                    # If part_name is empty or just punctuation, look at next paragraph
                    if not part_name or part_name in ['.', ':', '-', '']:
                        # Look ahead for title
                        next_para = self._get_next_non_empty_para(paragraphs, i)
                        if next_para and not self.pattern_matcher.is_chapter(next_para) and not self.pattern_matcher.is_article(next_para):
                            part_name = next_para
                            i += 1  # Skip the title paragraph
                    
                    # Finalize previous structures
                    if self.structure_extractor.current_article:
                        self.structure_extractor.finalize_article()
                    if self.structure_extractor.current_chapter:
                        self.structure_extractor.finalize_chapter()
                    if self.structure_extractor.current_part:
                        self.structure_extractor.finalize_part()
                    
                    # Create new part
                    self.structure_extractor.create_part(part_number, part_name)
                    logger.debug(f"    Part: {part_number} - {part_name[:50]}...")
                i += 1
                continue
            
            # 2. CHƯƠNG (Chapter)
            if self.pattern_matcher.is_chapter(text):
                extracted = self.pattern_matcher.extract_chapter(text)
                if extracted:
                    chapter_number, chapter_name = extracted
                    
                    # If chapter_name is empty or just punctuation, look at next paragraph
                    if not chapter_name or chapter_name in ['.', ':', '-', '']:
                        # Look ahead for title
                        next_para = self._get_next_non_empty_para(paragraphs, i)
                        if next_para and not self.pattern_matcher.is_chapter(next_para) and not self.pattern_matcher.is_article(next_para) and not self.pattern_matcher.is_part(next_para):
                            chapter_name = next_para
                            i += 1  # Skip the title paragraph
                    
                    # Finalize previous article and chapter
                    if self.structure_extractor.current_article:
                        self.structure_extractor.finalize_article()
                    if self.structure_extractor.current_chapter:
                        self.structure_extractor.finalize_chapter()
                    
                    # Create new chapter
                    self.structure_extractor.create_chapter(chapter_number, chapter_name)
                    logger.debug(f"    Chapter: {chapter_number} - {chapter_name[:50] if chapter_name else ''}...")
                i += 1
                continue
            
            # 3. ĐIỀU (Article)
            if self.pattern_matcher.is_article(text):
                extracted = self.pattern_matcher.extract_article(text)
                if extracted:
                    article_num, article_title = extracted
                    
                    # Finalize previous article
                    if self.structure_extractor.current_article:
                        self.structure_extractor.finalize_article()
                    
                    # Create new article
                    self.structure_extractor.create_article(
                        article_num, 
                        article_title,
                        text  # Initial content is the full Điều line
                    )
                    logger.debug(f"      Article: Điều {article_num} - {article_title[:40]}...")
                i += 1
                continue
            
            # 4. KHOẢN (Clause) - numbered list
            if self.pattern_matcher.is_clause(text):
                extracted = self.pattern_matcher.extract_clause(text)
                if extracted:
                    clause_num, clause_content = extracted
                    
                    # Create clause and add to current article
                    clause = self.structure_extractor.create_clause(clause_num, clause_content)
                    
                    if self.structure_extractor.current_article:
                        self.structure_extractor.current_article['clauses'].append(clause)
                        # Also add to full_content
                        self.structure_extractor.add_content_to_article(text)
                        
                        # Check if this clause references a table
                        if self._has_table_reference(text):
                            self._attach_next_table(next_table_idx, text)
                            next_table_idx += 1
                i += 1
                continue
            
            # 5. ĐIỂM (Point) - lettered list
            if self.pattern_matcher.is_point(text):
                extracted = self.pattern_matcher.extract_point(text)
                if extracted:
                    point_letter, point_content = extracted
                    
                    # Create point
                    point = self.structure_extractor.create_point(point_letter, point_content)
                    
                    # Add to current clause if exists
                    if self.structure_extractor.current_clause:
                        self.structure_extractor.current_clause['points'].append(point)
                    
                    # Also add to article content
                    if self.structure_extractor.current_article:
                        self.structure_extractor.add_content_to_article(text)
                i += 1
                continue
            
            # 6. Default: Add to current article content
            if self.structure_extractor.current_article:
                self.structure_extractor.add_content_to_article(text)
                
                # Check if this paragraph references a table
                if self._has_table_reference(text):
                    self._attach_next_table(next_table_idx, text)
                    next_table_idx += 1
            
            i += 1
    
    def _get_next_non_empty_para(self, paragraphs, current_idx: int) -> str:
        """Get text of next non-empty paragraph"""
        for j in range(current_idx + 1, min(current_idx + 3, len(paragraphs))):
            text = paragraphs[j].text.strip()
            if text:
                return text
        return ""
    
    def _has_table_reference(self, text: str) -> bool:
        """Check if text references a table that should be attached"""
        text_lower = text.lower()
        
        # Patterns indicating an inline table follows
        table_patterns = [
            'theo bảng dưới đây',
            'theo bảng sau',
            'được thực hiện theo bảng',
            'quy định tại bảng',
            'theo phụ lục',  # Reference to appendix
            'như sau:',      # Ends with "như sau:" often indicates a table follows
            'sau đây:',      # Similar pattern
            'theo vùng như sau',  # Specific for wage tables
        ]
        
        for pattern in table_patterns:
            if pattern in text_lower:
                return True
        
        return False
    
    def _attach_next_table(self, table_idx: int, reference_text: str):
        """Attach the next available table to current article"""
        if not self.structure_extractor.current_article:
            return
        
        if table_idx >= len(self.doc_tables):
            return
        
        if table_idx in self.used_table_indices:
            return
        
        # Get table data
        _, table_data = self.doc_tables[table_idx]
        
        # Mark as used
        self.used_table_indices.add(table_idx)
        
        # Create reference from text
        reference = reference_text[:100] + "..." if len(reference_text) > 100 else reference_text
        
        # Attach to article
        self.structure_extractor.add_table_to_article(table_data, reference)
        
        logger.debug(f"      Attached table {table_idx + 1} ({table_data.get('row_count', 0)} rows)")
    
    def _table_to_text(self, table_data: Dict[str, Any]) -> str:
        """Convert table data to readable text format"""
        headers = table_data.get('headers', [])
        rows = table_data.get('rows', [])
        
        if not headers and not rows:
            return ""
        
        result = ["\n[BẢNG DỮ LIỆU]"]
        
        if headers:
            result.append(" | ".join(str(h) for h in headers))
            result.append("-" * 60)
        
        for row in rows:
            result.append(" | ".join(str(cell) for cell in row))
        
        return "\n".join(result)
    
    def _attach_unused_tables_as_text(self):
        """Attach unused tables as text content to current/last article"""
        if not self.doc_tables:
            return
        
        # Find unused tables
        unused_tables = []
        for idx, table_data in self.doc_tables:
            if idx not in self.used_table_indices:
                unused_tables.append((idx, table_data))
        
        if not unused_tables:
            return
        
        logger.info(f"  Converting {len(unused_tables)} unused tables to text")
        
        # Convert each unused table to text and add to current article
        for idx, table_data in unused_tables:
            table_text = self._table_to_text(table_data)
            if table_text and self.structure_extractor.current_article:
                self.structure_extractor.add_content_to_article(table_text)
                # Also add to tables array for structured access
                self.structure_extractor.add_table_to_article(table_data, "(Bảng được tự động trích xuất)")
                self.used_table_indices.add(idx)
                logger.debug(f"      Added unused table {idx + 1} as text ({table_data.get('row_count', 0)} rows)")
    
    def parse_and_save(self, docx_path: str, output_path: str, pretty: bool = True) -> Dict[str, Any]:
        """
        Parse DOCX and save to JSON file.
        
        Args:
            docx_path: Path to input DOCX file
            output_path: Path to output JSON file
            pretty: Whether to format JSON with indentation
        
        Returns:
            Parsed structure
        """
        import json
        
        # Parse
        result = self.parse_docx(docx_path)
        
        # Save to JSON
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        with open(output_path, 'w', encoding='utf-8') as f:
            if pretty:
                json.dump(result, f, ensure_ascii=False, indent=2)
            else:
                json.dump(result, f, ensure_ascii=False)
        
        logger.info(f"  Saved to: {output_path}")
        
        return result
