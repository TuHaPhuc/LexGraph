"""
Metadata Extractor - Extract dates and metadata from legal documents
====================================================================
Uses Gemini 2.0 Flash-Lite (realtime, cheap) to extract structured metadata
from the first page/header text of legal documents.

Workflow Order:
    1. STEP 1: Extract metadata FROM PDF (first pages)
    2. STEP 2: Parse PDF to JSON with metadata already available
    (NOT: parse JSON first, then extract - that's wrong order!)

Extracts:
- law_type (Luật, Nghị định, Thông tư...)
- law_number (VD: 45/2019/QH14)
- law_name (tên đầy đủ của văn bản)
- issuer (cơ quan ban hành)
- issued_date (ngày ban hành)
- effective_date (ngày có hiệu lực)
- expiry_date (ngày hết hiệu lực, if any)
- signer (người ký, optional)
- subject (lĩnh vực, optional)

Usage:
    from utils.metadata_extractor import MetadataExtractor, RateLimitError
    
    extractor = MetadataExtractor()
    
    # Step 1: Extract from PDF first
    # Raises RateLimitError if 429 after retries - don't save, retry later
    metadata = extractor.extract_from_pdf("document.pdf")
    
    # Get suggested filename
    suggested_name = extractor.suggest_filename(metadata)
    # -> "45-2019-QH14_Luat_Lao-dong.json"
"""

import os
import sys
import json
import re
import logging
from pathlib import Path
from datetime import datetime
from typing import Dict, Any, Optional, List
from dataclasses import dataclass, asdict

logger = logging.getLogger(__name__)


# ==================== Custom Exceptions ====================

class RateLimitError(Exception):
    """
    Raised when API rate limit (429) is hit after all retries.
    Step 1 should catch this and skip the file (don't save) so it can be retried later.
    """
    pass


# ==================== Data Classes ====================

@dataclass
class LawMetadataResult:
    """Result of metadata extraction"""
    law_type: str = ""
    law_number: str = ""
    law_name: str = ""
    issuer: str = ""
    issued_date: str = ""       # Format: YYYY-MM-DD
    effective_date: str = ""    # Format: YYYY-MM-DD
    expiry_date: str = ""       # Format: YYYY-MM-DD or ""
    signer: str = ""            # Người ký
    subject: str = ""           # Lĩnh vực
    
    def to_dict(self) -> Dict[str, str]:
        return asdict(self)
    
    def is_complete(self) -> bool:
        """Check if essential fields are filled"""
        return bool(
            self.law_type and 
            self.law_number and 
            self.law_name and
            self.issued_date
        )
    
    def has_dates(self) -> bool:
        """Check if at least issued_date is available"""
        return bool(self.issued_date)

PROJECT_ROOT = Path(__file__).parent.parent.absolute()

# Set credentials
CREDENTIALS_PATH = PROJECT_ROOT / "config" / "application_default_credentials.json"
if CREDENTIALS_PATH.exists():
    os.environ.setdefault("GOOGLE_APPLICATION_CREDENTIALS", str(CREDENTIALS_PATH))

# Set project ID to suppress warning
os.environ.setdefault("GOOGLE_CLOUD_PROJECT", "project-cc522a37-361b-4c41-8c3")


# ==================== Prompt Template ====================

