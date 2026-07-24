"""
Text Utilities cho Legal Knowledge Graph
========================================
Các hàm tiện ích xử lý văn bản tiếng Việt pháp luật.
"""

import re
import unicodedata
from typing import List, Dict, Any, Optional, Tuple
import logging

logger = logging.getLogger(__name__)


def normalize_vietnamese_text(text: str) -> str:
    """
    Chuẩn hóa văn bản tiếng Việt.
    - Chuẩn hóa Unicode (NFC form)
    - Loại bỏ ký tự điều khiển
    - Chuẩn hóa khoảng trắng
    """
    if not text:
        return ""
    
    # Normalize Unicode to NFC (Canonical Decomposition, followed by Canonical Composition)
    text = unicodedata.normalize("NFC", text)
    
    # Remove control characters (keep newlines and tabs)
    text = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', '', text)
    
    # Normalize whitespace
    text = re.sub(r'[ \t]+', ' ', text)  # Multiple spaces/tabs to single space
    text = re.sub(r'\n{3,}', '\n\n', text)  # Multiple newlines to double newline
    
    # Strip leading/trailing whitespace
    text = text.strip()
    
    return text


def clean_legal_text(text: str) -> str:
    """
    Làm sạch văn bản pháp luật.
    - Loại bỏ các ký tự đặc biệt không cần thiết
    - Giữ lại cấu trúc quan trọng (số, chữ cái đầu mục)
    """
    if not text:
        return ""
    
    # Normalize first
    text = normalize_vietnamese_text(text)
    
    # Remove special characters but keep Vietnamese letters, numbers, punctuation
    # Keep: a-zA-Z, Vietnamese characters, 0-9, common punctuation
    text = re.sub(r'[^\w\sÀ-ỹĐđ.,;:!?()"\'\-–—/\\%°₫]', '', text, flags=re.UNICODE)
    
    # Fix common OCR errors in Vietnamese legal documents
    text = text.replace('…', '...')
    text = text.replace('"', '"').replace('"', '"')
    text = text.replace(''', "'").replace(''', "'")
    
    return text


def split_into_sentences(text: str) -> List[str]:
    """
    Tách văn bản thành các câu.
    Xử lý đặc thù tiếng Việt và văn bản pháp luật.
    """
    if not text:
        return []
    
    # Vietnamese sentence splitter
    # Split by: . ! ? ; (followed by space and capital letter or newline)
    # Be careful with abbreviations
    
    # First, protect common abbreviations
    abbreviations = [
        "TP.", "Tp.", "Q.", "P.", "TT.", "Số.", "số.",
        "NĐ-CP", "TT-BTC", "QĐ-TTg",
    ]
    
    protected_text = text
    for i, abbr in enumerate(abbreviations):
        protected_text = protected_text.replace(abbr, f"__ABBR{i}__")
    
    # Split by sentence-ending punctuation
    sentences = re.split(
        r'(?<=[.!?;:])\s+(?=[A-ZĐÀÁẢÃẠĂẰẮẲẴẶÂẦẤẨẪẬ0-9])',
        protected_text
    )
    
    # Restore abbreviations
    result = []
    for sent in sentences:
        for i, abbr in enumerate(abbreviations):
            sent = sent.replace(f"__ABBR{i}__", abbr)
        sent = sent.strip()
        if sent:
            result.append(sent)
    
    return result


