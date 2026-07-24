#!/usr/bin/env python
"""
Step 5: Load Entities to Neo4j
==============================
Load extracted entities and relationships into Neo4j graph database.

Pipeline:
1. Read parsed batch results (*_parsed.json from step 4)
2. Validate entities & relationships
3. DEDUPLICATE entities by ID (merge source_ids, descriptions)
4. DEDUPLICATE relationships by (source_id, target_id, relation_type)
5. Build document structure from input JSON files (VAN_BAN → CHUONG → DIEU_KHOAN)
6. Load all to Neo4j with MERGE semantics (safe for re-runs & production)
7. Create EXTRACTED_FROM links (entity → DIEU_KHOAN)
8. Verify: check for orphan nodes

Input:  data/batch_outputs/{job_name}_parsed.json
Output: Neo4j database (entities, relationships, document structure)

Usage:
    # Load with dedup + structure (test DB, default)
    python scripts/step5_load_neo4j.py --input data/batch_outputs/job_parsed.json

    # Dry run: validate + dedup stats only
    python scripts/step5_load_neo4j.py --input file.json --dry-run

    # Test with first 14 documents (1/3)
    python scripts/step5_load_neo4j.py --input file.json --limit 14

    # Clear DB before loading
    python scripts/step5_load_neo4j.py --input file.json --clear-db

    # Production DB
    python scripts/step5_load_neo4j.py --input file.json --prod-db
"""

import os
import sys
import json
import hashlib
import re
import argparse
import logging
import time
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Any, Tuple, Set, Optional
from collections import defaultdict

# Add project root (scripts/pipeline/ → 2 levels up → project root)
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

# Load .env
from dotenv import load_dotenv
load_dotenv(PROJECT_ROOT / ".env")

# Set credentials
CREDENTIALS_PATH = PROJECT_ROOT / "config" / "application_default_credentials.json"
if CREDENTIALS_PATH.exists():
    os.environ.setdefault("GOOGLE_APPLICATION_CREDENTIALS", str(CREDENTIALS_PATH))

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


# ==================== Configuration ====================

DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "data" / "batch_outputs"
INPUT_DIRS = [
    PROJECT_ROOT / "data" / "inputs",
    PROJECT_ROOT / "data" / "inputs-append",
]

# Workspace label — MUST match production query system (Entity_legal_vn)
WORKSPACE = "legal_vn"

# ==================== Neo4j Connection ====================
# Connection reads from .env (default: Docker local neo4j://localhost:7687)
# See docker-compose.neo4j.yml for local setup.


def load_neo4j_storage():
    """
    Create Neo4j storage with workspace label.
    Reads connection from .env: NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD, NEO4J_DATABASE.
    """
    try:
        from storage.neo4j_storage import Neo4jStorage, Neo4jConfig

        config = Neo4jConfig(
            uri=os.getenv("NEO4J_URI", "bolt://localhost:7687"),
            user=os.getenv("NEO4J_USER", "neo4j"),
            password=os.getenv("NEO4J_PASSWORD", ""),
            database=os.getenv("NEO4J_DATABASE", "neo4j"),
            workspace=WORKSPACE,
        )
        logger.info(f"📦 Neo4j: {config.uri} | workspace={WORKSPACE}")

        if not config.uri or not config.password:
            logger.error("Neo4j not configured. Set NEO4J_URI and NEO4J_PASSWORD in .env")
            return None

        return Neo4jStorage(config)
    except ImportError:
        logger.error("Neo4j storage module not found")
        return None


# ==================== ID Generation ====================

def gen_id(text: str, prefix: str) -> str:
    """Generate deterministic ID: {prefix}_{md5(text)[:12]}"""
    return f"{prefix}_{hashlib.md5(text.encode()).hexdigest()[:12]}"


def extract_article_num(source_id: str) -> str:
    """
    Extract JUST the article number from various formats:
    - 'Điều 55. Điều kiện...' → '55'
    - '36. Chương trình...'   → '36'
    - 'Điều 3'               → '3'
    - '3'                     → '3'
    """
    # Try "Điều X" format first
    match = re.match(r'^Điều\s+(\d+[a-zA-Z]?(?:\.\d+)?(?:\s?bis|\s?ter)?)', source_id)
    if match:
        return match.group(1)
    
    # Try "X. Title" or just "X" format
    match = re.match(r'^(\d+[a-zA-Z]?(?:\.\d+)?(?:\s?bis|\s?ter)?)', source_id)
    if match:
        return match.group(1)
    
    # Fallback: return as-is
    return source_id.strip()


def parse_source_id(source_id: str) -> Tuple[str, str, str]:
    """
    Parse source_id format: "Điều X. Title - Law Name" or "X. Title - Law Name"
    
    Returns:
        (article_number, article_title, law_name)
    """
    if ' - ' not in source_id:
        return ('', '', '')
    
    parts = source_id.rsplit(' - ', 1)
    if len(parts) != 2:
        return ('', '', '')
    
    article_part, law_name = parts
    law_name = law_name.strip()
    
    # Extract article_number and title from article_part
    # Format: "Điều X. Title" or "X. Title"
    dieu_match = re.match(r'^Điều\s+(\d+[a-zA-Z]?)\s*\.\s*(.+)', article_part)
    if dieu_match:
        return (dieu_match.group(1), dieu_match.group(2).strip(), law_name)
    
    num_match = re.match(r'^(\d+[a-zA-Z]?)\s*\.\s*(.+)', article_part)
    if num_match:
        return (num_match.group(1), num_match.group(2).strip(), law_name)
    
    # Just number
    num_only = re.match(r'^Điều\s+(\d+[a-zA-Z]?)$', article_part)
    if num_only:
        return (num_only.group(1), '', law_name)
    
    num_only2 = re.match(r'^(\d+[a-zA-Z]?)$', article_part)
    if num_only2:
        return (num_only2.group(1), '', law_name)
    
    return ('', article_part.strip(), law_name)