METADATA_EXTRACTION_PROMPT = """Phân tích văn bản pháp luật Việt Nam sau và trích xuất thông tin metadata.

VĂN BẢN:
{text}

Trả về JSON với đúng định dạng sau (CHỈ trả về JSON, không có text thêm):
{{
  "law_type": "Loại văn bản: Luật/Bộ luật/Nghị định/Nghị quyết/Thông tư/Quyết định/Pháp lệnh/Công văn/Chỉ thị/Văn bản hợp nhất",
  "law_number": "Số hiệu đầy đủ, VD: 09/2022/QH15, 100/2015/QH13, 01/2024/NĐ-CP, 36/2024/TT-BTC, 143/NQ-CP. Bao gồm năm và mã cơ quan",
  "law_name": "Tên đầy đủ của văn bản. VD: 'Luật Giá', 'Sửa đổi bổ sung một số điều của Luật Tần số vô tuyến điện', 'Quy định chi tiết một số điều của Bộ luật Lao động về thời giờ làm việc'. Với Nghị định/Nghị quyết/Thông tư/Quyết định: lấy phần sau chữ 'VỀ VIỆC' hoặc tiêu đề chính. TRƯỜNG NÀY BẮT BUỘC PHẢI CÓ GIÁ TRỊ cho mọi loại văn bản.",
  "issuer": "Cơ quan ban hành: Quốc hội/Chính phủ/Thủ tướng Chính phủ/Bộ Tài chính/Bộ Lao động...",
  "issued_date": "Ngày ký/ban hành, format YYYY-MM-DD. Tìm 'ngày X tháng Y năm Z' hoặc 'Hà Nội, ngày...'",
  "effective_date": "Ngày có hiệu lực, format YYYY-MM-DD. Tìm 'có hiệu lực thi hành từ ngày...'",
  "expiry_date": "Ngày hết hiệu lực, format YYYY-MM-DD hoặc chuỗi rỗng nếu còn hiệu lực",
  "signer": "Người ký văn bản (Chủ tịch/Thủ tướng/Bộ trưởng...)",
  "subject": "Lĩnh vực: Lao động/Dân sự/Hình sự/Đất đai/Thuế/Viễn thông/Tài chính/Giáo dục/..."
}}

LƯU Ý QUAN TRỌNG:
- law_name BẮT BUỘC phải có giá trị cho MỌI loại văn bản (Luật, Nghị định, Nghị quyết, Thông tư, Quyết định...)
- Với Nghị định: tên thường sau "NGHỊ ĐỊNH" và trước "Chương I", VD: "Quy định xử phạt vi phạm hành chính trong lĩnh vực lao động"
- Với Nghị quyết: tên thường sau "VỀ VIỆC" hoặc dòng tiêu đề chính
- Với Thông tư: tên thường sau "THÔNG TƯ" là phần "Quy định về...", "Hướng dẫn..."
- Ngày format YYYY-MM-DD. Nếu không tìm thấy, trả về ""
- Không bịa thông tin, chỉ trích xuất từ văn bản
- Chỉ trả về JSON thuần, không có markdown code block
"""


# ==================== Main Extractor Class ====================

