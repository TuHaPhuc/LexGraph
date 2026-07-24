"""
Pattern Matching for Vietnamese Legal Documents
================================================
Regex patterns to identify different structural elements.
"""

import re
from typing import Optional, Tuple


class PatternMatcher:
    """Pattern matcher for legal document elements"""
    
    # Patterns for document structure
    PART_PATTERNS = [
        r'^PHẦN\s+(THỨ\s+)?([IVXLCDM]+|\d+)',
        r'^Phần\s+(thứ\s+)?([a-z]+|\d+)',
    ]
    
    CHAPTER_PATTERNS = [
        r'^CHƯƠNG\s+([IVXLCDM]+|\d+)',
        r'^Chương\s+([IVXLCDM]+|\d+)',
    ]
    
    # Skip patterns - phần cần bỏ qua
    SKIP_PATTERNS = [
        r'^PHỤ\s+LỤC',
        r'^Phụ\s+lục',
        r'^MỤC\s+LỤC',
        r'^Mục\s+lục',
        r'^Điều\s+khoản\s+thi\s+hành',
        r'^ĐIỀU\s+KHOẢN\s+THI\s+HÀNH',
    ]
    
    ARTICLE_PATTERN = r'^Điều\s+(\d+)[\.\s]+(.+)?'
    
    CLAUSE_PATTERN = r'^\s*(\d+)[\.\)]\s+([A-ZĐÁÀẢÃẠĂẮẰẲẴẶÂẤẦẨẪẬÉÈẺẼẸÊẾỀỂỄỆÍÌỈĨỊÓÒỎÕỌÔỐỒỔỖỘƠỚỜỞỠỢÚÙỦŨỤƯỨỪỬỮỰÝỲỶỸỴ].*)'
    
    POINT_PATTERN = r'^\s*([a-zđ])[\.\)]\s+(.*)'
    
    SUB_POINT_PATTERN = r'^\s*-\s+(.*)'
    
    @staticmethod
    def should_skip(text: str) -> bool:
        """Check if text is in skip section (Phụ lục, Mục lục, etc.)"""
        text = text.strip()
        return any(re.match(p, text, re.IGNORECASE) for p in PatternMatcher.SKIP_PATTERNS)
    
    @staticmethod
    def is_part(text: str) -> bool:
        """Check if text is PHẦN"""
        text = text.strip()
        return any(re.match(p, text, re.IGNORECASE) for p in PatternMatcher.PART_PATTERNS)
    
    @staticmethod
    def is_chapter(text: str) -> bool:
        """Check if text is CHƯƠNG"""
        text = text.strip()
        return any(re.match(p, text, re.IGNORECASE) for p in PatternMatcher.CHAPTER_PATTERNS)
    
    @staticmethod
    def is_article(text: str) -> bool:
        """Check if text is ĐIỀU"""
        text = text.strip()
        return bool(re.match(PatternMatcher.ARTICLE_PATTERN, text))
    
    @staticmethod
    def is_clause(text: str) -> bool:
        """Check if text is KHOẢN (numbered list item)"""
        text = text.strip()
        # Must start with number followed by . or )
        # Must have uppercase Vietnamese letter after
        return bool(re.match(PatternMatcher.CLAUSE_PATTERN, text))
    
    @staticmethod
    def is_point(text: str) -> bool:
        """Check if text is ĐIỂM (lettered list item)"""
        text = text.strip()
        return bool(re.match(PatternMatcher.POINT_PATTERN, text))
    
    @staticmethod
    def is_sub_point(text: str) -> bool:
        """Check if text is sub-point (dash list)"""
        text = text.strip()
        return bool(re.match(PatternMatcher.SUB_POINT_PATTERN, text))
    
    @staticmethod
    def extract_part(text: str) -> Optional[Tuple[str, str]]:
        """Extract part number and name"""
        text = text.strip()
        for pattern in PatternMatcher.PART_PATTERNS:
            match = re.match(pattern, text, re.IGNORECASE)
            if match:
                # Get remaining text as name
                part_number = match.group(0)
                remaining = text[match.end():].strip()
                return (part_number, remaining)
        return None
    
    @staticmethod
    def extract_chapter(text: str) -> Optional[Tuple[str, str]]:
        """Extract chapter number and name"""
        text = text.strip()
        for pattern in PatternMatcher.CHAPTER_PATTERNS:
            match = re.match(pattern, text, re.IGNORECASE)
            if match:
                chapter_number = match.group(0)
                remaining = text[match.end():].strip()
                return (chapter_number, remaining)
        return None
    
    @staticmethod
    def extract_article(text: str) -> Optional[Tuple[str, str]]:
        """Extract article number and title"""
        text = text.strip()
        match = re.match(PatternMatcher.ARTICLE_PATTERN, text)
        if match:
            article_num = match.group(1)
            article_title = match.group(2).strip() if match.group(2) else ""
            return (article_num, article_title)
        return None
    
    @staticmethod
    def extract_clause(text: str) -> Optional[Tuple[str, str]]:
        """Extract clause number and content"""
        text = text.strip()
        match = re.match(PatternMatcher.CLAUSE_PATTERN, text)
        if match:
            clause_num = match.group(1)
            clause_content = match.group(2)
            return (clause_num, clause_content)
        return None
    
    @staticmethod
    def extract_point(text: str) -> Optional[Tuple[str, str]]:
        """Extract point letter and content"""
        text = text.strip()
        match = re.match(PatternMatcher.POINT_PATTERN, text)
        if match:
            point_letter = match.group(1)
            point_content = match.group(2)
            return (point_letter, point_content)
        return None
    
    @staticmethod
    def normalize_roman_numeral(roman: str) -> str:
        """Normalize Roman numeral (e.g., 'i' -> 'I')"""
        return roman.upper()
    
    @staticmethod
    def roman_to_int(roman: str) -> int:
        """Convert Roman numeral to integer"""
        roman = roman.upper()
        values = {
            'I': 1, 'V': 5, 'X': 10, 'L': 50,
            'C': 100, 'D': 500, 'M': 1000
        }
        
        total = 0
        prev_value = 0
        
        for char in reversed(roman):
            value = values.get(char, 0)
            if value < prev_value:
                total -= value
            else:
                total += value
            prev_value = value
        
        return total
