"""
Extractors for Metadata and Document Structure
===============================================
Extract metadata and hierarchical structure from legal documents.
"""

import re
from typing import Dict, List, Any, Optional, Tuple
from docx import Document
from docx.table import Table


class TableExtractor:
    """Extract tables from DOCX document and convert to structured format"""
    
    @staticmethod
    def extract_table(table: Table) -> Dict[str, Any]:
        """
        Extract table content to structured format.
        
        Returns:
            {
                "headers": ["col1", "col2", ...],
                "rows": [["val1", "val2", ...], ...],
                "row_count": int,
                "col_count": int
            }
        """
        if not table.rows:
            return {"headers": [], "rows": [], "row_count": 0, "col_count": 0}
        
        rows_data = []
        headers = []
        
        for row_idx, row in enumerate(table.rows):
            row_data = []
            for cell in row.cells:
                # Get cell text, clean up whitespace
                cell_text = cell.text.strip()
                cell_text = re.sub(r'\s+', ' ', cell_text)  # Normalize whitespace
                row_data.append(cell_text)
            
            # First row is typically headers
            if row_idx == 0:
                headers = row_data
            else:
                rows_data.append(row_data)
        
        return {
            "headers": headers,
            "rows": rows_data,
            "row_count": len(table.rows),
            "col_count": len(table.columns) if table.rows else 0
        }
    
    @staticmethod
    def table_to_markdown(table_data: Dict[str, Any]) -> str:
        """Convert structured table data to markdown format"""
        if not table_data.get('headers'):
            return ""
        
        headers = table_data['headers']
        rows = table_data.get('rows', [])
        
        # Build markdown table
        lines = []
        
        # Header row
        lines.append("| " + " | ".join(headers) + " |")
        
        # Separator
        lines.append("| " + " | ".join(["---"] * len(headers)) + " |")
        
        # Data rows
        for row in rows:
            # Pad row if needed
            while len(row) < len(headers):
                row.append("")
            lines.append("| " + " | ".join(row[:len(headers)]) + " |")
        
        return "\n".join(lines)
    
    @staticmethod
    def extract_all_tables(doc: Document) -> List[Tuple[int, Dict[str, Any]]]:
        """
        Extract all tables from document with their approximate positions.
        
        Returns:
            List of (position_index, table_data) tuples
        """
        tables = []
        
        # Get table positions by finding the XML element positions relative to paragraphs
        # This is approximate but works for most cases
        
        for idx, table in enumerate(doc.tables):
            table_data = TableExtractor.extract_table(table)
            
            # Skip header/footer tables (usually 1x2 with metadata)
            if table_data['row_count'] <= 1:
                continue
            if table_data['col_count'] == 2 and table_data['row_count'] == 1:
                # Likely a header table with document metadata
                first_cell = table_data['headers'][0] if table_data['headers'] else ""
                if 'CHÍNH PHỦ' in first_cell or 'QUỐC HỘI' in first_cell or 'BỘ' in first_cell:
                    continue
            
            tables.append((idx, table_data))
        
        return tables
    
    @staticmethod
    def is_appendix_table(table_data: Dict[str, Any]) -> bool:
        """Check if table appears to be from an appendix (usually larger tables)"""
        # Appendix tables are typically larger
        return table_data.get('row_count', 0) > 20