# ==================== Entity Type Normalization ====================

# Valid canonical entity types
# - 21 base types from config/entity_types.py EntityType enum
# - CHINH_SACH (discovered by Gemini, valid legal concept)
# - 30 genuine new types discovered by Gemini extraction (domain-specific)
VALID_ENTITY_TYPES = {
    # === 21 base enum types ===
    "CA_NHAN", "TO_CHUC", "CO_QUAN_NHA_NUOC", "VAN_BAN_QUY_PHAM",
    "DIEU_KHOAN", "DIEU_KIEN", "HANH_VI_HOP_PHAP", "HANH_VI_VI_PHAM",
    "TAI_SAN", "GIAY_TO_PHAP_LY", "BIEN_PHAP_XU_LY", "HINH_PHAT",
    "QUYEN", "NGHIA_VU", "LINH_VUC", "DIA_DIEM", "THOI_HAN",
    "THOI_DIEM", "SU_KIEN", "TIEU_CHUAN", "HO_GIA_DINH",
    # === Genuine new types from Gemini (domain-specific) ===
    "CHINH_SACH",           # Chính sách (policy)
    "CHUC_VU",              # Chức vụ (position/title)
    "THU_TUC",              # Thủ tục (procedure)
    "NGUYEN_TAC",           # Nguyên tắc (principle)
    "QUY_DINH",             # Quy định (regulation/rule)
    "MUC_TIEU",             # Mục tiêu (objective)
    "KET_QUA",              # Kết quả (result)
    "DU_AN",                # Dự án (project)
    "DON_VI",               # Đơn vị (unit)
    "THONG_TIN",            # Thông tin (information)
    "THONG_TIN_LIEN_HE",   # Thông tin liên hệ (contact info)
    "THONG_TIN_LIEN_LAC",  # Thông tin liên lạc (contact info)
    "THONG_TIN_DINH_DANH", # Thông tin định danh (identity info)
    "BENH_LY",              # Bệnh lý (disease/condition)
    "BO_PHAN_CO_THE",       # Bộ phận cơ thể (body part)
    "CHAT_DOC_HAI",         # Chất độc hại (toxic substance)
    "TAI_BIEN",             # Tai biến (complication)
    "TIN_NGUONG",           # Tín ngưỡng (belief)
    "TON_GIAO",             # Tôn giáo (religion)
    "NGON_NGU",             # Ngôn ngữ (language)
    "KHOA_HOC",             # Khoa học (science/discipline)
    "HOC_PHAN",             # Học phần (course module)
    "KIEN_THUC",            # Kiến thức (knowledge)
    "TRINH_DO",             # Trình độ (qualification level)
    "PHUONG_PHAP",          # Phương pháp (method)
    "CACH_THUC_THUC_HIEN", # Cách thức thực hiện (implementation)
    "HINH_THUC_DANH_GIA",  # Hình thức đánh giá (evaluation)
    "DON_VI_DO_LUONG",      # Đơn vị đo lường (measurement unit)
    "DON_VI_TINH",          # Đơn vị tính (calculation unit)
    "SO_LUONG",             # Số lượng (quantity)
    "MA_SO",                # Mã số (code number)
    "CHUONG_TRINH",         # Chương trình (program)
}