class MetadataExtractor:
    """
    Extract metadata from legal documents using Gemini Flash-Lite.
    
    Supports extraction from:
    - PDF files (reads first page text using PyMuPDF)
    - Parsed JSON documents
    
    Gemini 2.0 Flash-Lite is used because it's fast and cheap (realtime API).
    """
    
    def __init__(
        self,
        project_id: str = "project-cc522a37-361b-4c41-8c3",
        location: str = "us-central1",  # Realtime location
        model_id: str = "gemini-2.0-flash-lite",
    ):
        """
        Initialize metadata extractor.
        
        Args:
            project_id: GCP project ID
            location: Vertex AI location for realtime API
            model_id: Model to use (Flash-Lite for cost efficiency)
        """
        self.project_id = project_id
        self.location = location
        self.model_id = model_id
        self._client = None
        
        logger.info(f"MetadataExtractor: model={model_id}, location={location}")
    
    @property
    def client(self):
        """Lazy-initialize Vertex AI client"""
        if self._client is None:
            from google import genai
            self._client = genai.Client(
                vertexai=True,
                project=self.project_id,
                location=self.location,
            )
        return self._client
    
    # ==================== Core Extraction ====================
    
    def extract_from_pdf(
        self,
        pdf_path: str,
        force_llm: bool = True,
    ) -> Dict[str, str]:
        """
        Extract metadata from PDF file by reading FIRST PAGE text only,
        then calling Gemini LLM for structured extraction.
        
        Args:
            pdf_path: Path to PDF file
            force_llm: Kept for backward compat (always True)
            
        Returns:
            Dict with extracted metadata fields
        """
        import fitz  # PyMuPDF
        
        pdf_path = Path(pdf_path)
        
        if not pdf_path.exists():
            logger.error(f"PDF file not found: {pdf_path}")
            return self._get_empty_metadata()
        
        try:
            # Extract text from FIRST PAGE only
            doc = fitz.open(str(pdf_path))
            first_page = doc[0]
            first_page_text = first_page.get_text("text").strip()
            doc.close()
            
            if len(first_page_text) < 50:
                logger.warning(f"Insufficient text on first page: {pdf_path.name}")
                return self._get_empty_metadata()
            
            logger.info(f"Extracted {len(first_page_text)} chars (page 1) from {pdf_path.name}")
            
            # Regex as backup/validation
            regex_result = self._extract_with_regex_from_text(first_page_text)
            
            # Always call LLM
            try:
                logger.info("Calling Gemini LLM for metadata extraction...")
                llm_result = self._extract_with_llm(first_page_text)
                
                # LLM takes priority, regex fills empty fields
                merged = {}
                for key in ["law_type", "law_number", "law_name", "issuer",
                            "issued_date", "effective_date", "expiry_date",
                            "signer", "subject"]:
                    merged[key] = llm_result.get(key, "") or regex_result.get(key, "")
                
                logger.info("✅ Metadata extracted via LLM")
                return merged
                
            except RateLimitError:
                # Don't fallback to regex - re-raise so file is skipped and retried later
                raise
                
            except Exception as e:
                logger.error(f"LLM metadata extraction failed: {e}")
                logger.info("Falling back to regex extraction")
                return regex_result
                
        except Exception as e:
            logger.error(f"Error extracting from PDF {pdf_path}: {e}")
            return self._get_empty_metadata()
    
    def _extract_with_regex_from_text(self, text: str) -> Dict[str, str]:
        """
        Extract metadata from raw text using regex patterns.
        
        Args:
            text: Raw text from PDF
            
        Returns:
            Dict with extracted metadata
        """
        result = self._get_empty_metadata()
        
        # Use only header area (first 1000 chars) for law_type detection
        # This prevents matching "LUẬT" that appears as references in content
        header_text = text[:1000]
        
        # Detect law_type - ORDER MATTERS! More specific patterns first
        # Check "THÔNG TƯ", "NGHỊ ĐỊNH" before "LUẬT" 
        law_type_patterns = [
            (r'\bTHÔNG\s+TƯ\b', 'Thông tư'),
            (r'\bNGHỊ\s+ĐỊNH\b', 'Nghị định'),
            (r'\bQUYẾT\s+ĐỊNH\b', 'Quyết định'),
            (r'\bBỘ\s+LUẬT\b', 'Bộ luật'),
            (r'\bVĂN\s+BẢN\s+HỢP\s+NHẤT\b', 'Văn bản hợp nhất'),
            (r'\bLUẬT\b(?:\s+SỐ)?', 'Luật'),  # "LUẬT" last since it's common as reference
        ]
        
        for pattern, law_type in law_type_patterns:
            if re.search(pattern, header_text, re.IGNORECASE):
                result["law_type"] = law_type
                break
        
        # Extract law_number: "Số: XX/YYYY/QH14" or "XX/YYYY/NĐ-CP"
        number_patterns = [
            r'[Ss]ố[:\s]+(\d+[-/]\d{4}[-/][A-Z0-9\-]+)',
            r'(\d+[-/]\d{4}[-/](?:QH|NĐ|TT|QĐ|VBHN)[A-Z0-9\-]*)',
        ]
        
        for pattern in number_patterns:
            match = re.search(pattern, text)
            if match:
                result["law_number"] = match.group(1).strip()
                break
        
        # If law_type not detected from text, derive from law_number suffix
        if not result["law_type"] and result["law_number"]:
            law_num = result["law_number"].upper()
            if "TT-" in law_num or "/TT" in law_num:
                result["law_type"] = "Thông tư"
            elif "NĐ-" in law_num or "/NĐ" in law_num:
                result["law_type"] = "Nghị định"
            elif "QH" in law_num:
                result["law_type"] = "Luật"
            elif "QĐ-" in law_num or "/QĐ" in law_num:
                result["law_type"] = "Quyết định"
            elif "VBHN" in law_num:
                result["law_type"] = "Văn bản hợp nhất"
        
        # Extract issuer
        issuer_patterns = [
            (r'\bQUỐC\s+HỘI\b', 'Quốc hội'),
            (r'\bCHÍNH\s+PHỦ\b', 'Chính phủ'),
            (r'\bTHỦ\s+TƯỚNG\b', 'Thủ tướng Chính phủ'),
            (r'\bBỘ\s+TRƯỞNG\b', 'Bộ trưởng'),
            (r'\bBỘ\s+TÀI\s+CHÍNH\b', 'Bộ Tài chính'),
            (r'\bBỘ\s+LAO\s+ĐỘNG\b', 'Bộ Lao động - Thương binh và Xã hội'),
            (r'\bBỘ\s+GIÁO\s+DỤC\b', 'Bộ Giáo dục và Đào tạo'),
        ]
        
        for pattern, issuer in issuer_patterns:
            if re.search(pattern, header_text, re.IGNORECASE):
                result["issuer"] = issuer
                break
        
        # Extract issued_date: "ngày DD tháng MM năm YYYY"
        date_patterns = [
            r'ngày\s+(\d{1,2})\s+tháng\s+(\d{1,2})\s+năm\s+(\d{4})',
        ]
        
        for pattern in date_patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            if matches:
                # First match is usually issued_date (in header)
                day, month, year = matches[0]
                result["issued_date"] = f"{year}-{int(month):02d}-{int(day):02d}"
                break
        
        # Extract effective_date from "có hiệu lực thi hành từ ngày..."
        effective_patterns = [
            r'(?:có\s+)?hiệu\s+lực\s+(?:thi\s+hành\s+)?(?:từ|kể\s+từ)\s+ngày\s+(\d{1,2})\s+tháng\s+(\d{1,2})\s+năm\s+(\d{4})',
            r'(?:có\s+)?hiệu\s+lực\s+(?:thi\s+hành\s+)?(?:từ|kể\s+từ)\s+ngày\s+(\d{1,2})/(\d{1,2})/(\d{4})',
        ]
        
        for pattern in effective_patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                day, month, year = match.groups()
                result["effective_date"] = f"{year}-{int(month):02d}-{int(day):02d}"
                break
        
        return result

    def extract_from_json(self, json_path: str) -> Dict[str, str]:
        """
        Extract metadata from a parsed JSON document.
        
        Reads the JSON, extracts header text + last article text,
        and uses Gemini to extract structured metadata.
        
        Args:
            json_path: Path to parsed legal document JSON
            
        Returns:
            Dict with extracted metadata fields
        """
        json_path = Path(json_path)
        
        if not json_path.exists():
            logger.error(f"JSON file not found: {json_path}")
            return {}
        
        with open(json_path, 'r', encoding='utf-8') as f:
            document = json.load(f)
        
        return self.extract_from_document(document)
    
    def extract_from_document(self, document: Dict[str, Any]) -> Dict[str, str]:
        """
        Extract metadata from a parsed document dict.
        
        Combines header text with last-article text to find
        both issued_date (in header) and effective_date (in last article).
        
        Args:
            document: Parsed document dictionary
            
        Returns:
            Dict with metadata fields
        """
        # Build text for analysis
        analysis_text = self._build_analysis_text(document)
        
        if not analysis_text or len(analysis_text) < 50:
            logger.warning("Insufficient text for metadata extraction")
            return self._get_empty_metadata()
        
        # Try regex-based extraction first (no API cost)
        regex_result = self._extract_with_regex(analysis_text, document)
        
        # If regex found all dates, no need for LLM
        if regex_result.get("issued_date") and regex_result.get("effective_date"):
            logger.info("Metadata extracted via regex (no LLM needed)")
            return regex_result
        
        # Use Gemini for extraction
        try:
            llm_result = self._extract_with_llm(analysis_text)
            
            # Merge: regex takes priority for non-empty fields
            merged = {}
            for key in ["law_type", "law_number", "law_name", "issuer",
                        "issued_date", "effective_date", "expiry_date"]:
                merged[key] = regex_result.get(key) or llm_result.get(key, "")
            
            return merged
            
        except Exception as e:
            logger.error(f"LLM metadata extraction failed: {e}")
            return regex_result
    
    def extract_batch(
        self,
        json_dir: str,
        pattern: str = "*.json"
    ) -> Dict[str, Dict[str, str]]:
        """
        Extract metadata from all documents in a directory.
        
        Args:
            json_dir: Directory with parsed JSON files
            pattern: Glob pattern
            
        Returns:
            Dict of filename → metadata
        """
        json_dir = Path(json_dir)
        results = {}
        
        json_files = sorted(json_dir.glob(pattern))
        json_files = [f for f in json_files if not f.name.startswith('_')]
        
        logger.info(f"Extracting metadata from {len(json_files)} files in {json_dir}")
        
        for jf in json_files:
            try:
                metadata = self.extract_from_json(str(jf))
                results[jf.name] = metadata
                
                dates = f"issued={metadata.get('issued_date', '?')}, effective={metadata.get('effective_date', '?')}"
                logger.info(f"  ✓ {jf.name}: {dates}")
                
            except Exception as e:
                logger.error(f"  ✗ {jf.name}: {e}")
                results[jf.name] = self._get_empty_metadata()
        
        return results
    
    # ==================== Text Building ====================
    
    def _build_analysis_text(self, document: Dict[str, Any]) -> str:
        """
        Build text for metadata analysis from document structure.
        
        Extracts:
        1. Existing metadata fields
        2. First few articles' content (contains header/preamble info)
        3. Last article's content (often contains effective_date)
        """
        parts = []
        
        # 1. Include existing metadata 
        metadata = document.get("law_metadata", document.get("metadata", {}))
        if metadata:
            meta_lines = []
            for k, v in metadata.items():
                if v and k not in ("file_path", "file_stem"):
                    meta_lines.append(f"{k}: {v}")
            if meta_lines:
                parts.append("METADATA HIỆN CÓ:\n" + "\n".join(meta_lines))
        
        # 2. First articles (header context, preamble, etc.)
        chapters = document.get("chapters", [])
        first_articles_text = []
        article_count = 0
        
        for chapter in chapters:
            for article in chapter.get("articles", []):
                if article_count >= 3:  # First 3 articles
                    break
                content = article.get("full_content", "")
                if content:
                    first_articles_text.append(
                        f"{article.get('article_number', '')}: {content[:500]}"
                    )
                article_count += 1
            if article_count >= 3:
                break
        
        if first_articles_text:
            parts.append("NỘI DUNG ĐẦU:\n" + "\n---\n".join(first_articles_text))
        
        # 3. Last article (often contains effective_date)
        if chapters:
            last_chapter = chapters[-1]
            last_articles = last_chapter.get("articles", [])
            if last_articles:
                last_article = last_articles[-1]
                last_content = last_article.get("full_content", "")
                if last_content:
                    parts.append(
                        f"ĐIỀU KHOẢN CUỐI ({last_article.get('article_number', '')}):\n{last_content[:1000]}"
                    )
        
        return "\n\n".join(parts)
    
    # ==================== Regex Extraction ====================
    
    def _extract_with_regex(
        self,
        text: str,
        document: Dict[str, Any],
    ) -> Dict[str, str]:
        """
        Try to extract metadata using regex patterns (free, no API call).
        """
        result = self._get_empty_metadata()
        
        # Get existing metadata
        metadata = document.get("law_metadata", document.get("metadata", {}))
        result["law_type"] = metadata.get("law_type", "")
        result["law_number"] = metadata.get("law_number", "")
        result["law_name"] = metadata.get("law_name", "")
        result["issuer"] = metadata.get("issuer", "")
        
        # Extract issued_date: "ngày DD tháng MM năm YYYY"
        date_patterns = [
            # Vietnamese date format
            r'ngày\s+(\d{1,2})\s+tháng\s+(\d{1,2})\s+năm\s+(\d{4})',
        ]
        
        for pattern in date_patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            if matches:
                # First match is usually issued_date (in header)
                day, month, year = matches[0]
                result["issued_date"] = f"{year}-{int(month):02d}-{int(day):02d}"
                
                # If there's a second match in last article, it might be effective_date
                if len(matches) > 1:
                    day, month, year = matches[-1]
                    result["effective_date"] = f"{year}-{int(month):02d}-{int(day):02d}"
                break
        
        # Extract effective_date from "có hiệu lực thi hành từ ngày..."
        effective_patterns = [
            r'(?:có\s+)?hiệu\s+lực\s+(?:thi\s+hành\s+)?(?:từ|kể\s+từ)\s+ngày\s+(\d{1,2})\s+tháng\s+(\d{1,2})\s+năm\s+(\d{4})',
            r'(?:có\s+)?hiệu\s+lực\s+(?:thi\s+hành\s+)?(?:từ|kể\s+từ)\s+ngày\s+(\d{1,2})/(\d{1,2})/(\d{4})',
        ]
        
        for pattern in effective_patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                day, month, year = match.groups()
                result["effective_date"] = f"{year}-{int(month):02d}-{int(day):02d}"
                break
        
        # Extract expiry_date from "hết hiệu lực từ ngày..."
        expiry_patterns = [
            r'hết\s+hiệu\s+lực\s+(?:từ|kể\s+từ)?\s*ngày\s+(\d{1,2})\s+tháng\s+(\d{1,2})\s+năm\s+(\d{4})',
        ]
        
        for pattern in expiry_patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                day, month, year = match.groups()
                result["expiry_date"] = f"{year}-{int(month):02d}-{int(day):02d}"
                break
        
        return result
    
    # ==================== LLM Extraction ====================
    
    def _extract_with_llm(self, text: str, max_retries: int = 5) -> Dict[str, str]:
        """
        Extract metadata using Gemini Flash-Lite with retry on 429.
        
        Raises:
            RateLimitError: If rate limited after all retries (don't save file, retry later)
        """
        import time
        from google.genai import types
        
        prompt = METADATA_EXTRACTION_PROMPT.format(text=text[:2000])  # First page header only
        
        # Longer waits: 10s, 20s, 40s, 60s, 120s (total ~4 min)
        wait_times = [10, 20, 40, 60, 120]
        
        for attempt in range(max_retries):
            try:
                response = self.client.models.generate_content(
                    model=self.model_id,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        temperature=0.1,
                        max_output_tokens=1024,
                    ),
                )
                
                response_text = response.text.strip()
                return self._parse_json_response(response_text)
                
            except Exception as e:
                if "429" in str(e) or "RESOURCE_EXHAUSTED" in str(e):
                    wait = wait_times[min(attempt, len(wait_times) - 1)]
                    logger.warning(f"⏳ Rate limited (429). Sleeping {wait}s... (attempt {attempt+1}/{max_retries})")
                    time.sleep(wait)
                else:
                    raise  # Non-429 errors propagate immediately
        
        raise RateLimitError(f"Still rate limited after {max_retries} retries (~4 min). Will retry on next run.")
    
    def _parse_json_response(self, text: str) -> Dict[str, str]:
        """Parse JSON from LLM response, handling markdown code blocks"""
        # Remove markdown code blocks if present
        text = re.sub(r'^```(?:json)?\s*', '', text, flags=re.MULTILINE)
        text = re.sub(r'\s*```$', '', text, flags=re.MULTILINE)
        text = text.strip()
        
        try:
            data = json.loads(text)
            
            # Validate and clean fields
            result = self._get_empty_metadata()
            for key in result:
                if key in data and isinstance(data[key], str):
                    result[key] = data[key].strip()
            
            return result
            
        except json.JSONDecodeError:
            logger.warning(f"Failed to parse LLM response as JSON: {text[:200]}")
            return self._get_empty_metadata()
    
    @staticmethod
    def _get_empty_metadata() -> Dict[str, str]:
        """Return empty metadata dict"""
        return {
            "law_type": "",
            "law_number": "",
            "law_name": "",
            "issuer": "",
            "issued_date": "",
            "effective_date": "",
            "expiry_date": "",
            "signer": "",
            "subject": "",
        }
    
    def suggest_filename(
        self,
        metadata: Dict[str, str],
        extension: str = ".json",
    ) -> str:
        """
        Suggest a standardized filename based on extracted metadata.
        
        Format: {law_number}_{law_type}_{law_name_short}{extension}
        Example: "45-2019-QH14_Luat_Lao-dong.json"
        
        Args:
            metadata: Extracted metadata dict
            extension: File extension (default: .json)
            
        Returns:
            Suggested filename string
        """
        law_number = metadata.get("law_number", "unknown")
        law_type = metadata.get("law_type", "")
        law_name = metadata.get("law_name", "")
        
        # Clean law_number for filename (replace / with -)
        law_number_clean = law_number.replace("/", "-").replace("\\", "-")
        
        # Shorten law_type
        type_map = {
            "Luật": "Luat",
            "Bộ luật": "BoLuat",
            "Nghị định": "ND",
            "Thông tư": "TT",
            "Quyết định": "QD",
            "Văn bản hợp nhất": "VBHN",
        }
        law_type_short = type_map.get(law_type, law_type.replace(" ", "-"))
        
        # Shorten law_name (first 30 chars, remove special chars)
        if law_name:
            # Take first 3 words or 30 chars
            words = law_name.split()[:4]
            name_short = "-".join(words)[:30]
            # Remove special chars
            name_short = re.sub(r'[^\w\-]', '', name_short)
        else:
            name_short = "vietnam-law"
        
        # Build filename
        parts = [law_number_clean]
        if law_type_short:
            parts.append(law_type_short)
        if name_short:
            parts.append(name_short)
        
        filename = "_".join(parts) + extension
        return filename
    
    def save_metadata(
        self,
        metadata: Dict[str, str],
        source_file: str,
        output_dir: str = "data/metadata",
    ) -> Path:
        """
        Save extracted metadata to a JSON file.
        
        Args:
            metadata: Extracted metadata dict
            source_file: Original PDF/DOCX filename
            output_dir: Output directory for metadata files
            
        Returns:
            Path to saved metadata file
        """
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        
        # Create metadata record
        record = {
            "source_file": source_file,
            "extracted_at": datetime.now().isoformat(),
            "metadata": metadata,
            "suggested_filename": self.suggest_filename(metadata),
        }
        
        # Save with source filename .meta.json
        stem = Path(source_file).stem
        output_file = output_dir / f"{stem}.meta.json"
        
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(record, f, ensure_ascii=False, indent=2)
        
        logger.info(f"Saved metadata: {output_file}")
        return output_file
    
    def update_json_metadata(
        self,
        json_path: str,
        metadata: Dict[str, str],
    ) -> bool:
        """
        Update a JSON document file with extracted metadata.
        
        Args:
            json_path: Path to JSON file to update
            metadata: Dict with metadata fields to update
            
        Returns:
            True if successful, False otherwise
        """
        json_path = Path(json_path)
        
        if not json_path.exists():
            logger.error(f"JSON file not found: {json_path}")
            return False
        
        try:
            with open(json_path, 'r', encoding='utf-8') as f:
                document = json.load(f)
            
            # Find or create metadata section
            meta_key = "law_metadata" if "law_metadata" in document else "metadata"
            if meta_key not in document:
                document["law_metadata"] = {}
                meta_key = "law_metadata"
            
            # Update only non-empty fields
            for key, value in metadata.items():
                if value:  # Only update if value is not empty
                    document[meta_key][key] = value
            
            # Write back
            with open(json_path, 'w', encoding='utf-8') as f:
                json.dump(document, f, ensure_ascii=False, indent=2)
            
            logger.info(f"Updated metadata in: {json_path.name}")
            return True
            
        except Exception as e:
            logger.error(f"Error updating JSON metadata: {e}")
            return False


