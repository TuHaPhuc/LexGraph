"""
Document Registry - Deduplication & Processing Tracker
======================================================
Track all processed documents to avoid re-processing.

Features:
- Content hash-based change detection
- 3-phase pipeline tracking: PARSED → EXTRACTED → GRAPHED
- Per-document JSON storage with quick-lookup index
- Can check both local files AND existing JSON outputs

Storage structure:
    data/registry/
    ├── index.json              # Quick lookup: doc_id → file_path
    ├── ND/                     # By document type prefix
    │   ├── ND-145-2020.json
    │   └── ND-123-2024.json
    ├── L/
    │   └── L-01-2023.json
    └── TT/
        └── TT-09-2020.json

Usage:
    from core.document_registry import DocumentRegistry, ProcessingPhase
    
    registry = DocumentRegistry()
    
    # Check if file needs processing
    if registry.needs_processing("data/inputs/law.json", ProcessingPhase.EXTRACTED):
        # Process the file...
        registry.register_parsed(source_path, parsed_path, document_data)
        registry.register_extracted(doc_id, extracted_path, entity_count, rel_count)
"""

import json
import hashlib
import re
import logging
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional, Any, Iterator
from dataclasses import dataclass
from enum import Enum

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).parent.parent.absolute()


# ==================== Enums ====================

class ProcessingPhase(str, Enum):
    """Pipeline processing phases"""
    PARSED = "PARSED"           # DOCX/raw → JSON structure
    EXTRACTED = "EXTRACTED"     # JSON → Entities via batch
    GRAPHED = "GRAPHED"         # Entities → Neo4j graph


# ==================== Data Classes ====================

@dataclass
class RegistryEntry:
    """Registry entry for a single document"""
    # Core identification
    document_id: str
    document_type: str          # Luật, Nghị định, Thông tư, etc.
    
    # File paths
    source_path: str            # Original DOCX/PDF path
    parsed_path: Optional[str] = None   # JSON output path
    extracted_path: Optional[str] = None  # Batch output path
    
    # Metadata
    title: str = ""
    law_number: str = ""
    issuer: str = ""
    issued_date: str = ""
    effective_date: str = ""
    expiry_date: str = ""
    
    # Processing status
    processed_phases: Optional[List[str]] = None
    last_processed: Optional[str] = None
    
    # Stats
    chapter_count: int = 0
    article_count: int = 0
    entity_count: int = 0
    relationship_count: int = 0
    total_tokens: int = 0
    processing_cost: float = 0.0
    
    # Content hash for change detection
    content_hash: Optional[str] = None
    
    def __post_init__(self):
        if self.processed_phases is None:
            self.processed_phases = []
    
    def has_phase(self, phase: ProcessingPhase) -> bool:
        """Check if phase completed"""
        return phase.value in self.processed_phases
    
    def add_phase(self, phase: ProcessingPhase):
        """Mark phase as completed"""
        if phase.value not in self.processed_phases:
            self.processed_phases.append(phase.value)
        self.last_processed = datetime.now().isoformat()
    
    def to_dict(self) -> Dict:
        return {
            "document_id": self.document_id,
            "document_type": self.document_type,
            "source_path": self.source_path,
            "parsed_path": self.parsed_path,
            "extracted_path": self.extracted_path,
            "title": self.title,
            "law_number": self.law_number,
            "issuer": self.issuer,
            "issued_date": self.issued_date,
            "effective_date": self.effective_date,
            "expiry_date": self.expiry_date,
            "processed_phases": self.processed_phases,
            "last_processed": self.last_processed,
            "chapter_count": self.chapter_count,
            "article_count": self.article_count,
            "entity_count": self.entity_count,
            "relationship_count": self.relationship_count,
            "total_tokens": self.total_tokens,
            "processing_cost": self.processing_cost,
            "content_hash": self.content_hash,
        }
    
    @classmethod
    def from_dict(cls, data: Dict) -> "RegistryEntry":
        return cls(
            document_id=data["document_id"],
            document_type=data.get("document_type", ""),
            source_path=data.get("source_path", ""),
            parsed_path=data.get("parsed_path"),
            extracted_path=data.get("extracted_path"),
            title=data.get("title", ""),
            law_number=data.get("law_number", ""),
            issuer=data.get("issuer", ""),
            issued_date=data.get("issued_date", ""),
            effective_date=data.get("effective_date", ""),
            expiry_date=data.get("expiry_date", ""),
            processed_phases=data.get("processed_phases", []),
            last_processed=data.get("last_processed"),
            chapter_count=data.get("chapter_count", 0),
            article_count=data.get("article_count", 0),
            entity_count=data.get("entity_count", 0),
            relationship_count=data.get("relationship_count", 0),
            total_tokens=data.get("total_tokens", 0),
            processing_cost=data.get("processing_cost", 0.0),
            content_hash=data.get("content_hash"),
        )