# Map truncated/typo entity types → correct canonical type
# ONLY fixes truncation errors and typos from Gemini LLM output
# Genuine new types are kept in VALID_ENTITY_TYPES above
ENTITY_TYPE_FIX_MAP = {
    # CA_NHAN truncations
    "CA": "CA_NHAN", "CA_": "CA_NHAN", "CA_NH": "CA_NHAN",
    "CA_NHAN/TO_CHUC": "CA_NHAN", "CA_NHAN_TO_CHUC": "CA_NHAN",
    "DAN": "CA_NHAN",
    # TO_CHUC truncations
    "TO": "TO_CHUC", "TO_": "TO_CHUC", "TO_CH": "TO_CHUC",
    # CO_QUAN_NHA_NUOC truncations
    "CO_": "CO_QUAN_NHA_NUOC", "CO_QUAN": "CO_QUAN_NHA_NUOC",
    "CO_QUAN_": "CO_QUAN_NHA_NUOC", "CO_QUAN_N": "CO_QUAN_NHA_NUOC",
    "CO_QUAN_NHA": "CO_QUAN_NHA_NUOC", "CO_QUAN_NHA_": "CO_QUAN_NHA_NUOC",
    "CO_QUAN_NHA_NU": "CO_QUAN_NHA_NUOC", "CO_QUAN_NHA_DUOC": "CO_QUAN_NHA_NUOC",
    # VAN_BAN_QUY_PHAM truncations
    "VAN_BAN": "VAN_BAN_QUY_PHAM", "VAN_BAN_": "VAN_BAN_QUY_PHAM",
    "VAN_BAN_PHAM": "VAN_BAN_QUY_PHAM", "VAN_BAN_QU": "VAN_BAN_QUY_PHAM",
    "VAN_BAN_QUY": "VAN_BAN_QUY_PHAM", "VAN_BAN_QUY_": "VAN_BAN_QUY_PHAM",
    "VAN_BAN_QUY_NUOC": "VAN_BAN_QUY_PHAM", "VAN_QUAN_QUY_PHAM": "VAN_BAN_QUY_PHAM",
    "VAN_QUY_PHAM": "VAN_BAN_QUY_PHAM",
    # DIEU_KHOAN truncations
    "DIE": "DIEU_KHOAN", "DIEU": "DIEU_KHOAN", "DIEU_": "DIEU_KHOAN",
    "DIEU_K": "DIEU_KHOAN", "DIEU_KHO": "DIEU_KHOAN", "DIEU_KHOAP": "DIEU_KHOAN",
    # DIEU_KIEN truncations
    "DIEU_KI": "DIEU_KIEN", "DIEU_KIAN": "DIEU_KIEN", "DIEU_KIHOAN": "DIEU_KIEN",
    # HANH_VI_HOP_PHAP truncations
    "HANH": "HANH_VI_HOP_PHAP", "HANH_": "HANH_VI_HOP_PHAP",
    "HANH_PHAP": "HANH_VI_HOP_PHAP", "HANH_VI": "HANH_VI_HOP_PHAP",
    "HANH_VI_": "HANH_VI_HOP_PHAP", "HANH_VI_HOP": "HANH_VI_HOP_PHAP",
    "HANH_VI_HOP_": "HANH_VI_HOP_PHAP", "HANH_VI_HOP_PH": "HANH_VI_HOP_PHAP",
    "HANH_VI_HOP_NUOC": "HANH_VI_HOP_PHAP", "HANH_VI_PHAP": "HANH_VI_HOP_PHAP",
    "HANHVI_HOP_PHAP": "HANH_VI_HOP_PHAP", "HANH VI_HOP_PHAP": "HANH_VI_HOP_PHAP",
    # HANH_VI_VI_PHAM truncations
    "HANH_VI_PHAM": "HANH_VI_VI_PHAM", "HANH_VI_VI": "HANH_VI_VI_PHAM",
    # HINH_PHAT truncations
    "HINH": "HINH_PHAT", "HINH_PH": "HINH_PHAT", "HINH_PHAP": "HINH_PHAT",
    "H": "HINH_PHAT",
    # BIEN_PHAP_XU_LY truncations
    "BIEN_PHAP_XU": "BIEN_PHAP_XU_LY", "BIEN_PHAP_XU_": "BIEN_PHAP_XU_LY",
    # GIAY_TO_PHAP_LY truncations
    "G": "GIAY_TO_PHAP_LY", "GIA": "GIAY_TO_PHAP_LY",
    "GIAY": "GIAY_TO_PHAP_LY", "GIAY_": "GIAY_TO_PHAP_LY",
    "GIAY_TO": "GIAY_TO_PHAP_LY", "GIAY_TO_": "GIAY_TO_PHAP_LY",
    "GIAY_TO_LY": "GIAY_TO_PHAP_LY", "GIAY_TO_PH": "GIAY_TO_PHAP_LY",
    "GIAY_TO_PHAP": "GIAY_TO_PHAP_LY", "GIAY_TO_PHAP_": "GIAY_TO_PHAP_LY",
    # LINH_VUC truncations
    "LIN": "LINH_VUC", "LINH": "LINH_VUC", "LINH_V": "LINH_VUC",
    "LINH_VPHAM": "LINH_VUC",
    # NGHIA_VU truncations
    "NGHIA_": "NGHIA_VU", "NGHINH_VU": "NGHIA_VU",
    # TAI_SAN truncations
    "TA": "TAI_SAN", "TAI": "TAI_SAN", "TAI_": "TAI_SAN",
    # THOI_HAN truncations
    "TH": "THOI_HAN", "THOI": "THOI_HAN", "HAN": "THOI_HAN", "THOI_LUONG": "THOI_HAN",
    # THOI_DIEM truncations
    "THOI_DIEN": "THOI_DIEM",
    # TIEU_CHUAN truncations
    "TIEU_CHU": "TIEU_CHUAN", "TIEU_CHUOC": "TIEU_CHUAN",
    # SU_KIEN truncations
    "SU_": "SU_KIEN",
    # CHUONG_TRINH (Vietnamese char fix)
    "CHƯƠNG_TRÌNH": "CHUONG_TRINH",
}


def normalize_entity_type(entity_type: str) -> str:
    """
    Normalize entity_type to a canonical value.
    
    Handles Gemini LLM extraction errors:
    - Truncated types: "CO_QUAN_NHA_" → "CO_QUAN_NHA_NUOC"
    - Typos: "DIEU_KIHOAN" → "DIEU_KIEN"
    - Vietnamese chars: "CHƯƠNG_TRÌNH" → "CHUONG_TRINH"
    
    Preserves genuine new types discovered by Gemini (CHUC_VU, THU_TUC, etc.)
    
    Returns canonical type, or original if already valid.
    """
    if entity_type in VALID_ENTITY_TYPES:
        return entity_type
    
    # Check fix map
    fixed = ENTITY_TYPE_FIX_MAP.get(entity_type)
    if fixed:
        return fixed
    
    # Try prefix matching: find longest matching valid type prefix
    best_match = None
    best_len = 0
    for valid in VALID_ENTITY_TYPES:
        if entity_type.startswith(valid[:3]) and len(valid) > best_len:
            # Check if entity_type is a prefix of a valid type
            if valid.startswith(entity_type) or entity_type.startswith(valid):
                best_match = valid
                best_len = len(valid)
    
    if best_match:
        return best_match
    
    # Fallback: return as-is (will still work, just non-canonical)
    logger.debug(f"Unknown entity_type: {entity_type}")
    return entity_type


# ==================== Validation ====================

def validate_entity(entity: dict) -> bool:
    """Validate entity has required fields: id, name, entity_type"""
    if not entity.get('id') or not entity.get('name') or len(entity.get('name', '')) < 2:
        return False
    if not (entity.get('entity_type') or entity.get('type')):
        return False
    return True