# ==================== CLI Interface ====================

def main():
    """CLI interface for metadata extraction"""
    import argparse
    
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s'
    )
    
    parser = argparse.ArgumentParser(description="Extract metadata from legal documents")
    parser.add_argument("input", help="PDF/JSON file or directory path")
    parser.add_argument("-o", "--output", help="Output JSON file for results")
    parser.add_argument("--model", default="gemini-2.0-flash-lite", help="Model to use")
    parser.add_argument("--pdf", action="store_true", help="Force PDF extraction mode")
    parser.add_argument("-v", "--verbose", action="store_true", help="Verbose output")
    
    args = parser.parse_args()
    
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)
    
    extractor = MetadataExtractor(model_id=args.model)
    
    input_path = Path(args.input)
    
    if input_path.is_file():
        # Single file
        if args.pdf or input_path.suffix.lower() == '.pdf':
            result = extractor.extract_from_pdf(str(input_path))
        else:
            result = extractor.extract_from_json(str(input_path))
        print(json.dumps(result, ensure_ascii=False, indent=2))
        
    elif input_path.is_dir():
        # Directory - check for PDFs or JSONs
        pdf_files = list(input_path.glob("*.pdf"))
        json_files = list(input_path.glob("*.json"))
        
        results = {}
        
        if args.pdf or pdf_files:
            # Process PDF files
            logger.info(f"Processing {len(pdf_files)} PDF files...")
            for pdf_file in sorted(pdf_files):
                try:
                    metadata = extractor.extract_from_pdf(str(pdf_file))
                    results[pdf_file.name] = metadata
                    dates = f"issued={metadata.get('issued_date', '?')}, effective={metadata.get('effective_date', '?')}"
                    logger.info(f"  ✓ {pdf_file.name}: {dates}")
                except Exception as e:
                    logger.error(f"  ✗ {pdf_file.name}: {e}")
        else:
            # Process JSON files
            results = extractor.extract_batch(str(input_path))
        
        print(f"\n{'='*60}")
        print(f"Metadata Extraction Results ({len(results)} files)")
        print(f"{'='*60}")
        
        for filename, metadata in results.items():
            print(f"\n  {filename}:")
            for k, v in metadata.items():
                if v:
                    print(f"    {k}: {v}")
        
        if args.output:
            with open(args.output, 'w', encoding='utf-8') as f:
                json.dump(results, f, ensure_ascii=False, indent=2)
            print(f"\n✓ Saved to: {args.output}")
    else:
        print(f"Error: {input_path} not found")


if __name__ == "__main__":
    main()