def extract_article_references(text: str) -> List[Dict[str, str]]:
    """
    Trích xuất các tham chiếu đến Điều/Khoản/Điểm trong văn bản.
    
    Returns:
        List of dicts with keys: type, number, context
    """
    references = []
    
    # Pattern for "Điều X"
    article_pattern = r'[Đđ]iều\s+(\d+[a-z]?)'
    for match in re.finditer(article_pattern, text):
        # Get context (50 chars before and after)
        start = max(0, match.start() - 50)
        end = min(len(text), match.end() + 50)
        context = text[start:end]
        
        references.append({
            "type": "article",
            "number": match.group(1),
            "raw": match.group(),
            "context": context,
        })
    
    # Pattern for "khoản X Điều Y"
    clause_pattern = r'[Kk]hoản\s+(\d+[a-z]?)\s+[Đđ]iều\s+(\d+[a-z]?)'
    for match in re.finditer(clause_pattern, text):
        start = max(0, match.start() - 50)
        end = min(len(text), match.end() + 50)
        context = text[start:end]
        
        references.append({
            "type": "clause_article",
            "clause": match.group(1),
            "article": match.group(2),
            "raw": match.group(),
            "context": context,
        })
    
    # Pattern for "điểm X khoản Y Điều Z"
    point_pattern = r'[Đđ]iểm\s+([a-zđ])\s+[Kk]hoản\s+(\d+[a-z]?)\s+[Đđ]iều\s+(\d+[a-z]?)'
    for match in re.finditer(point_pattern, text):
        start = max(0, match.start() - 50)
        end = min(len(text), match.end() + 50)
        context = text[start:end]
        
        references.append({
            "type": "point_clause_article",
            "point": match.group(1),
            "clause": match.group(2),
            "article": match.group(3),
            "raw": match.group(),
            "context": context,
        })
    
    return references


def extract_money_amounts(text: str) -> List[Dict[str, Any]]:
    """
    Trích xuất các mức tiền trong văn bản (mức phạt, phí, lệ phí...).
    
    Returns:
        List of dicts with keys: amount, unit, context, type (single/range)
    """
    amounts = []
    
    # Pattern for single amount: "1.000.000 đồng" or "1,000,000 đồng"
    single_pattern = r'([\d.,]+)\s*(đồng|VND|VNĐ|triệu đồng|tỷ đồng)'
    
    # Pattern for range: "từ X đến Y đồng"
    range_pattern = r'từ\s*([\d.,]+)\s*(?:đồng\s*)?đến\s*([\d.,]+)\s*(đồng|VND|VNĐ|triệu đồng|tỷ đồng)'
    
    # Extract ranges first (they're more specific)
    for match in re.finditer(range_pattern, text, re.IGNORECASE):
        start = max(0, match.start() - 30)
        end = min(len(text), match.end() + 30)
        
        amounts.append({
            "type": "range",
            "min_amount": _parse_number(match.group(1)),
            "max_amount": _parse_number(match.group(2)),
            "unit": match.group(3),
            "raw": match.group(),
            "context": text[start:end],
        })
    
    # Extract single amounts (skip if part of a range)
    for match in re.finditer(single_pattern, text, re.IGNORECASE):
        # Check if this is part of a range
        prefix = text[max(0, match.start()-20):match.start()]
        if "từ" in prefix.lower() or "đến" in prefix.lower():
            continue
        
        start = max(0, match.start() - 30)
        end = min(len(text), match.end() + 30)
        
        amounts.append({
            "type": "single",
            "amount": _parse_number(match.group(1)),
            "unit": match.group(2),
            "raw": match.group(),
            "context": text[start:end],
        })
    
    return amounts


def _parse_number(text: str) -> float:
    """Parse Vietnamese number format to float"""
    # Remove thousand separators (. or ,) and convert to float
    # Vietnamese uses . as thousand separator and , as decimal
    text = text.strip()
    
    # If contains both . and , - assume . is thousand separator
    if '.' in text and ',' in text:
        text = text.replace('.', '').replace(',', '.')
    elif '.' in text:
        # Check if it's a decimal or thousand separator
        parts = text.split('.')
        if len(parts[-1]) == 3:  # Likely thousand separator
            text = text.replace('.', '')
        # else: it's a decimal
    elif ',' in text:
        text = text.replace(',', '.')
    
    try:
        return float(text)
    except ValueError:
        return 0.0


