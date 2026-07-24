"""
Document Inventory Service
==========================
Scan filesystem + Neo4j to build unified document inventory.
Provides document listing, status tracking, duplicate detection, and CRUD operations.
"""

import os
import re
import json
import hashlib
import shutil
import logging
import unicodedata
from pathlib import Path
from datetime import datetime
from typing import Optional, List, Dict, Any, Set, Tuple
from dataclasses import dataclass, field, asdict

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).parent.parent

# Data directories
PDF_DIR = PROJECT_ROOT / "data" / "uploads" / "pdf"
DOCX_DIR = PROJECT_ROOT / "data" / "uploads" / "docx"
METADATA_DIR = PROJECT_ROOT / "data" / "metadata"
PARSED_DIR = PROJECT_ROOT / "data" / "inputs-append"
BATCH_OUTPUT_DIR = PROJECT_ROOT / "data" / "batch_outputs"


# ==================== Data Types ====================

@dataclass
class DocumentInfo:
    """Unified document information across all pipeline stages"""
    id: str
    filename: str
    law_type: str = ""
    law_number: str = ""
    law_name: str = ""
    issuer: str = ""
    issued_date: str = ""
    effective_date: str = ""
    expiry_date: str = ""
    validity_status: str = ""  # Còn hiệu lực | Hết hiệu lực toàn bộ | Hết hiệu lực một phần
    status: str = "uploaded"  # uploaded | metadata_extracted | parsed | extracted | in_graph
    has_pdf: bool = False
    has_metadata: bool = False
    has_parsed_json: bool = False
    has_extraction: bool = False
    in_neo4j: bool = False
    article_count: int = 0
    entity_count: int = 0
    relationship_count: int = 0
    file_size_bytes: int = 0
    created_at: str = ""
    metadata_file: str = ""
    parsed_file: str = ""
    
    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class DuplicateMatch:
    """Represents a duplicate detection match"""
    existing_filename: str
    existing_doc_id: str
    match_type: str  # filename | law_number | law_name
    confidence: float  # 0.0 - 1.0
    details: str = ""
    
    def to_dict(self) -> dict:
        return asdict(self)


# ==================== Helper Functions ====================

def normalize_vietnamese(text: str) -> str:
    """Remove Vietnamese diacritics and normalize for comparison"""
    if not text:
        return ""
    # NFD decomposition separates base chars from combining marks
    nfkd = unicodedata.normalize('NFKD', text)
    # Remove combining marks (category 'M')
    ascii_text = ''.join(c for c in nfkd if not unicodedata.combining(c))
    return ascii_text.lower().strip()


def extract_law_number_from_filename(filename: str) -> str:
    """Extract law number pattern from filename (e.g., '45-2019-QH14' → '45/2019/QH14')"""
    stem = Path(filename).stem
    # Pattern: digits-year-issuer code  
    match = re.search(r'(\d+)[-/](\d{4})[-/]?([A-Za-z0-9-]+)?', stem)
    if match:
        num = match.group(1)
        year = match.group(2)
        code = match.group(3) or ""
        if code:
            return f"{num}/{year}/{code}".replace('-', '/')
        return f"{num}/{year}"
    return ""