def validate_relationship(rel: dict) -> bool:
    """Validate relationship: source_id, target_id, relation_type"""
    if not rel.get('source_id') or not rel.get('target_id'):
        return False
    if not (rel.get('relation_type') or rel.get('type')):
        return False
    return True


# ==================== Deduplication ====================

def deduplicate_entities(raw_entities: List[dict]) -> List[dict]:
    """
    Merge duplicate entities by ID.
    
    For each unique ID:
    - Merge source_ids (all unique values)
    - Merge descriptions (unique, separated by ' | ')
    - Keep first seen name, entity_type
    - Extract and collect source metadata from source_ids
    
    Returns:
        List of deduplicated entity dicts
    """
    groups: Dict[str, dict] = {}
    
    for entity in raw_entities:
        eid = entity['id']
        
        if eid not in groups:
            groups[eid] = {
                'id': eid,
                'name': entity.get('name', ''),
                'entity_type': normalize_entity_type(entity.get('entity_type', '')),
                'descriptions': set(),
                'source_ids': set(),
                'source_laws': set(),
                'source_chapters': set(),
                'source_articles': set(),
                'source_article_titles': set(),
            }
        
        merged = groups[eid]
        
        # Merge descriptions
        desc = entity.get('description', '').strip()
        if desc:
            merged['descriptions'].add(desc)
        
        # Merge source_ids and extract metadata from them
        for sid in entity.get('source_ids', []):
            if sid:
                merged['source_ids'].add(sid)
                # Parse source_id to extract metadata
                article_num, article_title, law_name = parse_source_id(sid)
                if article_num:
                    merged['source_articles'].add(article_num)
                if article_title:
                    merged['source_article_titles'].add(article_title)
                if law_name:
                    merged['source_laws'].add(law_name)
        
        # Also collect explicit source metadata if present
        for field, key in [
            ('source_laws', 'source_law'),
            ('source_chapters', 'source_chapter'),
            ('source_articles', 'source_article'),
            ('source_article_titles', 'source_article_title'),
        ]:
            val = entity.get(key)
            if val and isinstance(val, str) and val.strip():
                merged[field].add(val.strip())
    
    # Convert sets to final format
    result = []
    for eid, merged in groups.items():
        result.append({
            'id': eid,
            'name': merged['name'],
            'entity_type': merged['entity_type'],
            'description': ' | '.join(sorted(merged['descriptions']))[:2000],
            'source_ids': sorted(merged['source_ids']),
            # Keep first source law/chapter/article for Neo4j properties
            # (all are already in source_ids for full traceability)
            'source_law': sorted(merged['source_laws'])[0] if merged['source_laws'] else '',
            'source_chapter': sorted(merged['source_chapters'])[0] if merged['source_chapters'] else '',
            'source_article': sorted(merged['source_articles'])[0] if merged['source_articles'] else '',
            'source_article_title': sorted(merged['source_article_titles'])[0] if merged['source_article_titles'] else '',
        })
    
    return result


def deduplicate_relationships(
    raw_relationships: List[dict],
    valid_entity_ids: Set[str],
) -> List[dict]:
    """
    Merge duplicate relationships by (source_id, target_id, relation_type).
    Also filter out relationships referencing non-existent entities.
    
    Returns:
        List of deduplicated relationship dicts, count of dangling filtered
    """
    groups: Dict[Tuple[str, str, str], dict] = {}
    dangling_count = 0
    
    for rel in raw_relationships:
        src = rel['source_id']
        tgt = rel['target_id']
        rtype = rel.get('relation_type', '') or rel.get('type', '')
        
        # Filter dangling relationships (entities not in deduped set)
        if src not in valid_entity_ids or tgt not in valid_entity_ids:
            dangling_count += 1
            continue
        
        # Skip self-referencing
        if src == tgt:
            continue
        
        key = (src, tgt, rtype)
        
        if key not in groups:
            groups[key] = {
                'source_id': src,
                'target_id': tgt,
                'relation_type': rtype,
                'descriptions': set(),
                'keywords': set(),
                'source_ids': set(),
                'weight': 0.0,
                'count': 0,
            }
        
        merged = groups[key]
        merged['count'] += 1
        
        desc = rel.get('description', '').strip()
        if desc:
            merged['descriptions'].add(desc)
        
        for kw in rel.get('keywords', []):
            if kw:
                merged['keywords'].add(kw)
        
        for sid in rel.get('source_ids', []):
            if sid:
                merged['source_ids'].add(sid)
        
        merged['weight'] = max(merged['weight'], rel.get('weight', 1.0))
    
    result = []
    for key, merged in groups.items():
        result.append({
            'source_id': merged['source_id'],
            'target_id': merged['target_id'],
            'relation_type': merged['relation_type'],
            'description': ' | '.join(sorted(merged['descriptions']))[:1000],
            'keywords': sorted(merged['keywords']),
            'source_ids': sorted(merged['source_ids']),
            'weight': merged['weight'],
        })
    
    return result, dangling_count


# ==================== Document Structure ====================