class MetadataExtractor:
    """Extract metadata from legal document header"""
    
    @staticmethod
    def extract_metadata(doc: Document, file_path: str) -> Dict[str, Any]:
        """
        Extract metadata from first paragraphs:
        - Law type (Bộ luật, Luật, Nghị định, Thông tư)
        - Law number
        - Law name
        - Issuer
        """
        paragraphs = [p.text.strip() for p in doc.paragraphs[:30] if p.text.strip()]
        
        metadata = {
            "file_path": file_path,
            "file_stem": file_path.split("\\")[-1].replace(".docx", ""),
            "law_type": None,
            "law_number": None,
            "law_name": None,
            "issued_date": "",  # Ngày ban hành (để trống tạm thời)
            "effective_date": "",  # Ngày có hiệu lực (để trống tạm thời)
            "expiry_date": "",  # Ngày hết hiệu lực (để trống)
            "issuer": None,
        }
        
        # Extract law type
        for para in paragraphs[:10]:
            para_upper = para.upper()
            if 'BỘ LUẬT' in para_upper:
                metadata['law_type'] = 'Bộ luật'
                break
            elif para_upper.startswith('LUẬT'):
                metadata['law_type'] = 'Luật'
                break
            elif 'NGHỊ ĐỊNH' in para_upper:
                metadata['law_type'] = 'Nghị định'
                break
            elif 'THÔNG TƯ' in para_upper:
                metadata['law_type'] = 'Thông tư'
                break
            elif 'VĂN BẢN HỢP NHẤT' in para_upper or 'VBHN' in para_upper:
                metadata['law_type'] = 'Văn bản hợp nhất'
                break
        
        # Extract law number from filename if not found
        if not metadata['law_type']:
            filename = metadata['file_stem']
            if 'Bộ-luật' in filename or 'Bộ luật' in filename:
                metadata['law_type'] = 'Bộ luật'
            elif 'Văn-bản-hợp-nhất' in filename or 'VBHN' in filename:
                metadata['law_type'] = 'Văn bản hợp nhất'
            elif 'Nghị-định' in filename or 'Nghị định' in filename:
                metadata['law_type'] = 'Nghị định'
            elif 'Thông-tư' in filename or 'Thông tư' in filename:
                metadata['law_type'] = 'Thông tư'
            elif 'Luật' in filename:
                metadata['law_type'] = 'Luật'
        
        # Extract law number - FIRST from filename (most reliable)
        filename = metadata['file_stem']
        
        # Try to extract from filename first
        # Match patterns like: Nghị-định-145-2020-NĐ-CP, Thông-tư-09-2020-TT-BLĐTBXH
        match = re.search(r'(\d+[-]\d{4}(?:[-][A-ZĐa-zđ\-]+)?)', filename)
        if match:
            metadata['law_number'] = match.group(1)
        else:
            # Try VBHN pattern: Văn-bản-hợp-nhất-125-VBHN-VPQH
            match_vbhn = re.search(r'(\d+[-]VBHN[-][A-Z]+)', filename)
            if match_vbhn:
                metadata['law_number'] = match_vbhn.group(1)
        
        # If not found in filename, try content (skip "Căn cứ" lines)
        if not metadata['law_number']:
            for para in paragraphs[:15]:
                # Skip "Căn cứ" lines - these reference other laws, not the current law
                if 'Căn cứ' in para or 'căn cứ' in para:
                    continue
                # Pattern: 59/2020/QH14, 145/2020/NĐ-CP, 09/2020/TT-BLĐTBXH, 125/VBHN-VPQH
                match = re.search(r'(\d+[-/]\d{4}(?:[/-][A-ZĐa-zđ\-]+)?)', para)
                if match:
                    law_num = match.group(1)
                    # Normalize format
                    law_num = law_num.replace('/', '-')
                    metadata['law_number'] = law_num
                    break
                # Also check for VBHN format: số 125/VBHN-VPQH
                match_vbhn = re.search(r'(\d+[/-]VBHN[/-][A-Z]+)', para)
                if match_vbhn:
                    law_num = match_vbhn.group(1)
                    law_num = law_num.replace('/', '-')
                    metadata['law_number'] = law_num
                    break
        
        # Extract issuer - FIRST check table header (most reliable)
        # Structure: Table 1, cell [0,0] contains "CƠ QUAN BAN HÀNH\n___\nSố: ..."
        if doc.tables:
            try:
                first_table = doc.tables[0]
                if first_table.rows:
                    first_cell = first_table.rows[0].cells[0].text.strip()
                    first_line = first_cell.split('\n')[0].strip().upper()
                    
                    if 'QUỐC HỘI' in first_line:
                        metadata['issuer'] = 'Quốc hội'
                    elif 'CHÍNH PHỦ' in first_line:
                        metadata['issuer'] = 'Chính phủ'
                    elif 'BỘ LAO ĐỘNG' in first_line or 'BLĐTBXH' in first_line:
                        metadata['issuer'] = 'Bộ Lao động - Thương binh và Xã hội'
                    elif 'BỘ NỘI VỤ' in first_line:
                        metadata['issuer'] = 'Bộ Nội vụ'
                    elif 'BỘ TÀI CHÍNH' in first_line:
                        metadata['issuer'] = 'Bộ Tài chính'
                    elif 'BỘ' in first_line and 'TRƯỞNG' not in first_line:
                        # Generic ministry
                        metadata['issuer'] = first_line.strip()
            except Exception:
                pass  # Silently fail if table structure is unexpected
        
        # Fallback: look in paragraphs if not found in table
        if not metadata['issuer']:
            for para in paragraphs[:5]:
                para_upper = para.upper()
                if 'QUỐC HỘI' in para_upper:
                    metadata['issuer'] = 'Quốc hội'
                    break
                elif 'CHÍNH PHỦ' in para_upper:
                    metadata['issuer'] = 'Chính phủ'
                    break
                elif 'BỘ LAO ĐỘNG' in para_upper or 'BLĐTBXH' in para_upper:
                    metadata['issuer'] = 'Bộ Lao động - Thương binh và Xã hội'
                    break
                elif 'BỘ NỘI VỤ' in para_upper:
                    metadata['issuer'] = 'Bộ Nội vụ'
                    break
        
        # If still not found, look for "Bộ trưởng Bộ X ban hành" pattern
        if not metadata['issuer']:
            for para in paragraphs[:20]:
                if 'ban hành' in para.lower():
                    para_upper = para.upper()
                    if 'BỘ NỘI VỤ' in para_upper:
                        metadata['issuer'] = 'Bộ Nội vụ'
                        break
                    elif 'BỘ LAO ĐỘNG' in para_upper or 'BLĐTBXH' in para_upper:
                        metadata['issuer'] = 'Bộ Lao động - Thương binh và Xã hội'
                        break
                    elif 'BỘ TÀI CHÍNH' in para_upper:
                        metadata['issuer'] = 'Bộ Tài chính'
                        break
                    elif 'CHÍNH PHỦ' in para_upper:
                        metadata['issuer'] = 'Chính phủ'
                        break
                    elif 'QUỐC HỘI' in para_upper:
                        metadata['issuer'] = 'Quốc hội'
                        break
        
        # Last fallback: extract from filename
        if not metadata['issuer']:
            file_stem = metadata['file_stem'].upper()
            if 'TT-BNV' in file_stem:
                metadata['issuer'] = 'Bộ Nội vụ'
            elif 'TT-BLĐTBXH' in file_stem:
                metadata['issuer'] = 'Bộ Lao động - Thương binh và Xã hội'
            elif 'TT-BTC' in file_stem:
                metadata['issuer'] = 'Bộ Tài chính'
            elif 'NĐ-CP' in file_stem or 'ND-CP' in file_stem:
                metadata['issuer'] = 'Chính phủ'
            elif 'QH' in file_stem:
                metadata['issuer'] = 'Quốc hội'
        
        # Extract issued_date - TẠM THỜI DISABLE
        # TODO: Cần cải thiện logic để extract chính xác ngày ban hành từ header DOCX
        # (Hiện tại để trống để tránh lấy sai ngày từ 'Căn cứ...')
        
        # Extract law name - look for content after law type declaration
        # Pattern: NGHỊ ĐỊNH / LUẬT / THÔNG TƯ -> next line is the actual law name
        law_type_found_idx = -1
        law_type_keywords = ['NGHỊ ĐỊNH', 'THÔNG TƯ', 'BỘ LUẬT', 'LUẬT', 'VĂN BẢN HỢP NHẤT']
        
        for i, para in enumerate(paragraphs[:15]):
            para_stripped = para.strip().upper()
            # Check if this line is ONLY the law type declaration
            for kw in law_type_keywords:
                if para_stripped == kw or para_stripped.startswith(kw + '\n'):
                    law_type_found_idx = i
                    # Check if law name is on same line (e.g., "LUẬT\n DÂN SỐ")
                    if '\n' in para.strip():
                        parts = para.strip().split('\n', 1)
                        if len(parts) > 1 and parts[1].strip():
                            metadata['law_name'] = parts[1].strip()
                    break
            if law_type_found_idx >= 0:
                break
        
        # Look for law name in next paragraphs after law type declaration
        if law_type_found_idx >= 0 and not metadata['law_name']:
            for para in paragraphs[law_type_found_idx + 1:law_type_found_idx + 5]:
                para_stripped = para.strip()
                # Skip empty lines
                if not para_stripped:
                    continue
                # Skip separator lines (only "_", "-", "=", etc.)
                if re.match(r'^[_\-=\s]+$', para_stripped):
                    continue
                # Skip "Căn cứ..." lines
                if para_stripped.startswith('Căn cứ'):
                    break  # Law name should come before "Căn cứ" lines
                # Skip chapter declarations
                if para_stripped.upper().startswith('CHƯƠNG'):
                    break
                # This should be the law name
                if len(para_stripped) > 5:
                    metadata['law_name'] = para_stripped
                    break
        
        # Default law name if not found
        if not metadata['law_name'] and metadata['law_type'] and metadata['law_number']:
            metadata['law_name'] = f"{metadata['law_type']} số: {metadata['law_number']}"
        
        return metadata