def generate_doc_id(filename: str) -> str:
    """Generate deterministic document ID from filename"""
    stem = Path(filename).stem
    match = re.search(r'(\d+[-/]\d{4})', stem)
    if match:
        num = match.group(1).replace('/', '-')
        stem_upper = stem.upper()
        if 'BỘ-LUẬT' in stem_upper or 'BỘ LUẬT' in stem_upper or 'BO-LUAT' in stem_upper:
            prefix = "BL"
        elif 'NGHỊ-ĐỊNH' in stem_upper or 'NGHỊ ĐỊNH' in stem_upper or 'NGHI-DINH' in stem_upper:
            prefix = "ND"
        elif 'THÔNG-TƯ' in stem_upper or 'THÔNG TƯ' in stem_upper or 'THONG-TU' in stem_upper:
            prefix = "TT"
        elif 'NGHỊ-QUYẾT' in stem_upper or 'NGHI-QUYET' in stem_upper:
            prefix = "NQ"
        elif 'QUYẾT-ĐỊNH' in stem_upper or 'QUYET-DINH' in stem_upper:
            prefix = "QD"
        elif 'LUẬT' in stem_upper or 'LUAT' in stem_upper:
            prefix = "L"
        elif 'VBHN' in stem_upper or 'VĂN-BẢN-HỢP-NHẤT' in stem_upper:
            prefix = "VBHN"
        else:
            prefix = "DOC"
        return f"{prefix}-{num}"
    
    # VBHN pattern
    vbhn_match = re.search(r'(\d+)[/-]?VBHN', stem)
    if vbhn_match:
        return f"VBHN-{vbhn_match.group(1)}"
    
    # Fallback: hash-based
    safe_stem = stem.replace(' ', '-')[:50]
    return f"DOC-{safe_stem}"


# ==================== Document Inventory Service ====================