def find_input_files_for_laws(law_names: Set[str]) -> Dict[str, str]:
    """
    Map batch law_names to their input JSON files (data/inputs/ + data/inputs-append/).
    
    Returns:
        Dict mapping law_name → file_path
    """
    # Build index: law_name → file_path
    input_index: Dict[str, str] = {}
    
    for input_dir in INPUT_DIRS:
        if not input_dir.exists():
            continue
        for fn in input_dir.iterdir():
            if not fn.name.endswith('.json') or fn.name.startswith('_') or fn.name.startswith('test'):
                continue
            try:
                with open(fn, 'r', encoding='utf-8') as f:
                    doc = json.load(f)
                ln = doc.get('law_metadata', {}).get('law_name', '')
                if ln:
                    input_index[ln] = str(fn)
            except Exception:
                pass
    
    # Match batch law_names to input files
    matched: Dict[str, str] = {}
    
    for law_name in law_names:
        # Exact match
        if law_name in input_index:
            matched[law_name] = input_index[law_name]
            continue
        
        # Partial match (law_name is substring of input or vice versa)
        for input_law, path in input_index.items():
            if law_name.upper() in input_law.upper() or input_law.upper() in law_name.upper():
                matched[law_name] = path
                break
    
    return matched


def build_document_structures(
    law_names: Set[str],
    storage,
) -> Dict[str, Any]:
    """
    Create VAN_BAN_GOC → CHUONG → DIEU_KHOAN hierarchy in Neo4j.
    Skips documents that already exist in the database.
    
    Uses law_number for reliable matching (avoids law_name inconsistency issues).
    
    Returns:
        Stats dict with counts
    """
    matched_files = find_input_files_for_laws(law_names)
    
    # Check for existing VAN_BAN_GOC using law_number (reliable) + law_name (fallback)
    existing_by_law_number = storage.get_existing_van_ban_goc_by_law_number()
    existing_by_name = storage.get_existing_van_ban_goc()
    
    stats = {
        "laws_found": len(matched_files),
        "laws_not_found": len(law_names) - len(matched_files),
        "laws_skipped": 0,
        "laws_created": 0,
        "total_chapters": 0,
        "total_articles": 0,
    }
    
    unmatched = law_names - set(matched_files.keys())
    if unmatched:
        logger.warning(f"⚠️  {len(unmatched)} law_names not found in inputs:")
        for u in sorted(unmatched):
            logger.warning(f"    - {u}")
    
    # Determine which laws to skip vs create using law_number matching
    to_create = {}
    skipped = []
    for law_name, file_path in matched_files.items():
        # Strategy 1: Match by law_number (most reliable)
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                doc = json.load(f)
            law_number = doc.get('law_metadata', {}).get('law_number', '')
            normalized_ln = law_number.strip().replace('-', '/').replace(' ', '')
            
            if normalized_ln and normalized_ln in existing_by_law_number:
                skipped.append(law_name)
                continue
        except Exception:
            pass
        
        # Strategy 2: Match by law_name (fallback)
        if law_name in existing_by_name:
            skipped.append(law_name)
        else:
            to_create[law_name] = file_path
    
    stats['laws_skipped'] = len(skipped)
    
    if skipped:
        logger.info(f"\n⏭️  Skipping {len(skipped)} existing VAN_BAN_GOC:")
        for s in sorted(skipped):
            logger.info(f"    - {s[:60]}...")
    
    if not to_create:
        logger.info(f"\n📚 No new document structures to create (all {len(skipped)} already exist)")
        return stats
    
    logger.info(f"\n📚 Building document structure for {len(to_create)} NEW laws...")
    
    for law_name, file_path in sorted(to_create.items()):
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                doc = json.load(f)
            
            storage.add_legal_document_structure(doc)
            
            chapters = doc.get('chapters', [])
            articles = sum(len(ch.get('articles', [])) for ch in chapters)
            stats['total_chapters'] += len(chapters)
            stats['total_articles'] += articles
            stats['laws_created'] += 1
            
        except Exception as e:
            logger.error(f"  Failed to create structure for {law_name}: {e}")
    
    logger.info(f"  ✓ Created: {stats['laws_created']} VAN_BAN, "
                f"{stats['total_chapters']} CHUONG, {stats['total_articles']} DIEU_KHOAN")
    if stats['laws_skipped'] > 0:
        logger.info(f"  ⏭️  Skipped: {stats['laws_skipped']} existing VAN_BAN")
    
    return stats


# ==================== EXTRACTED_FROM Links ====================

def create_extracted_from_links(
    entities: List[dict],
    storage,
) -> int:
    """
    Create EXTRACTED_FROM links from entities to their source DIEU_KHOAN nodes.
    Uses batch UNWIND for performance.
    
    Groups entities by (law_name, article_number) and creates links in bulk.
    """
    # Build article → entity_ids mapping from entity source_ids
    article_entities: Dict[Tuple[str, str], Set[str]] = defaultdict(set)
    
    for entity in entities:
        for source_id in entity.get('source_ids', []):
            article_number, _, law_name = parse_source_id(source_id)
            if article_number and law_name:
                article_entities[(law_name, article_number)].add(entity['id'])
    
    logger.info(f"\n🔗 Creating EXTRACTED_FROM links for {len(article_entities)} articles...")
    
    total_links = 0
    for (law_name, article_number), entity_ids in article_entities.items():
        try:
            count = storage.link_entities_to_article_batch(
                entity_ids=list(entity_ids),
                article_number=article_number,
                law_name=law_name,
            )
            total_links += count
        except Exception as e:
            logger.debug(f"  Could not link to {article_number} ({law_name}): {e}")
    
    logger.info(f"  ✓ Created {total_links:,} EXTRACTED_FROM links")
    return total_links


# ==================== Main Load Function ====================