class StructureExtractor:
    """Extract hierarchical structure from legal document"""
    
    def __init__(self):
        self.reset()
    
    def reset(self):
        """Reset state for new document"""
        self.parts = []
        self.chapters = []
        self.current_part = None
        self.current_chapter = None
        self.current_article = None
        self.current_clause = None
        self.article_counter = 0
        self.chapter_counter = 0
    
    def create_part(self, part_number: str, part_name: str) -> Dict[str, Any]:
        """Create part structure"""
        self.current_part = {
            "part_id": f"Phan_{len(self.parts) + 1}",
            "part_number": part_number,
            "part_name": part_name,
            "chapters": []
        }
        return self.current_part
    
    def create_chapter(self, chapter_number: str, chapter_name: str) -> Dict[str, Any]:
        """Create chapter structure"""
        self.chapter_counter += 1
        self.current_chapter = {
            "chapter_id": f"Chuong_{self.chapter_counter}",
            "chapter_number": chapter_number,
            "chapter_name": chapter_name,
            "chapter_order": self.chapter_counter,
            "articles": [],
            "articles_count": 0
        }
        return self.current_chapter
    
    def create_article(self, article_num: str, article_title: str, initial_content: str = "") -> Dict[str, Any]:
        """Create article structure"""
        self.article_counter += 1
        self.current_article = {
            "article_id": f"Dieu_{article_num}",
            "article_number": f"Điều {article_num}",
            "article_title": article_title,
            "article_order": self.article_counter,
            "full_content": initial_content,
            "content_length": len(initial_content),
            "clauses": [],
            "clauses_count": 0,
            "tables": []  # Tables embedded in this article
        }
        return self.current_article
    
    def add_table_to_article(self, table_data: Dict[str, Any], reference: str = ""):
        """Add table to current article"""
        if self.current_article:
            table_idx = len(self.current_article.get('tables', []))
            table_entry = {
                "table_id": f"Table_{table_idx + 1}",
                "reference": reference,
                **table_data
            }
            self.current_article['tables'].append(table_entry)
    
    def create_clause(self, clause_num: str, clause_content: str) -> Dict[str, Any]:
        """Create clause structure"""
        self.current_clause = {
            "clause_id": f"Khoan_{clause_num}",
            "clause_number": clause_num,
            "clause_content": clause_content,
            "points": []
        }
        return self.current_clause
    
    def create_point(self, point_letter: str, point_content: str) -> Dict[str, Any]:
        """Create point structure"""
        return {
            "point_id": f"Diem_{point_letter}",
            "point_letter": point_letter,
            "point_content": point_content
        }
    
    def add_content_to_article(self, content: str):
        """Add content to current article"""
        if self.current_article:
            if self.current_article['full_content']:
                self.current_article['full_content'] += '\n' + content
            else:
                self.current_article['full_content'] = content
            self.current_article['content_length'] = len(self.current_article['full_content'])
    
    def finalize_article(self):
        """Finalize current article"""
        if self.current_article:
            self.current_article['clauses_count'] = len(self.current_article['clauses'])
            
            if self.current_chapter:
                self.current_chapter['articles'].append(self.current_article)
                self.current_chapter['articles_count'] = len(self.current_chapter['articles'])
            
            self.current_article = None  # Reset to prevent duplicate
    
    def finalize_chapter(self):
        """Finalize current chapter"""
        if self.current_chapter:
            if self.current_part:
                self.current_part['chapters'].append(self.current_chapter)
            else:
                self.chapters.append(self.current_chapter)
            
            self.current_chapter = None  # Reset to prevent duplicate
    
    def finalize_part(self):
        """Finalize current part"""
        if self.current_part:
            self.parts.append(self.current_part)
            
            self.current_part = None  # Reset to prevent duplicate
    
    def get_result(self) -> Dict[str, Any]:
        """Get final structured result"""
        # Finalize any open structures
        if self.current_article:
            self.finalize_article()
        if self.current_chapter:
            self.finalize_chapter()
        if self.current_part:
            self.finalize_part()
        
        return {
            "parts": self.parts if self.parts else None,
            "chapters": self.chapters if self.chapters else []
        }