class DocumentInventoryService:
    """
    Scans filesystem and Neo4j to build a unified document inventory.
    Provides document listing, filtering, upload, delete, and duplicate detection.
    """
    
    def __init__(self):
        # Ensure directories exist
        PDF_DIR.mkdir(parents=True, exist_ok=True)
        METADATA_DIR.mkdir(parents=True, exist_ok=True)
        PARSED_DIR.mkdir(parents=True, exist_ok=True)
        BATCH_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        
        # Cache
        self._neo4j_docs: Optional[Dict[str, dict]] = None
        self._batch_law_names: Optional[Set[str]] = None
        self._scan_cache: Optional[List] = None
        self._scan_cache_time: float = 0
        self._scan_cache_ttl: float = 30  # seconds
    
    # ==================== Core Scanning ====================
    
    def invalidate_cache(self):
        """Invalidate scan cache (call after upload/delete)"""
        self._scan_cache = None
        self._scan_cache_time = 0
    
    def scan_all(self) -> List[DocumentInfo]:
        """
        Scan all data sources and build unified document list.
        Cross-references PDF files, metadata, parsed JSON, batch outputs, and Neo4j.
        Results are cached for 30s to avoid repeated slow scans.
        """
        import time
        now = time.time()
        if self._scan_cache is not None and (now - self._scan_cache_time) < self._scan_cache_ttl:
            return self._scan_cache
        
        documents: Dict[str, DocumentInfo] = {}
        
        # 1. Scan PDFs
        self._scan_pdfs(documents)
        
        # 2. Enrich with metadata
        self._scan_metadata(documents)
        
        # 3. Check parsed JSON
        self._scan_parsed(documents)
        
        # 4. Check batch outputs  
        self._scan_batch_outputs(documents)
        
        # 5. Check Neo4j
        self._scan_neo4j(documents)
        
        # 6. Compute final status for each doc
        for doc in documents.values():
            doc.status = self._compute_status(doc)
        
        result = list(documents.values())
        result.sort(key=lambda d: (d.law_type, d.law_number or d.filename))
        self._scan_cache = result
        self._scan_cache_time = now
        return result

    def _scan_pdfs(self, documents: Dict[str, DocumentInfo]):
        """Scan PDF directory"""
        if not PDF_DIR.exists():
            return
        for pdf_file in PDF_DIR.iterdir():
            if pdf_file.suffix.lower() != '.pdf':
                continue
            doc_id = generate_doc_id(pdf_file.name)
            stat = pdf_file.stat()
            documents[doc_id] = DocumentInfo(
                id=doc_id,
                filename=pdf_file.name,
                has_pdf=True,
                file_size_bytes=stat.st_size,
                created_at=datetime.fromtimestamp(stat.st_mtime).isoformat(),
            )
    
    def _scan_metadata(self, documents: Dict[str, DocumentInfo]):
        """Scan metadata directory and enrich documents"""
        if not METADATA_DIR.exists():
            return
        for meta_file in METADATA_DIR.iterdir():
            if not meta_file.name.endswith('.meta.json'):
                continue
            try:
                with open(meta_file, 'r', encoding='utf-8') as f:
                    meta = json.load(f)
                
                source_file = meta.get('source_file', '')
                metadata = meta.get('metadata', {})
                
                # Find matching document by source_file
                doc_id = generate_doc_id(source_file) if source_file else generate_doc_id(meta_file.stem.replace('.meta', ''))
                
                if doc_id in documents:
                    doc = documents[doc_id]
                else:
                    # Metadata exists but no PDF (might have been processed from elsewhere)
                    doc = DocumentInfo(id=doc_id, filename=source_file or meta_file.stem)
                    documents[doc_id] = doc
                
                doc.has_metadata = True
                doc.metadata_file = meta_file.name
                doc.law_type = metadata.get('law_type', '')
                doc.law_number = metadata.get('law_number', '')
                doc.law_name = metadata.get('law_name', '')
                doc.issuer = metadata.get('issuer', '')
                doc.issued_date = metadata.get('issued_date', '')
                doc.effective_date = metadata.get('effective_date', '')
                doc.expiry_date = metadata.get('expiry_date', '')
                doc.validity_status = metadata.get('validity_status', '')
                
            except (json.JSONDecodeError, Exception) as e:
                logger.warning(f"Failed to read metadata {meta_file.name}: {e}")
    
    def _scan_parsed(self, documents: Dict[str, DocumentInfo]):
        """Scan parsed JSON directory"""
        if not PARSED_DIR.exists():
            return
        for json_file in PARSED_DIR.iterdir():
            if json_file.suffix != '.json' or json_file.name.startswith('_'):
                continue
            try:
                # Read only header for performance
                with open(json_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                
                law_meta = data.get('law_metadata', {})
                law_name = law_meta.get('law_name', '')
                law_number = law_meta.get('law_number', '')
                
                doc_id = generate_doc_id(json_file.name)
                
                if doc_id in documents:
                    doc = documents[doc_id]
                else:
                    doc = DocumentInfo(id=doc_id, filename=json_file.stem + '.pdf')
                    documents[doc_id] = doc
                
                doc.has_parsed_json = True
                doc.parsed_file = json_file.name
                
                # Count articles
                chapters = data.get('chapters', [])
                article_count = sum(len(ch.get('articles', [])) for ch in chapters)
                doc.article_count = article_count
                
                # Fillmetadata from JSON if not already set
                if not doc.law_name and law_name:
                    doc.law_name = law_name
                if not doc.law_number and law_number:
                    doc.law_number = law_number
                if not doc.law_type and law_meta.get('law_type'):
                    doc.law_type = law_meta.get('law_type', '')
                if not doc.issuer and law_meta.get('issuer'):
                    doc.issuer = law_meta.get('issuer', '')
                    
            except (json.JSONDecodeError, Exception) as e:
                logger.warning(f"Failed to read parsed JSON {json_file.name}: {e}")
    
    def _scan_batch_outputs(self, documents: Dict[str, DocumentInfo]):
        """Scan batch outputs and match documents by law_name.
        Uses both exact match and substring match to handle naming differences
        between metadata (short names) and batch outputs (full titles).
        """
        if not BATCH_OUTPUT_DIR.exists():
            return
        
        # Build set of law_names that have been extracted
        extracted_law_names: Dict[str, Dict[str, int]] = {}  # law_name -> {entities, relationships}
        
        for parsed_file in BATCH_OUTPUT_DIR.iterdir():
            if not parsed_file.name.endswith('_parsed.json'):
                continue
            try:
                with open(parsed_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                
                for result in data.get('results', []):
                    source = result.get('source', {})
                    law_name = source.get('law_name', '')
                    if law_name:
                        if law_name not in extracted_law_names:
                            extracted_law_names[law_name] = {'entities': 0, 'relationships': 0}
                        extracted_law_names[law_name]['entities'] += len(result.get('entities', []))
                        extracted_law_names[law_name]['relationships'] += len(result.get('relationships', []))
                        
            except Exception as e:
                logger.warning(f"Failed to read batch output {parsed_file.name}: {e}")
        
        # Build lowercase index for substring matching
        extracted_lower: Dict[str, str] = {}  # lowercase -> original name
        for name in extracted_law_names:
            extracted_lower[name.lower()] = name
        
        # Match with documents
        for doc in documents.values():
            if not doc.law_name or doc.has_extraction:
                continue
            
            doc_name = doc.law_name.strip()
            
            # Strategy 1: Exact match
            if doc_name in extracted_law_names:
                doc.has_extraction = True
                stats = extracted_law_names[doc_name]
                doc.entity_count = stats['entities']
                doc.relationship_count = stats['relationships']
                continue
            
            # Strategy 2: Substring match (metadata has short names, batch has full titles)
            doc_name_lower = doc_name.lower()
            if len(doc_name_lower) >= 5:
                for ext_lower, ext_original in extracted_lower.items():
                    if doc_name_lower in ext_lower or ext_lower in doc_name_lower:
                        doc.has_extraction = True
                        stats = extracted_law_names[ext_original]
                        doc.entity_count = stats['entities']
                        doc.relationship_count = stats['relationships']
                        break
    
    def _scan_neo4j(self, documents: Dict[str, DocumentInfo]):
        """Check which documents exist in Neo4j.
        
        Matching strategy:
        1. Exact law_number match (all 649 VAN_BAN_GOC in Neo4j have law_number)
        2. Exact name match as fallback
        
        We deliberately use strict matching to avoid false positives.
        """
        neo4j_data = self._get_neo4j_documents()
        
        # Build lookup indices
        neo4j_by_number: Set[str] = set()  # law_numbers in Neo4j
        neo4j_by_name: Set[str] = set()  # exact names in Neo4j (lowercase)
        
        for neo_name, neo_info in neo4j_data.items():
            num = (neo_info.get('law_number') or '').strip()
            if num:
                neo4j_by_number.add(num)
            if neo_name:
                neo4j_by_name.add(neo_name.strip().lower())
        
        for doc in documents.values():
            if doc.in_neo4j:
                continue
            
            # Strategy 1: Exact law_number match (primary)
            if doc.law_number:
                doc_num = doc.law_number.strip()
                if doc_num in neo4j_by_number:
                    doc.in_neo4j = True
                    continue
            
            # Strategy 2: Exact name match (fallback)
            if doc.law_name:
                doc_name_lower = doc.law_name.strip().lower()
                if doc_name_lower in neo4j_by_name:
                    doc.in_neo4j = True
    
    def _get_neo4j_documents(self) -> Dict[str, dict]:
        """Get VAN_BAN_GOC documents from Neo4j"""
        if self._neo4j_docs is not None:
            return self._neo4j_docs
        
        self._neo4j_docs = {}
        try:
            from storage.neo4j_storage import Neo4jStorage, Neo4jConfig
            from dotenv import load_dotenv
            load_dotenv()
            
            config = Neo4jConfig.from_env()
            # Override workspace to match step5 pipeline (which uses 'legal_vn')
            config.workspace = "legal_vn"
            storage = Neo4jStorage(config)
            
            if storage.enabled:
                results = storage.query("""
                    MATCH (vb:VAN_BAN_GOC)
                    RETURN vb.name as name, vb.law_number as law_number, 
                           vb.law_type as law_type, vb.id as id
                """)
                for r in results:
                    name = r.get('name', '')
                    self._neo4j_docs[name] = {
                        'id': r.get('id', ''),
                        'law_number': r.get('law_number', ''),
                        'law_type': r.get('law_type', ''),
                    }
                storage.close()
        except Exception as e:
            logger.warning(f"Failed to query Neo4j for documents: {e}")
        
        return self._neo4j_docs
    
    def _compute_status(self, doc: DocumentInfo) -> str:
        """Compute pipeline status from flags"""
        if doc.in_neo4j:
            return "in_graph"
        if doc.has_extraction:
            return "extracted"
        if doc.has_parsed_json:
            return "parsed"
        if doc.has_metadata:
            return "metadata_extracted"
        return "uploaded"
    
    # ==================== Filtering & Querying ====================
    
    def get_documents(
        self,
        issuer: Optional[str] = None,
        law_type: Optional[str] = None,
        status: Optional[str] = None,
        search: Optional[str] = None,
        sort_by: str = "law_type",
        page: int = 1,
        limit: int = 50,
    ) -> Dict[str, Any]:
        """Get filtered, paginated document list"""
        all_docs = self.scan_all()
        
        # Apply filters
        filtered = all_docs
        
        if issuer:
            filtered = [d for d in filtered if d.issuer and issuer.lower() in d.issuer.lower()]
        
        if law_type:
            filtered = [d for d in filtered if d.law_type and law_type.lower() == d.law_type.lower()]
        
        if status:
            filtered = [d for d in filtered if d.status == status]
        
        if search:
            search_lower = search.lower()
            search_normalized = normalize_vietnamese(search)
            filtered = [
                d for d in filtered
                if search_lower in (d.law_name or '').lower()
                or search_lower in (d.law_number or '').lower()
                or search_lower in (d.filename or '').lower()
                or search_normalized in normalize_vietnamese(d.law_name or '')
            ]
        
        # Sort
        sort_funcs = {
            "law_type": lambda d: (d.law_type or 'zzz', d.law_number or d.filename),
            "law_number": lambda d: (d.law_number or 'zzz', d.law_name or ''),
            "law_name": lambda d: (d.law_name or 'zzz'),
            "status": lambda d: (
                ['uploaded', 'metadata_extracted', 'parsed', 'extracted', 'in_graph'].index(d.status)
                if d.status in ['uploaded', 'metadata_extracted', 'parsed', 'extracted', 'in_graph'] else 99,
                d.law_name or ''
            ),
            "issued_date": lambda d: (d.issued_date or '9999', d.law_name or ''),
            "effective_date": lambda d: (d.effective_date or '9999', d.law_name or ''),
        }
        sort_fn = sort_funcs.get(sort_by, sort_funcs["law_type"])
        filtered.sort(key=sort_fn)
        
        # Pagination
        total = len(filtered)
        start = (page - 1) * limit
        end = start + limit
        page_docs = filtered[start:end]
        
        return {
            "documents": [d.to_dict() for d in page_docs],
            "total": total,
            "page": page,
            "limit": limit,
            "total_pages": (total + limit - 1) // limit,
        }
    
    def get_document(self, doc_id: str) -> Optional[DocumentInfo]:
        """Get a single document by ID"""
        all_docs = self.scan_all()
        for doc in all_docs:
            if doc.id == doc_id:
                return doc
        return None
    
    def get_stats(self) -> Dict[str, Any]:
        """Get aggregate statistics"""
        all_docs = self.scan_all()
        
        status_counts = {}
        type_counts = {}
        issuer_counts = {}
        
        # Track unique law_names to avoid double-counting entities/relationships
        seen_law_names: Set[str] = set()
        unique_entity_count = 0
        unique_rel_count = 0
        
        for doc in all_docs:
            status_counts[doc.status] = status_counts.get(doc.status, 0) + 1
            if doc.law_type:
                type_counts[doc.law_type] = type_counts.get(doc.law_type, 0) + 1
            if doc.issuer:
                issuer_counts[doc.issuer] = issuer_counts.get(doc.issuer, 0) + 1
            
            # Only count entities/relationships once per unique law_name
            if doc.law_name and doc.law_name not in seen_law_names:
                seen_law_names.add(doc.law_name)
                unique_entity_count += doc.entity_count
                unique_rel_count += doc.relationship_count
        
        return {
            "total": len(all_docs),
            "by_status": status_counts,
            "by_type": type_counts,
            "by_issuer": issuer_counts,
            "total_articles": sum(d.article_count for d in all_docs),
            "total_entities": unique_entity_count,
            "total_relationships": unique_rel_count,
        }
    
    def get_filter_options(self) -> Dict[str, List[str]]:
        """Get available filter options"""
        all_docs = self.scan_all()
        
        types = sorted(set(d.law_type for d in all_docs if d.law_type))
        issuers = sorted(set(d.issuer for d in all_docs if d.issuer))
        
        return {
            "law_types": types,
            "issuers": issuers,
            "statuses": ["uploaded", "metadata_extracted", "parsed", "extracted", "in_graph"],
        }
    
    # ==================== Duplicate Detection ====================
    
    def check_duplicates(self, filename: str, file_content: Optional[bytes] = None) -> List[DuplicateMatch]:
        """
        Check for duplicate documents using 3-tier detection:
        1. Exact filename match
        2. Law number match (from filename pattern)
        3. Fuzzy law_name match (via normalized comparison)
        """
        matches: List[DuplicateMatch] = []
        all_docs = self.scan_all()
        
        # Tier 1: Exact filename
        for doc in all_docs:
            if doc.filename.lower() == filename.lower():
                matches.append(DuplicateMatch(
                    existing_filename=doc.filename,
                    existing_doc_id=doc.id,
                    match_type="filename",
                    confidence=1.0,
                    details=f"File trùng tên: {doc.filename}"
                ))
                return matches  # Exact match, no need to check further
        
        # Tier 2: Law number match
        new_law_number = extract_law_number_from_filename(filename)
        if new_law_number:
            for doc in all_docs:
                existing_number = doc.law_number or extract_law_number_from_filename(doc.filename)
                if existing_number and self._normalize_law_number(new_law_number) == self._normalize_law_number(existing_number):
                    matches.append(DuplicateMatch(
                        existing_filename=doc.filename,
                        existing_doc_id=doc.id,
                        match_type="law_number",
                        confidence=0.95,
                        details=f"Số hiệu trùng: {existing_number} (file: {doc.filename})"
                    ))
        
        # Tier 3: Fuzzy name match via doc_id
        new_doc_id = generate_doc_id(filename)
        for doc in all_docs:
            if doc.id == new_doc_id and doc.filename.lower() != filename.lower():
                matches.append(DuplicateMatch(
                    existing_filename=doc.filename,
                    existing_doc_id=doc.id,
                    match_type="doc_id",
                    confidence=0.85,
                    details=f"Document ID trùng: {new_doc_id} (file: {doc.filename})"
                ))
        
        # Deduplicate matches by doc_id
        seen = set()
        unique_matches = []
        for m in matches:
            if m.existing_doc_id not in seen:
                seen.add(m.existing_doc_id)
                unique_matches.append(m)
        
        return unique_matches
    
    def _normalize_law_number(self, number: str) -> str:
        """Normalize law number for comparison"""
        return re.sub(r'[-/\\]', '/', number.strip().upper())
    
    # ==================== CRUD Operations ====================
    
    def upload_pdf(self, filename: str, content: bytes, force: bool = False) -> Dict[str, Any]:
        """
        Upload a PDF file. Check for duplicates first.
        
        Returns:
            {"success": True, "doc_id": "...", "filename": "..."} on success
            {"success": False, "duplicates": [...]} if duplicates found and force=False
        """
        # Check duplicates
        if not force:
            duplicates = self.check_duplicates(filename)
            if duplicates:
                return {
                    "success": False,
                    "reason": "duplicate",
                    "duplicates": [d.to_dict() for d in duplicates],
                }
        
        # Save file
        target_path = PDF_DIR / filename
        
        # If file exists and force, add suffix
        if target_path.exists() and not force:
            return {
                "success": False,
                "reason": "file_exists",
                "message": f"File {filename} already exists",
            }
        
        with open(target_path, 'wb') as f:
            f.write(content)
        
        doc_id = generate_doc_id(filename)
        
        # Clear cache
        self._neo4j_docs = None
        self._batch_law_names = None
        
        logger.info(f"📄 Uploaded PDF: {filename} (id: {doc_id}, size: {len(content)} bytes)")
        
        return {
            "success": True,
            "doc_id": doc_id,
            "filename": filename,
            "size_bytes": len(content),
        }
    
    def delete_document(self, doc_id: str) -> Dict[str, Any]:
        """
        Delete a document and all its associated files (PDF, metadata, parsed JSON).
        Does NOT delete from Neo4j (that requires separate graph operations).
        """
        doc = self.get_document(doc_id)
        if not doc:
            return {"success": False, "message": f"Document {doc_id} not found"}
        
        deleted_files = []
        
        # Delete PDF
        if doc.has_pdf:
            pdf_path = PDF_DIR / doc.filename
            if pdf_path.exists():
                pdf_path.unlink()
                deleted_files.append(f"PDF: {doc.filename}")
        
        # Delete metadata
        if doc.has_metadata and doc.metadata_file:
            meta_path = METADATA_DIR / doc.metadata_file
            if meta_path.exists():
                meta_path.unlink()
                deleted_files.append(f"Metadata: {doc.metadata_file}")
        
        # Delete parsed JSON
        if doc.has_parsed_json and doc.parsed_file:
            parsed_path = PARSED_DIR / doc.parsed_file
            if parsed_path.exists():
                parsed_path.unlink()
                deleted_files.append(f"Parsed: {doc.parsed_file}")
        
        # Clear cache
        self._neo4j_docs = None
        self._batch_law_names = None
        
        logger.info(f"🗑️ Deleted document {doc_id}: {deleted_files}")
        
        return {
            "success": True,
            "doc_id": doc_id,
            "deleted_files": deleted_files,
            "warning": "Dữ liệu trong Neo4j graph chưa bị xóa" if doc.in_neo4j else None,
        }
    
    def update_document_metadata(self, doc_id: str, updates: Dict[str, str]) -> Dict[str, Any]:
        """
        Update document metadata (issuer, dates, etc.).
        Writes back to .meta.json file.
        """
        doc = self.get_document(doc_id)
        if not doc:
            return {"success": False, "message": f"Document {doc_id} not found"}
        
        if not doc.has_metadata or not doc.metadata_file:
            return {"success": False, "message": "Document has no metadata file to update"}
        
        meta_path = METADATA_DIR / doc.metadata_file
        if not meta_path.exists():
            return {"success": False, "message": f"Metadata file not found: {doc.metadata_file}"}
        
        try:
            with open(meta_path, 'r', encoding='utf-8') as f:
                meta = json.load(f)
            
            # Update allowed fields
            allowed_fields = {'issuer', 'issued_date', 'effective_date', 'expiry_date', 'law_name', 'law_type', 'law_number'}
            metadata = meta.get('metadata', {})
            changed = []
            for key, value in updates.items():
                if key in allowed_fields:
                    old_val = metadata.get(key, '')
                    metadata[key] = value
                    if old_val != value:
                        changed.append(f"{key}: '{old_val}' → '{value}'")
            
            meta['metadata'] = metadata
            meta['last_updated'] = datetime.now().isoformat()
            
            with open(meta_path, 'w', encoding='utf-8') as f:
                json.dump(meta, f, ensure_ascii=False, indent=2)
            
            # Clear cache
            self._neo4j_docs = None
            
            logger.info(f"📝 Updated metadata for {doc_id}: {changed}")
            
            return {
                "success": True,
                "doc_id": doc_id,
                "changes": changed,
            }
            
        except Exception as e:
            logger.error(f"Failed to update metadata for {doc_id}: {e}")
            return {"success": False, "message": str(e)}


# ==================== Singleton ====================

_service_instance: Optional[DocumentInventoryService] = None

def get_document_service() -> DocumentInventoryService:
    """Get or create singleton instance"""
    global _service_instance
    if _service_instance is None:
        _service_instance = DocumentInventoryService()
    return _service_instance