def load_parsed_json(
    input_file: Path,
    storage,
    dry_run: bool = False,
    batch_size: int = 5000,
    limit_laws: int = 0,
    clear_db: bool = False,
) -> dict:
    """
    Full loading pipeline with deduplication and document structure.
    
    Pipeline:
    1. Read & validate entities/relationships
    2. Deduplicate entities by ID (merge source_ids, descriptions)
    3. Deduplicate relationships by (src, tgt, type), filter dangling
    4. [Optional] Limit to N laws for testing
    5. Clear DB if requested
    6. Create indexes
    7. Build document structure (VAN_BAN → CHUONG → DIEU_KHOAN)
    8. Load deduplicated entities
    9. Load deduplicated relationships
    10. Create EXTRACTED_FROM links
    11. Verify: print orphan stats
    
    Args:
        input_file: Path to *_parsed.json
        storage: Neo4jStorage instance
        dry_run: Validate + dedup stats only
        batch_size: Batch size for Neo4j operations
        limit_laws: If > 0, only process first N laws (for testing)
        clear_db: Clear all data before loading
    """
    t_start = time.time()
    
    with open(input_file, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    job_name = data.get('job_name', input_file.stem)
    results = data.get('results', [])
    validation = data.get('validation', {})
    
    print(f"\n{'='*70}")
    print(f"  STEP 5: Load to Neo4j (with Dedup + Document Structure)")
    print(f"{'='*70}")
    print(f"  Input:     {input_file.name}")
    print(f"  Job:       {job_name}")
    print(f"  Results:   {len(results):,}")
    print(f"  Workspace: {WORKSPACE} → labels: Entity_{WORKSPACE}")
    print(f"  Dry Run:   {dry_run}")
    print(f"  Clear DB:  {clear_db}")
    print(f"  Limit:     {limit_laws if limit_laws > 0 else 'ALL'}")
    if validation:
        print(f"")
        print(f"  Step 4 Validation (pre-validated):")
        print(f"    Entities:  {validation.get('entities_valid', '?')} valid / {validation.get('entities_raw', '?')} raw")
        print(f"    Rels:      {validation.get('relationships_valid', '?')} valid / {validation.get('relationships_raw', '?')} raw")
        src = validation.get('metadata_from_index', 0)
        print(f"    Metadata:  {'index' if src > 0 else 'prompt-parsed'} ({src} from index)")
    print(f"{'='*70}\n")
    
    # ── Phase 1: Collect & Validate ──────────────────────────────────────
    logger.info("Phase 1: Collecting and validating...")
    
    stats = {
        "total_results": len(results),
        "entities_raw": 0,
        "entities_valid": 0,
        "entities_invalid": 0,
        "entities_deduped": 0,
        "relationships_raw": 0,
        "relationships_valid": 0,
        "relationships_invalid": 0,
        "relationships_deduped": 0,
        "relationships_dangling": 0,
        "entities_loaded": 0,
        "relationships_loaded": 0,
        "extracted_from_links": 0,
        "doc_structure": {},
    }
    
    all_entities_raw = []
    all_relationships_raw = []
    law_names_in_data = set()
    
    for result in results:
        entities = result.get('entities', [])
        relationships = result.get('relationships', [])
        source = result.get('source', {})
        
        law_name = source.get('law_name', '')
        if law_name:
            law_names_in_data.add(law_name)
        
        for entity in entities:
            stats["entities_raw"] += 1
            if validate_entity(entity):
                # Add source metadata
                entity['source_law'] = law_name
                entity['source_chapter'] = source.get('chapter', '')
                entity['source_article'] = source.get('article_number', '')
                entity['source_article_title'] = source.get('article_title', '')
                stats["entities_valid"] += 1
                all_entities_raw.append(entity)
            else:
                stats["entities_invalid"] += 1
        
        for rel in relationships:
            stats["relationships_raw"] += 1
            if validate_relationship(rel):
                stats["relationships_valid"] += 1
                all_relationships_raw.append(rel)
            else:
                stats["relationships_invalid"] += 1
    
    logger.info(f"  Raw entities:      {stats['entities_raw']:,} → {stats['entities_valid']:,} valid")
    logger.info(f"  Raw relationships: {stats['relationships_raw']:,} → {stats['relationships_valid']:,} valid")
    logger.info(f"  Law documents:     {len(law_names_in_data)}")
    
    # ── Phase 2: Limit by law (for testing) ──────────────────────────────
    if limit_laws > 0:
        selected_laws = sorted(law_names_in_data)[:limit_laws]
        selected_laws_set = set(selected_laws)
        
        all_entities_raw = [e for e in all_entities_raw if e.get('source_law', '') in selected_laws_set]
        all_relationships_raw_filtered = []
        # Collect valid entity IDs from limited set
        limited_entity_ids = set(e['id'] for e in all_entities_raw)
        for rel in all_relationships_raw:
            if rel['source_id'] in limited_entity_ids and rel['target_id'] in limited_entity_ids:
                all_relationships_raw_filtered.append(rel)
        all_relationships_raw = all_relationships_raw_filtered
        law_names_in_data = selected_laws_set
        
        logger.info(f"\n  ⚠️  LIMITED to {limit_laws} laws: {len(all_entities_raw):,} entities, {len(all_relationships_raw):,} relationships")
        for law in selected_laws:
            logger.info(f"    - {law}")
    
    # ── Phase 3: Deduplicate ─────────────────────────────────────────────
    logger.info("\nPhase 2: Deduplicating...")
    
    deduped_entities = deduplicate_entities(all_entities_raw)
    stats["entities_deduped"] = len(deduped_entities)
    
    valid_entity_ids = set(e['id'] for e in deduped_entities)
    deduped_relationships, dangling = deduplicate_relationships(all_relationships_raw, valid_entity_ids)
    stats["relationships_deduped"] = len(deduped_relationships)
    stats["relationships_dangling"] = dangling
    
    reduction_e = (1 - len(deduped_entities) / max(len(all_entities_raw), 1)) * 100
    reduction_r = (1 - len(deduped_relationships) / max(len(all_relationships_raw), 1)) * 100
    
    logger.info(f"  Entities:      {len(all_entities_raw):,} → {len(deduped_entities):,} ({reduction_e:.1f}% reduction)")
    logger.info(f"  Relationships: {len(all_relationships_raw):,} → {len(deduped_relationships):,} ({reduction_r:.1f}% reduction)")
    logger.info(f"  Dangling rels: {dangling:,} filtered (missing entity)")
    
    # Dedup stats: top entities by source_ids count
    by_sources = sorted(deduped_entities, key=lambda e: len(e['source_ids']), reverse=True)[:5]
    logger.info(f"\n  Top 5 entities by source coverage:")
    for e in by_sources:
        logger.info(f"    {e['name']} ({e['entity_type']}): {len(e['source_ids'])} sources")
    
    if dry_run:
        print(f"\n{'='*70}")
        print(f"  ⚠️  DRY RUN — No data written to Neo4j")
        print(f"{'='*70}")
        print(f"  Raw entities:     {stats['entities_valid']:,}")
        print(f"  Deduped entities: {stats['entities_deduped']:,}")
        print(f"  Raw rels:         {stats['relationships_valid']:,}")
        print(f"  Deduped rels:     {stats['relationships_deduped']:,}")
        print(f"  Dangling rels:    {stats['relationships_dangling']:,}")
        print(f"  Laws:             {len(law_names_in_data)}")
        print(f"{'='*70}")
        return stats
    
    if storage is None:
        logger.error("Neo4j storage not available")
        return stats
    
    # ── Phase 4: Clear DB ────────────────────────────────────────────────
    if clear_db:
        logger.info("\n🗑️  Clearing database...")
        storage.clear_workspace()
        logger.info("  ✓ Database cleared")
    
    # ── Phase 5: Create Indexes ──────────────────────────────────────────
    logger.info("\n📇 Ensuring indexes...")
    storage.ensure_indexes()
    
    # ── Phase 6: Document Structure ──────────────────────────────────────
    logger.info("\nPhase 3: Building document structure...")
    doc_stats = build_document_structures(law_names_in_data, storage)
    stats["doc_structure"] = doc_stats
    
    # ── Phase 7: Load Entities ───────────────────────────────────────────
    logger.info(f"\nPhase 4: Loading {len(deduped_entities):,} entities (batch_size={batch_size})...")
    t_entities = time.time()
    
    for i in range(0, len(deduped_entities), batch_size):
        batch = deduped_entities[i:i + batch_size]
        try:
            storage.add_entities_batch(batch)
            stats["entities_loaded"] += len(batch)
            progress = min(i + batch_size, len(deduped_entities))
            logger.info(f"  {progress:,}/{len(deduped_entities):,} entities loaded")
        except Exception as e:
            logger.error(f"  Error loading entity batch at {i}: {e}")
    
    t_entities_done = time.time()
    logger.info(f"  ✓ {stats['entities_loaded']:,} entities in {t_entities_done - t_entities:.1f}s")
    
    # ── Phase 8: Load Relationships ──────────────────────────────────────
    logger.info(f"\nPhase 5: Loading {len(deduped_relationships):,} relationships...")
    t_rels = time.time()
    
    for i in range(0, len(deduped_relationships), batch_size):
        batch = deduped_relationships[i:i + batch_size]
        try:
            storage.add_relationships_batch(batch)
            stats["relationships_loaded"] += len(batch)
            progress = min(i + batch_size, len(deduped_relationships))
            logger.info(f"  {progress:,}/{len(deduped_relationships):,} relationships loaded")
        except Exception as e:
            logger.error(f"  Error loading relationship batch at {i}: {e}")
    
    t_rels_done = time.time()
    logger.info(f"  ✓ {stats['relationships_loaded']:,} relationships in {t_rels_done - t_rels:.1f}s")
    
    # ── Phase 9: EXTRACTED_FROM Links ────────────────────────────────────
    logger.info("\nPhase 6: Creating EXTRACTED_FROM links...")
    t_links = time.time()
    stats["extracted_from_links"] = create_extracted_from_links(deduped_entities, storage)
    t_links_done = time.time()
    logger.info(f"  ✓ {stats['extracted_from_links']:,} links in {t_links_done - t_links:.1f}s")
    
    # ── Phase 10: Verification ───────────────────────────────────────────
    logger.info("\nPhase 7: Verification...")
    try:
        db_stats = storage.get_statistics()
        logger.info(f"  Neo4j nodes:         {db_stats.get('nodes', 0):,}")
        logger.info(f"  Neo4j entity nodes:  {db_stats.get('entity_nodes', 0):,}")
        logger.info(f"  Neo4j struct nodes:  {db_stats.get('structural_nodes', {})}")
        logger.info(f"  Neo4j relationships: {db_stats.get('relationships', 0):,}")
        
        # Check orphan entities (no relationships AND no EXTRACTED_FROM)
        orphan_count = storage.query(f"""
            MATCH (n:Entity_{WORKSPACE})
            WHERE NOT (n)--()
            RETURN count(n) as count
        """)
        orphan_n = orphan_count[0]['count'] if orphan_count else 0
        stats["orphan_entities_isolated"] = orphan_n
        
        # Check entities with EXTRACTED_FROM but no inter-entity relationships
        no_rel_count = storage.query(f"""
            MATCH (n:Entity_{WORKSPACE})
            WHERE size([(n)-[r]-(m) WHERE m:Entity_{WORKSPACE} | r]) = 0
            RETURN count(n) as count
        """)
        no_rel_n = no_rel_count[0]['count'] if no_rel_count else 0
        stats["entities_no_inter_rel"] = no_rel_n
        
        # Check entities without EXTRACTED_FROM
        no_extracted = storage.query(f"""
            MATCH (n:Entity_{WORKSPACE})
            WHERE NOT (n)-[:EXTRACTED_FROM]->(:DIEU_KHOAN)
            RETURN count(n) as count
        """)
        no_ext_n = no_extracted[0]['count'] if no_extracted else 0
        stats["entities_no_extracted_from"] = no_ext_n
        
        # Check DIEU_KHOAN without any entities
        lonely_dieu = storage.query("""
            MATCH (d:DIEU_KHOAN)
            WHERE NOT ()-[:EXTRACTED_FROM]->(d)
            RETURN count(d) as count
        """)
        lonely_d = lonely_dieu[0]['count'] if lonely_dieu else 0
        stats["dieu_khoan_no_entities"] = lonely_d
        
        if orphan_n > 0:
            logger.warning(f"  ⚠️  {orphan_n:,} isolated entities (no connections at all)")
        else:
            logger.info(f"  ✓ No isolated entities")
        
        if no_rel_n > 0:
            entity_total = db_stats.get('entity_nodes', 1)
            pct = no_rel_n / max(entity_total, 1) * 100
            logger.info(f"  📊 {no_rel_n:,} entities without inter-entity rels ({pct:.1f}%)")
            logger.info(f"     (these still have EXTRACTED_FROM links to DIEU_KHOAN)")
        
        if no_ext_n > 0:
            logger.warning(f"  ⚠️  {no_ext_n:,} entities without EXTRACTED_FROM link")
        else:
            logger.info(f"  ✓ All entities have EXTRACTED_FROM links")
        
        if lonely_d > 0:
            logger.info(f"  📊 {lonely_d:,} DIEU_KHOAN without entities")
    except Exception as e:
        logger.warning(f"  Verification failed: {e}")
    
    # ── Summary ──────────────────────────────────────────────────────────
    t_total = time.time() - t_start
    
    print(f"\n{'='*70}")
    print(f"  ✅ LOADING COMPLETE ({t_total:.1f}s)")
    print(f"{'='*70}")
    print(f"")
    print(f"  Deduplication:")
    print(f"    Entities:      {stats['entities_valid']:,} → {stats['entities_deduped']:,} ({reduction_e:.1f}% reduced)")
    print(f"    Relationships: {stats['relationships_valid']:,} → {stats['relationships_deduped']:,} ({reduction_r:.1f}% reduced)")
    print(f"    Dangling rels: {stats['relationships_dangling']:,} filtered")
    print(f"")
    print(f"  Loaded to Neo4j:")
    print(f"    Entities:           {stats['entities_loaded']:,}")
    print(f"    Relationships:      {stats['relationships_loaded']:,}")
    print(f"    EXTRACTED_FROM:     {stats['extracted_from_links']:,}")
    print(f"    Document structure: {doc_stats.get('laws_created', doc_stats.get('laws_found', 0))} VAN_BAN (new), "
          f"{doc_stats.get('total_chapters', 0)} CHUONG, {doc_stats.get('total_articles', 0)} DIEU_KHOAN")
    if doc_stats.get('laws_skipped', 0) > 0:
        print(f"    Skipped existing:   {doc_stats.get('laws_skipped', 0)} VAN_BAN")
    print(f"")
    if stats.get("orphan_entities_isolated", 0) > 0:
        print(f"  ⚠️  Isolated entities (no connections): {stats['orphan_entities_isolated']:,}")
    if stats.get("entities_no_inter_rel", 0) > 0:
        print(f"  📊 Entities without inter-entity rels:  {stats['entities_no_inter_rel']:,} (have EXTRACTED_FROM)")
    if stats.get("entities_no_extracted_from", 0) > 0:
        print(f"  ⚠️  Entities without EXTRACTED_FROM:    {stats['entities_no_extracted_from']:,}")
    print(f"{'='*70}")
    
    return stats


# ==================== CLI ====================

def main():
    parser = argparse.ArgumentParser(
        description="Step 5: Load entities to Neo4j (with dedup + document structure)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Full load (clear DB first)
  python scripts/step5_load_neo4j.py --input data/batch_outputs/job_parsed.json --clear-db

  # Dry run (dedup stats only)
  python scripts/step5_load_neo4j.py --input data/batch_outputs/job_parsed.json --dry-run

  # Test with first 14 laws (1/3)
  python scripts/step5_load_neo4j.py --input data/batch_outputs/job_parsed.json --limit 14 --clear-db
        """
    )
    
    parser.add_argument(
        "--input", "-i",
        required=True,
        help="Input parsed JSON file (*_parsed.json)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate + dedup stats only, don't write to Neo4j",
    )
    parser.add_argument(
        "--clear-db",
        action="store_true",
        help="Clear all workspace data before loading",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=0,
        help="Only process first N law documents (for testing). 0=ALL",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=5000,
        help="Batch size for Neo4j operations (default: 5000)",
    )
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Verbose logging",
    )
    
    args = parser.parse_args()
    
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)
    
    input_file = Path(args.input)
    if not input_file.exists():
        logger.error(f"File not found: {input_file}")
        sys.exit(1)
    
    # Load storage (None for dry-run)
    storage = None if args.dry_run else load_neo4j_storage()
    
    load_parsed_json(
        input_file=input_file,
        storage=storage,
        dry_run=args.dry_run,
        batch_size=args.batch_size,
        limit_laws=args.limit,
        clear_db=args.clear_db,
    )


if __name__ == "__main__":
    main()
