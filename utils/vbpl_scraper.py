"""
VBPL.vn Scraper — Trích xuất metadata văn bản pháp luật từ Cơ sở dữ liệu Quốc gia
==================================================================================

Scrape metadata from https://vbpl.vn (National Database of Legal Documents)
instead of using Gemini LLM for more accurate and free metadata extraction.

Two-step process:
1. Search by law number → get ItemID + basic info (title, dates, status)
2. Fetch Thuộc tính page → get full details (issuer, signer, field, scope)

Usage:
    from utils.vbpl_scraper import VBPLScraper

    scraper = VBPLScraper()
    metadata = scraper.extract_metadata("Luật-13-2012-QH13.pdf")
    # Returns dict with all metadata fields, or None if not found
"""

import re
import time
import logging
import urllib.parse
from pathlib import Path
from typing import Optional, Dict, List, Tuple

import requests
from lxml import html

logger = logging.getLogger(__name__)


# ==================== Constants ====================

VBPL_BASE = "https://vbpl.vn"

# AJAX endpoint for search results (loaded dynamically by the site's JS)
SEARCH_AJAX_URL = f"{VBPL_BASE}/VBQPPL_UserControls/Publishing_22/TimKiem/p_KetQuaTimKiemVanBan.aspx"

# Thuộc tính (attributes) page template
ATTRS_URL_TEMPLATE = f"{VBPL_BASE}/TW/Pages/vbpq-thuoctinh.aspx?ItemID={{item_id}}"

# Known law type prefixes in filenames (longest first for greedy match)
LAW_TYPE_PREFIXES = [
    "Văn bản hợp nhất",
    "Nghị quyết liên tịch",
    "Thông tư liên tịch",
    "Nghị quyết",
    "Nghị định",
    "Quyết định",
    "Thông tư",
    "Quy định",
    "Bộ luật",
    "Pháp lệnh",
    "Luật",
    "Lệnh",
    "Hiến pháp",
]

# Request config
DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "vi-VN,vi;q=0.9,en-US;q=0.8,en;q=0.7",
}


# ==================== Filename Parser ====================

def filename_to_keyword(filename: str) -> Optional[str]:
    """
    Convert PDF filename to vbpl.vn search keyword.

    Examples:
        "Luật-13-2012-QH13.pdf"           → "Luật 13/2012/QH13"
        "Nghị định-09-2023-NĐ-CP.pdf"     → "Nghị định 09/2023/NĐ-CP"
        "Thông tư-01-2024-TT-BGDĐT.pdf"   → "Thông tư 01/2024/TT-BGDĐT"
        "Quyết định-356-QĐ-BGDĐT.pdf"     → "Quyết định 356/QĐ-BGDĐT"
    """
    stem = Path(filename).stem

    # Remove duplicate suffix like _(1), _(2)
    stem = re.sub(r'_\(\d+\)$', '', stem)
    # Remove temp prefix ~$
    stem = stem.lstrip('~$')

    if not stem:
        return None

    # Find law type prefix
    law_type = None
    rest = None
    for prefix in LAW_TYPE_PREFIXES:
        # Check both "Nghị định-..." and "Nghị-định-..." patterns
        normalized_prefix = prefix.replace(' ', '-')
        if stem.startswith(prefix + '-') or stem.startswith(prefix + ' '):
            law_type = prefix
            rest = stem[len(prefix) + 1:]
            break
        elif stem.startswith(normalized_prefix + '-'):
            law_type = prefix  # Keep canonical form with space
            rest = stem[len(normalized_prefix) + 1:]
            break

    if not law_type or not rest:
        logger.debug(f"Cannot parse law type from filename: {filename}")
        return None

    # Convert law number: "09-2023-NĐ-CP" → "09/2023/NĐ-CP"
    law_number = _reconstruct_law_number(rest)
    if not law_number:
        return None

    keyword = f"{law_type} {law_number}"
    return keyword