def extract_time_periods(text: str) -> List[Dict[str, Any]]:
    """
    Trích xuất các mốc thời gian, thời hạn trong văn bản.
    
    Returns:
        List of dicts with keys: value, unit, context, type
    """
    periods = []
    
    # Pattern for time periods: "trong thời hạn X ngày/tháng/năm"
    patterns = [
        (r'trong\s*(?:thời\s*hạn\s*)?([\d]+)\s*(ngày|tháng|năm|giờ|tuần)', 'duration'),
        (r'không\s*quá\s*([\d]+)\s*(ngày|tháng|năm|giờ|tuần)', 'max_duration'),
        (r'ít\s*nhất\s*([\d]+)\s*(ngày|tháng|năm|giờ|tuần)', 'min_duration'),
        (r'từ\s*([\d]+)\s*đến\s*([\d]+)\s*(ngày|tháng|năm|giờ|tuần)', 'range'),
        (r'([\d]+)\s*(ngày|tháng|năm)\s*làm\s*việc', 'working_days'),
    ]
    
    for pattern, period_type in patterns:
        for match in re.finditer(pattern, text, re.IGNORECASE):
            start = max(0, match.start() - 30)
            end = min(len(text), match.end() + 30)
            
            if period_type == 'range':
                periods.append({
                    "type": period_type,
                    "min_value": int(match.group(1)),
                    "max_value": int(match.group(2)),
                    "unit": match.group(3),
                    "raw": match.group(),
                    "context": text[start:end],
                })
            else:
                periods.append({
                    "type": period_type,
                    "value": int(match.group(1)),
                    "unit": match.group(2),
                    "raw": match.group(),
                    "context": text[start:end],
                })
    
    return periods


def extract_legal_subjects(text: str) -> List[Dict[str, str]]:
    """
    Trích xuất các chủ thể pháp lý phổ biến trong văn bản.
    
    Returns:
        List of dicts with keys: subject, type, context
    """
    subjects = []
    
    # Common legal subjects patterns
    patterns = {
        "CA_NHAN": [
            r'người\s+[\w\s]+(?:được|phải|có|bị)',
            r'cá\s+nhân\s+[\w\s]*(?:được|phải|có|bị)?',
            r'công\s+dân',
            r'chủ\s+sở\s+hữu',
            r'người\s+lao\s+động',
            r'người\s+sử\s+dụng\s+lao\s+động',
        ],
        "TO_CHUC": [
            r'tổ\s+chức\s+[\w\s]*(?:được|phải|có|bị)?',
            r'doanh\s+nghiệp',
            r'công\s+ty',
            r'hợp\s+tác\s+xã',
        ],
        "CO_QUAN_NHA_NUOC": [
            r'(?:Bộ|Sở|Cục|Chi cục|UBND|Ủy ban)\s+[\w\s]+',
            r'cơ\s+quan\s+(?:có\s+)?thẩm\s+quyền',
            r'cơ\s+quan\s+nhà\s+nước',
        ],
    }
    
    for subject_type, subject_patterns in patterns.items():
        for pattern in subject_patterns:
            for match in re.finditer(pattern, text, re.IGNORECASE):
                subject = match.group().strip()
                
                # Skip if too short or too long
                if len(subject) < 3 or len(subject) > 100:
                    continue
                
                start = max(0, match.start() - 30)
                end = min(len(text), match.end() + 30)
                
                subjects.append({
                    "subject": subject,
                    "type": subject_type,
                    "context": text[start:end],
                })
    
    # Remove duplicates
    seen = set()
    unique_subjects = []
    for s in subjects:
        key = s["subject"].lower()
        if key not in seen:
            seen.add(key)
            unique_subjects.append(s)
    
    return unique_subjects