# ==================== Document Registry ====================

class DocumentRegistry:
    """
    Registry for tracking document processing status.
    
    Supports:
    - Content-hash change detection (not just mtime)
    - 3-phase pipeline tracking
    - Cross-checking with existing JSON/batch outputs
    """
    
    def __init__(self, registry_path: Optional[Path] = None):
        """
        Initialize registry.
        
        Args:
            registry_path: Directory for registry files (default: data/registry/)
        """
        self.registry_path = registry_path or (PROJECT_ROOT / "data" / "registry")
        self.registry_path.mkdir(parents=True, exist_ok=True)
        
        self.index_path = self.registry_path / "index.json"
        
        # In-memory index: document_id → relative file path
        self._index: Dict[str, str] = {}
        self._load_index()
    
    # ==================== Index Management ====================
    
    def _load_index(self):
        """Load index from file"""
        if self.index_path.exists():
            try:
                with open(self.index_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    self._index = data.get("documents", {})
            except (json.JSONDecodeError, Exception) as e:
                logger.warning(f"Failed to load index, rebuilding: {e}")
                self._index = {}
                self._rebuild_index()
    
    def _save_index(self):
        """Save index to file"""
        with open(self.index_path, 'w', encoding='utf-8') as f:
            json.dump({
                "last_updated": datetime.now().isoformat(),
                "total_documents": len(self._index),
                "documents": self._index,
            }, f, ensure_ascii=False, indent=2)
    
    def _rebuild_index(self):
        """Rebuild index from registry files"""
        self._index = {}
        
        for type_dir in self.registry_path.iterdir():
            if type_dir.is_dir() and type_dir.name != "__pycache__":
                for entry_file in type_dir.glob("*.json"):
                    try:
                        with open(entry_file, 'r', encoding='utf-8') as f:
                            data = json.load(f)
                            doc_id = data.get("document_id")
                            if doc_id:
                                self._index[doc_id] = str(entry_file.relative_to(self.registry_path))
                    except Exception:
                        continue
        
        self._save_index()
        logger.info(f"Rebuilt index: {len(self._index)} documents")
    
    def _get_entry_path(self, entry: RegistryEntry) -> Path:
        """Get storage path for entry"""
        # Use type prefix for folder (ND, L, TT, etc.)
        type_prefix = self._get_type_prefix(entry.document_type)
        type_dir = self.registry_path / type_prefix
        type_dir.mkdir(parents=True, exist_ok=True)
        
        # Sanitize filename
        safe_id = entry.document_id.replace('/', '-').replace('\\', '-')
        return type_dir / f"{safe_id}.json"
    
    @staticmethod
    def _get_type_prefix(document_type: str) -> str:
        """Get folder prefix from document type"""
        type_map = {
            "Luật": "L",
            "Bộ luật": "BL",
            "Nghị định": "ND",
            "Thông tư": "TT",
            "Văn bản hợp nhất": "VBHN",
        }
        return type_map.get(document_type, "OTHER")
    
    @staticmethod
    def compute_content_hash(content: str) -> str:
        """Compute MD5 hash for change detection"""
        return hashlib.md5(content.encode('utf-8')).hexdigest()
    
    # ==================== CRUD Operations ====================
    
    def get(self, document_id: str) -> Optional[RegistryEntry]:
        """Get registry entry by document ID"""
        if document_id not in self._index:
            return None
        
        entry_path = self.registry_path / self._index[document_id]
        if not entry_path.exists():
            del self._index[document_id]
            self._save_index()
            return None
        
        try:
            with open(entry_path, 'r', encoding='utf-8') as f:
                return RegistryEntry.from_dict(json.load(f))
        except Exception:
            return None
    
    def save(self, entry: RegistryEntry) -> Path:
        """Save registry entry"""
        entry_path = self._get_entry_path(entry)
        
        with open(entry_path, 'w', encoding='utf-8') as f:
            json.dump(entry.to_dict(), f, ensure_ascii=False, indent=2)
        
        self._index[entry.document_id] = str(entry_path.relative_to(self.registry_path))
        self._save_index()
        
        return entry_path
    
    def delete(self, document_id: str) -> bool:
        """Delete registry entry"""
        if document_id not in self._index:
            return False
        
        entry_path = self.registry_path / self._index[document_id]
        if entry_path.exists():
            entry_path.unlink()
        
        del self._index[document_id]
        self._save_index()
        return True
    
    def exists(self, document_id: str) -> bool:
        """Check if document exists in registry"""
        return document_id in self._index
    
    # ==================== Dedup Checks ====================
    
    def needs_processing(
        self,
        source_path: Path,
        phase: ProcessingPhase,
        content: Optional[str] = None,
    ) -> bool:
        """
        Check if a source file needs processing.
        
        Checks:
        1. Is document in registry at all?
        2. Has the specified phase been completed?
        3. Has content changed since last processing? (content hash)
        
        Args:
            source_path: Path to source file (DOCX or JSON)
            phase: Processing phase to check
            content: Optional content string for hash comparison
            
        Returns:
            True if processing is needed
        """
        doc_id = self.generate_doc_id(source_path)
        
        entry = self.get(doc_id)
        if entry is None:
            logger.debug(f"  [DEDUP] {doc_id}: NOT in registry → needs processing")
            return True
        
        if not entry.has_phase(phase):
            logger.debug(f"  [DEDUP] {doc_id}: phase {phase.value} not completed → needs processing")
            return True
        
        # Content hash check
        if content and entry.content_hash:
            new_hash = self.compute_content_hash(content)
            if new_hash != entry.content_hash:
                logger.info(f"  [DEDUP] {doc_id}: content changed → needs re-processing")
                return True
        
        logger.debug(f"  [DEDUP] {doc_id}: up-to-date, skipping")
        return False
    
    def check_existing_outputs(
        self,
        json_dir: Path = None,
        batch_output_dir: Path = None,
    ) -> Dict[str, Any]:
        """
        Cross-check registry with actual output files.
        
        Useful for detecting orphaned files or missing registry entries.
        
        Args:
            json_dir: Directory with parsed JSON outputs (data/inputs, data/inputs-append)
            batch_output_dir: Directory with batch extraction outputs (data/batch_outputs)
            
        Returns:
            Report dict with orphans, missing entries, etc.
        """
        report = {
            "json_files_total": 0,
            "json_files_in_registry": 0,
            "json_files_orphaned": [],
            "batch_files_total": 0,
            "registry_entries_missing_json": [],
        }
        
        # Check JSON outputs
        if json_dir:
            json_dir = Path(json_dir)
            if json_dir.exists():
                json_files = list(json_dir.glob("*.json"))
                report["json_files_total"] = len(json_files)
                
                for jf in json_files:
                    if jf.name.startswith('_'):
                        continue
                    doc_id = self.generate_doc_id(jf)
                    if self.exists(doc_id):
                        report["json_files_in_registry"] += 1
                    else:
                        report["json_files_orphaned"].append(str(jf.name))
        
        # Check batch outputs
        if batch_output_dir:
            batch_dir = Path(batch_output_dir)
            if batch_dir.exists():
                report["batch_files_total"] = len(list(batch_dir.glob("*.jsonl")))
        
        # Check registry entries with missing JSON
        for doc_id in self._index:
            entry = self.get(doc_id)
            if entry and entry.parsed_path:
                if not Path(entry.parsed_path).exists():
                    report["registry_entries_missing_json"].append(doc_id)
        
        return report
    
    # ==================== Registration Methods ====================
    
    def register_parsed(
        self,
        source_path: Path,
        parsed_path: Path,
        document: Dict[str, Any],
    ) -> RegistryEntry:
        """
        Register a parsed document (Phase 1: DOCX → JSON).
        
        Args:
            source_path: Original DOCX/PDF file
            parsed_path: Output JSON path
            document: Parsed document content
            
        Returns:
            Created/updated RegistryEntry
        """
        doc_id = self.generate_doc_id(source_path)
        
        # Extract metadata from document
        metadata = document.get("law_metadata", document.get("metadata", {}))
        law_type = metadata.get("law_type", "")
        law_number = metadata.get("law_number", "")
        law_name = metadata.get("law_name", "")
        issuer = metadata.get("issuer", "")
        
        # Count structure
        chapters = document.get("chapters", [])
        article_count = sum(
            len(ch.get("articles", [])) for ch in chapters
        )
        
        # Check existing
        existing = self.get(doc_id)
        if existing:
            entry = existing
            entry.parsed_path = str(parsed_path)
            entry.add_phase(ProcessingPhase.PARSED)
        else:
            entry = RegistryEntry(
                document_id=doc_id,
                document_type=law_type,
                source_path=str(source_path),
                parsed_path=str(parsed_path),
                title=law_name,
                law_number=law_number,
                issuer=issuer,
                processed_phases=[ProcessingPhase.PARSED.value],
                last_processed=datetime.now().isoformat(),
            )
        
        entry.chapter_count = len(chapters)
        entry.article_count = article_count
        
        # Compute content hash
        content_str = json.dumps(document, ensure_ascii=False)
        entry.content_hash = self.compute_content_hash(content_str)
        
        self.save(entry)
        logger.info(f"Registered PARSED: {doc_id} ({article_count} articles)")
        return entry
    
    def register_extracted(
        self,
        document_id: str,
        extracted_path: Path,
        entity_count: int,
        relationship_count: int,
        tokens_used: int = 0,
        cost: float = 0.0,
    ) -> Optional[RegistryEntry]:
        """
        Register extraction results (Phase 2: JSON → Entities via batch).
        
        Args:
            document_id: Document ID
            extracted_path: Path to extraction output
            entity_count: Entities extracted
            relationship_count: Relationships extracted
            tokens_used: Total tokens consumed
            cost: Processing cost in USD
        """
        entry = self.get(document_id)
        if entry is None:
            logger.warning(f"Cannot register extraction: {document_id} not found")
            return None
        
        entry.extracted_path = str(extracted_path)
        entry.entity_count = entity_count
        entry.relationship_count = relationship_count
        entry.total_tokens = tokens_used
        entry.processing_cost = cost
        entry.add_phase(ProcessingPhase.EXTRACTED)
        
        self.save(entry)
        logger.info(f"Registered EXTRACTED: {document_id} ({entity_count} entities)")
        return entry
    
    def register_graphed(self, document_id: str) -> Optional[RegistryEntry]:
        """
        Mark document as loaded into Neo4j graph (Phase 3).
        """
        entry = self.get(document_id)
        if entry is None:
            logger.warning(f"Cannot register graph: {document_id} not found")
            return None
        
        entry.add_phase(ProcessingPhase.GRAPHED)
        self.save(entry)
        logger.info(f"Registered GRAPHED: {document_id}")
        return entry
    
    def update_metadata(
        self,
        document_id: str,
        issued_date: Optional[str] = None,
        effective_date: Optional[str] = None,
        expiry_date: Optional[str] = None,
        issuer: Optional[str] = None,
    ) -> Optional[RegistryEntry]:
        """Update document metadata (e.g. from metadata extractor)"""
        entry = self.get(document_id)
        if entry is None:
            return None
        
        if issued_date is not None:
            entry.issued_date = issued_date
        if effective_date is not None:
            entry.effective_date = effective_date
        if expiry_date is not None:
            entry.expiry_date = expiry_date
        if issuer is not None:
            entry.issuer = issuer
        
        self.save(entry)
        return entry
    
    # ==================== Query Methods ====================
    
    def list_all(self) -> List[str]:
        """List all document IDs"""
        return list(self._index.keys())
    
    def list_pending(self, phase: ProcessingPhase) -> List[str]:
        """List documents pending a specific phase"""
        result = []
        for doc_id in self._index:
            entry = self.get(doc_id)
            if entry and not entry.has_phase(phase):
                result.append(doc_id)
        return result
    
    def list_pending_extraction(self) -> List[str]:
        """Documents parsed but not yet extracted"""
        return [
            doc_id for doc_id in self._index
            if self._has_phase(doc_id, ProcessingPhase.PARSED)
            and not self._has_phase(doc_id, ProcessingPhase.EXTRACTED)
        ]
    
    def list_pending_graph(self) -> List[str]:
        """Documents extracted but not yet graphed"""
        return [
            doc_id for doc_id in self._index
            if self._has_phase(doc_id, ProcessingPhase.EXTRACTED)
            and not self._has_phase(doc_id, ProcessingPhase.GRAPHED)
        ]
    
    def _has_phase(self, doc_id: str, phase: ProcessingPhase) -> bool:
        """Internal phase check"""
        entry = self.get(doc_id)
        return entry.has_phase(phase) if entry else False
    
    def get_statistics(self) -> Dict[str, Any]:
        """Get registry statistics"""
        stats = {
            "total_documents": len(self._index),
            "by_phase": {"parsed": 0, "extracted": 0, "graphed": 0},
            "totals": {
                "chapters": 0, "articles": 0,
                "entities": 0, "relationships": 0,
                "tokens": 0, "cost": 0.0,
            }
        }
        
        for doc_id in self._index:
            entry = self.get(doc_id)
            if entry:
                if entry.has_phase(ProcessingPhase.PARSED):
                    stats["by_phase"]["parsed"] += 1
                if entry.has_phase(ProcessingPhase.EXTRACTED):
                    stats["by_phase"]["extracted"] += 1
                if entry.has_phase(ProcessingPhase.GRAPHED):
                    stats["by_phase"]["graphed"] += 1
                
                stats["totals"]["chapters"] += entry.chapter_count
                stats["totals"]["articles"] += entry.article_count
                stats["totals"]["entities"] += entry.entity_count
                stats["totals"]["relationships"] += entry.relationship_count
                stats["totals"]["tokens"] += entry.total_tokens
                stats["totals"]["cost"] += entry.processing_cost
        
        return stats
    
    def iter_entries(self) -> Iterator[RegistryEntry]:
        """Iterate over all entries"""
        for doc_id in self._index:
            entry = self.get(doc_id)
            if entry:
                yield entry
    
    # ==================== ID Generation ====================
    
    @staticmethod
    def generate_doc_id(source_path: Path) -> str:
        """
        Generate document ID from file path.
        
        Uses filename (stem) which typically contains law number info.
        E.g., "Nghị-định-145-2020-NĐ-CP" → "ND-145-2020"
        """
        path = Path(source_path)
        stem = path.stem
        
        # Try to extract law number pattern
        match = re.search(r'(\d+[-/]\d{4})', stem)
        if match:
            num = match.group(1).replace('/', '-')
            
            # Determine type prefix
            stem_upper = stem.upper()
            if 'BỘ-LUẬT' in stem_upper or 'BỘ LUẬT' in stem_upper:
                prefix = "BL"
            elif 'NGHỊ-ĐỊNH' in stem_upper or 'NGHỊ ĐỊNH' in stem_upper or 'ND' in stem_upper:
                prefix = "ND"
            elif 'THÔNG-TƯ' in stem_upper or 'THÔNG TƯ' in stem_upper or 'TT' in stem_upper:
                prefix = "TT"
            elif 'LUẬT' in stem_upper:
                prefix = "L"
            elif 'VBHN' in stem_upper or 'VĂN-BẢN-HỢP-NHẤT' in stem_upper:
                prefix = "VBHN"
            else:
                prefix = "DOC"
            
            return f"{prefix}-{num}"
        
        # VBHN pattern: "Văn-bản-hợp-nhất-125-VBHN-VPQH"
        vbhn_match = re.search(r'(\d+)[/-]?VBHN', stem)
        if vbhn_match:
            return f"VBHN-{vbhn_match.group(1)}"
        
        # Fallback: use sanitized stem
        safe_stem = stem.replace(' ', '-')[:50]
        return f"DOC-{safe_stem}"


# ==================== Singleton ====================

_registry_instance: Optional[DocumentRegistry] = None


def get_document_registry(registry_path: Optional[Path] = None) -> DocumentRegistry:
    """Get or create singleton document registry"""
    global _registry_instance
    if _registry_instance is None:
        _registry_instance = DocumentRegistry(registry_path)
    return _registry_instance