def _reconstruct_law_number(raw: str) -> Optional[str]:
    """
    Convert filename law number part to standard format.

    "13-2012-QH13"     → "13/2012/QH13"
    "09-2023-NĐ-CP"   → "09/2023/NĐ-CP"
    "356-QĐ-BGDĐT"    → "356/QĐ-BGDĐT"
    "01-VBHN-VPQH"     → "01/VBHN-VPQH"
    """
    # Pattern 1: number-year-code (e.g., 13-2012-QH13, 09-2023-NĐ-CP)
    m = re.match(r'^(\d+)-(\d{4})-(.+)$', raw)
    if m:
        return f"{m.group(1)}/{m.group(2)}/{m.group(3)}"

    # Pattern 2: number-code (no year, e.g., 356-QĐ-BGDĐT, 01-VBHN-VPQH)
    m = re.match(r'^(\d+)-(.+)$', raw)
    if m:
        return f"{m.group(1)}/{m.group(2)}"

    return raw  # Fallback: return as-is


# ==================== Scraper ====================

class VBPLScraper:
    """
    Scraper for vbpl.vn — Vietnam's National Legal Document Database.

    Two-step extraction:
    1. AJAX search → get ItemID, title, dates, status
    2. Attributes page → get issuer, signer, subject, field, scope
    """

    def __init__(self, delay: float = 0.5, max_retries: int = 3, timeout: int = 20):
        self.delay = delay
        self.max_retries = max_retries
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update(DEFAULT_HEADERS)
        self._request_count = 0

    def close(self):
        self.session.close()

    # ==================== Public API ====================

    def extract_metadata(self, filename: str) -> Optional[Dict[str, str]]:
        """
        Full pipeline: filename → keyword → search → attributes → metadata dict.

        Returns dict compatible with existing .meta.json format, or None if not found.
        """
        keyword = filename_to_keyword(filename)
        if not keyword:
            logger.warning(f"⚠️  Cannot parse keyword from filename: {filename}")
            return None

        logger.info(f"🔍 Searching vbpl.vn: \"{keyword}\"")

        # Step 1: Search
        search_result = self.search(keyword)
        if not search_result:
            logger.warning(f"⚠️  Not found on vbpl.vn: \"{keyword}\"")
            return None

        item_id = search_result.get('item_id')
        if not item_id:
            return None

        logger.info(f"✅ Found: ItemID={item_id} — {search_result.get('law_name', '?')}")

        # Step 2: Fetch attributes for full metadata
        attrs = self.get_attributes(item_id)

        # Merge search result + attributes (attributes take priority)
        metadata = self._merge_results(search_result, attrs)
        metadata['source'] = 'vbpl.vn'

        return metadata

    def search(self, keyword: str) -> Optional[Dict[str, str]]:
        """
        Search vbpl.vn AJAX endpoint.

        Returns first matching result:
        {
            'item_id': '27623',
            'law_number_display': 'Luật 13/2012/QH13',
            'law_name': 'Giám định tư pháp',
            'issued_date': '20/06/2012',
            'effective_date': '01/01/2013',
            'validity_status': 'Hết hiệu lực một phần',
        }
        """
        params = {
            'type': '0',
            's': '0',
            'SearchIn': 'Title,Title1',
            'Keyword': keyword,
            'IsVietNamese': 'True',
            'DivID': 'tabVB_lv1_01',
            'Page': '1',
            'DonVi': '',
            'RowPerPage': '10',
        }

        resp_text = self._get(SEARCH_AJAX_URL, params=params)
        if not resp_text:
            return None

        return self._parse_search_results(resp_text, keyword)

    def get_attributes(self, item_id: str) -> Dict[str, str]:
        """
        Fetch and parse the Thuộc tính (attributes) page for a document.

        Returns dict with all attribute fields:
        {
            'law_number': '13/2012/QH13',
            'law_type': 'Luật',
            'law_name': 'Giám định tư pháp',
            'issued_date': '20/06/2012',
            'effective_date': '01/01/2013',
            'issuer': 'Quốc hội',
            'signer': 'Nguyễn Sinh Hùng',
            'signer_title': 'Chủ tịch Quốc hội',
            'field': 'Giám định tư pháp',
            'sector': 'Tư pháp',
            'scope': 'Toàn quốc',
            'validity_status': 'Hết hiệu lực một phần',
        }
        """
        url = ATTRS_URL_TEMPLATE.format(item_id=item_id)
        resp_text = self._get(url)
        if not resp_text:
            return {}

        return self._parse_attributes_page(resp_text)

    # ==================== HTTP ====================

    def _get(self, url: str, params: dict = None) -> Optional[str]:
        """HTTP GET with retry and rate limiting."""
        for attempt in range(self.max_retries):
            try:
                # Rate limit
                if self._request_count > 0:
                    time.sleep(self.delay)
                self._request_count += 1

                resp = self.session.get(url, params=params, timeout=self.timeout)
                resp.raise_for_status()
                return resp.content.decode('utf-8')

            except requests.exceptions.Timeout:
                wait = (attempt + 1) * 5
                logger.warning(f"  Timeout (attempt {attempt+1}/{self.max_retries}), retry in {wait}s...")
                time.sleep(wait)

            except requests.exceptions.ConnectionError as e:
                wait = (attempt + 1) * 5
                logger.warning(f"  Connection error (attempt {attempt+1}/{self.max_retries}): {e}")
                time.sleep(wait)

            except requests.exceptions.HTTPError as e:
                status = e.response.status_code if e.response is not None else 0
                if status == 429:
                    wait = (attempt + 1) * 10
                    logger.warning(f"  Rate limited (429), retry in {wait}s...")
                    time.sleep(wait)
                elif status >= 500:
                    wait = (attempt + 1) * 5
                    logger.warning(f"  Server error ({status}), retry in {wait}s...")
                    time.sleep(wait)
                else:
                    logger.error(f"  HTTP error {status}: {e}")
                    return None

            except Exception as e:
                logger.error(f"  Unexpected error: {e}")
                return None

        logger.error(f"  Failed after {self.max_retries} retries: {url}")
        return None

    # ==================== Parsers ====================

    def _parse_search_results(self, html_text: str, keyword: str) -> Optional[Dict[str, str]]:
        """Parse AJAX search results HTML."""
        try:
            tree = html.fromstring(html_text)
        except Exception as e:
            logger.error(f"  Failed to parse search HTML: {e}")
            return None

        # Check result count
        msg = tree.xpath('//div[@class="message"]//span')
        if msg:
            count_el = tree.xpath('//div[@class="message"]//strong')
            count = int(count_el[0].text_content().strip()) if count_el else 0
            if count == 0:
                return None

        # Get first result item
        items = tree.xpath('//ul[@class="listLaw"]/li')
        if not items:
            return None

        item = items[0]
        result = {}

        # Title link with ItemID
        title_link = item.xpath('.//p[@class="title"]//a[contains(@href, "ItemID")]')
        if title_link:
            href = title_link[0].get('href', '')
            result['law_number_display'] = title_link[0].text_content().strip()

            # Extract ItemID from href
            m = re.search(r'ItemID=(\d+)', href)
            if m:
                result['item_id'] = m.group(1)

        # Description (law name)
        des = item.xpath('.//div[@class="des"]//p')
        if des:
            result['law_name'] = des[0].text_content().strip()

        # Dates and status from right column
        right_labels = item.xpath('.//div[@class="right"]//label')
        right_ps = item.xpath('.//div[@class="right"]//p')
        for p in right_ps:
            label_el = p.xpath('.//label')
            if not label_el:
                continue
            label_text = label_el[0].text_content().strip().rstrip(':')
            # Value = full p text minus label text
            full_text = p.text_content().strip()
            value = full_text[len(label_el[0].text_content()):].strip()

            if 'Ban hành' in label_text:
                result['issued_date'] = value
            elif 'Hiệu lực' in label_text:
                result['effective_date'] = value
            elif 'Trạng thái' in label_text:
                result['validity_status'] = value

        return result if result.get('item_id') else None

    def _parse_attributes_page(self, html_text: str) -> Dict[str, str]:
        """Parse Thuộc tính page HTML table."""
        result = {}
        try:
            tree = html.fromstring(html_text)
        except Exception as e:
            logger.error(f"  Failed to parse attributes HTML: {e}")
            return result

        # Find the properties table (contains "Số ký hiệu")
        tables = tree.xpath('//table')
        target_table = None
        for table in tables:
            text = table.text_content()
            if 'Số ký hiệu' in text and 'Ngày ban hành' in text:
                target_table = table
                break

        if target_table is None:
            logger.warning("  Could not find attributes table on page")
            return result

        rows = target_table.xpath('.//tr')
        for row in rows:
            cells = [td.text_content().strip() for td in row.xpath('.//td')]

            if len(cells) == 1:
                text = cells[0]
                # First row = law_name (title)
                if not result.get('law_name') and text and 'Tình trạng' not in text and 'Thông tin áp dụng' not in text:
                    result['law_name'] = text
                # Last row = validity status
                elif 'Tình trạng hiệu lực' in text:
                    m = re.search(r'Tình trạng hiệu lực:\s*(.+)', text)
                    if m:
                        result['validity_status'] = m.group(1).strip()

            elif len(cells) == 2:
                key, val = cells[0].strip(), cells[1].strip()
                self._map_attr_field(result, key, val)

            elif len(cells) >= 4:
                # 4-column: key1 | val1 | key2 | val2
                self._map_attr_field(result, cells[0].strip(), cells[1].strip())
                self._map_attr_field(result, cells[2].strip(), cells[3].strip())

                # Special: "Cơ quan ban hành/ Chức danh / Người ký" row has 4 cells:
                # [label, issuer, signer_title, signer_name]
                if 'Cơ quan ban hành' in cells[0]:
                    if len(cells) >= 3:
                        result['signer_title'] = cells[2].strip()
                    if len(cells) >= 4:
                        result['signer'] = cells[3].strip()

        return result

    def _map_attr_field(self, result: dict, key: str, value: str):
        """Map a Vietnamese field label to metadata dict key."""
        if not key or not value:
            return

        mapping = {
            'Số ký hiệu': 'law_number',
            'Loại văn bản': 'law_type',
            'Ngày ban hành': 'issued_date',
            'Ngày có hiệu lực': 'effective_date',
            'Ngành': 'sector',
            'Lĩnh vực': 'field',
            'Phạm vi': 'scope',
            'Ngày đăng công báo': 'gazette_date',
            'Nguồn thu thập': 'source_collection',
        }

        if key in mapping:
            result[mapping[key]] = value
        elif 'Cơ quan ban hành' in key:
            # Row: "Cơ quan ban hành/ Chức danh / Người ký" | issuer | signer_title | signer
            result['issuer'] = value

    def _merge_results(self, search: Dict, attrs: Dict) -> Dict[str, str]:
        """Merge search results + attributes into final metadata dict, converting date formats."""
        meta = {
            'law_type': '',
            'law_number': '',
            'law_name': '',
            'issuer': '',
            'issued_date': '',
            'effective_date': '',
            'expiry_date': '',
            'signer': '',
            'subject': '',
            # Extended fields
            'validity_status': '',
            'field': '',
            'scope': '',
            'signer_title': '',
            'sector': '',
        }

        # Attributes take priority (more complete)
        for key in meta:
            if key in attrs and attrs[key]:
                meta[key] = attrs[key]

        # Fill from search results if attributes didn't have them
        if not meta['law_name'] and search.get('law_name'):
            meta['law_name'] = search['law_name']
        if not meta['issued_date'] and search.get('issued_date'):
            meta['issued_date'] = search['issued_date']
        if not meta['effective_date'] and search.get('effective_date'):
            meta['effective_date'] = search['effective_date']
        if not meta['validity_status'] and search.get('validity_status'):
            meta['validity_status'] = search['validity_status']

        # Parse signer from attributes (stored in 4th cell of issuer row)
        if attrs.get('signer'):
            meta['signer'] = attrs['signer']
        if attrs.get('signer_title'):
            meta['signer_title'] = attrs['signer_title']

        # Use field as subject if subject is empty
        if not meta['subject'] and meta['field']:
            meta['subject'] = meta['field']
        elif not meta['subject'] and meta['sector']:
            meta['subject'] = meta['sector']

        # Convert date format: DD/MM/YYYY → YYYY-MM-DD
        for date_key in ['issued_date', 'effective_date', 'expiry_date']:
            if meta[date_key]:
                meta[date_key] = self._convert_date(meta[date_key])

        return meta

    @staticmethod
    def _convert_date(date_str: str) -> str:
        """Convert DD/MM/YYYY → YYYY-MM-DD. Pass through if already ISO format."""
        m = re.match(r'^(\d{2})/(\d{2})/(\d{4})$', date_str.strip())
        if m:
            return f"{m.group(3)}-{m.group(2)}-{m.group(1)}"
        return date_str  # Already ISO or unknown format


# ==================== Convenience ====================

def create_scraper(**kwargs) -> VBPLScraper:
    """Create a new scraper instance."""
    return VBPLScraper(**kwargs)