def chunk_article_content(
    content: str,
    max_length: int = 3000,
    overlap: int = 500
) -> List[str]:
    """
    Chia nội dung điều luật dài thành các chunks nhỏ hơn.
    Cố gắng chia theo ranh giới câu hoặc khoản.
    
    Args:
        content: Nội dung điều luật
        max_length: Độ dài tối đa mỗi chunk (ký tự)
        overlap: Độ overlap giữa các chunks
    
    Returns:
        List of content chunks
    """
    if len(content) <= max_length:
        return [content]
    
    chunks = []
    
    # Try to split by clauses first (khoản)
    clause_pattern = r'(\d+\.\s+)'
    parts = re.split(clause_pattern, content)
    
    current_chunk = ""
    
    for i, part in enumerate(parts):
        # If adding this part would exceed max_length
        if len(current_chunk) + len(part) > max_length:
            if current_chunk:
                chunks.append(current_chunk.strip())
            
            # Start new chunk with overlap
            if overlap > 0 and current_chunk:
                overlap_text = current_chunk[-overlap:]
                current_chunk = overlap_text + part
            else:
                current_chunk = part
        else:
            current_chunk += part
    
    # Add last chunk
    if current_chunk.strip():
        chunks.append(current_chunk.strip())
    
    return chunks


def standardize_law_name(law_name: str) -> str:
    """
    Chuẩn hóa tên văn bản pháp luật.
    
    Examples:
        "nghị định 100/2019/nđ-cp" -> "Nghị định 100/2019/NĐ-CP"
        "Luật đất đai" -> "Luật Đất đai"
    """
    if not law_name:
        return ""
    
    # Uppercase law number suffixes
    suffixes = ["NĐ-CP", "TT-BTC", "TT-BTP", "TT-BGTVT", "QĐ-TTg", "NQ-CP"]
    
    result = law_name.strip()
    
    # Capitalize first letter of each word
    words = result.split()
    capitalized = []
    
    for i, word in enumerate(words):
        # Check if it's a number/suffix
        if "/" in word or any(s.lower() in word.lower() for s in suffixes):
            # Uppercase the suffix part
            for suffix in suffixes:
                if suffix.lower() in word.lower():
                    word = word.upper()
                    break
            capitalized.append(word)
        elif i == 0 or word.lower() in ["luật", "nghị", "định", "thông", "tư", "quyết", "bộ"]:
            # Capitalize important words
            capitalized.append(word.capitalize())
        else:
            capitalized.append(word.lower() if len(word) <= 3 else word.capitalize())
    
    return " ".join(capitalized)


if __name__ == "__main__":
    # Test
    test_text = """
    Phạt tiền từ 4.000.000 đồng đến 6.000.000 đồng đối với người điều khiển xe 
    thực hiện một trong các hành vi vi phạm sau đây:
    a) Không chấp hành hiệu lệnh của đèn tín hiệu giao thông, trừ trường hợp 
    quy định tại điểm c khoản 3 Điều 5 Nghị định này;
    b) Trong thời hạn 30 ngày làm việc, cơ quan có thẩm quyền phải xử lý hồ sơ.
    """
    
    print("=" * 60)
    print("TEST TEXT UTILITIES")
    print("=" * 60)
    
    print("\n1. Article References:")
    refs = extract_article_references(test_text)
    for ref in refs:
        print(f"  - {ref['type']}: {ref['raw']}")
    
    print("\n2. Money Amounts:")
    amounts = extract_money_amounts(test_text)
    for amt in amounts:
        amount_str = amt.get('amount') or f"{amt.get('min_amount')} - {amt.get('max_amount')}"
        print(f"  - {amt['type']}: {amount_str} {amt['unit']}")
    
    print("\n3. Time Periods:")
    periods = extract_time_periods(test_text)
    for period in periods:
        period_str = period.get('value') or f"{period.get('min_value')} - {period.get('max_value')}"
        print(f"  - {period['type']}: {period_str} {period['unit']}")
    
    print("\n4. Legal Subjects:")
    subjects = extract_legal_subjects(test_text)
    for subj in subjects:
        print(f"  - {subj['type']}: {subj['subject']}")
    
    print("\n5. Standardize Law Name:")
    test_names = ["nghị định 100/2019/nđ-cp", "Luật đất đai 2013", "thông tư 35/2019/tt-btc"]
    for name in test_names:
        print(f"  - '{name}' -> '{standardize_law_name(name)}'")
