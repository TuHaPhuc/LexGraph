#!/usr/bin/env python
"""
Pipeline Configuration
======================
Shared configuration, paths, and helpers for all pipeline steps.
Single source of truth to avoid workspace/path/naming inconsistencies.
"""

import os
import re
import hashlib
import json
import logging
from pathlib import Path
from typing import Dict, Set, Optional, Tuple

# Add project root
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent

# ==================== Paths ====================

PATHS = {
    "pdf_dir": PROJECT_ROOT / "data" / "uploads" / "pdf",
    "metadata_dir": PROJECT_ROOT / "data" / "metadata",
    "parsed_dir": PROJECT_ROOT / "data" / "inputs-append",
    "batch_input_dir": PROJECT_ROOT / "data" / "batch_inputs",
    "batch_output_dir": PROJECT_ROOT / "data" / "batch_outputs",
}

# Neo4j workspace — MUST be consistent across ALL steps
# This determines the entity label: Entity_{WORKSPACE}
WORKSPACE = "legal_vn"

# GCP credentials
CREDENTIALS_PATH = PROJECT_ROOT / "config" / "application_default_credentials.json"

logger = logging.getLogger(__name__)


# ==================== law_number normalization ====================

def normalize_law_number(raw: str) -> str:
    """
    Normalize law_number to canonical format: slashes, no spaces, uppercase.
    Examples:
        "45/2019/QH14" → "45/2019/QH14"
        "113-2025-QH"  → "113/2025/QH"
        " 08/2012/QH13 " → "08/2012/QH13"
    """
    if not raw:
        return ""
    s = raw.strip()
    s = s.replace("-", "/")
    s = re.sub(r'\s+', '', s)
    return s


# ==================== ID generation ====================

def gen_id(text: str, prefix: str) -> str:
    """Generate deterministic ID: {prefix}_{md5(text)[:12]}"""
    return f"{prefix}_{hashlib.md5(text.encode()).hexdigest()[:12]}"


# ==================== Neo4j helpers ====================

def get_neo4j_connection():
    """
    Get Neo4j driver with correct workspace.
    Always uses WORKSPACE from this config.
    """
    from dotenv import load_dotenv
    load_dotenv(PROJECT_ROOT / ".env")

    from storage.neo4j_storage import Neo4jStorage, Neo4jConfig
    config = Neo4jConfig(
        uri=os.getenv("NEO4J_URI", "bolt://localhost:7687"),
        user=os.getenv("NEO4J_USER", "neo4j"),
        password=os.getenv("NEO4J_PASSWORD", ""),
        database=os.getenv("NEO4J_DATABASE", "neo4j"),
        workspace=WORKSPACE,
    )
    return Neo4jStorage(config)


def get_graph_law_numbers() -> Dict[str, dict]:
    """
    Get all VAN_BAN_GOC law_numbers from Neo4j graph.
    Returns dict: normalized_law_number → { name, law_number, has_entities }
    
    has_entities = True if VAN_BAN_GOC→CHUONG→DIEU_KHOAN←EXTRACTED_FROM entities exist
    """
    from dotenv import load_dotenv
    load_dotenv(PROJECT_ROOT / ".env")
    
    from neo4j import GraphDatabase
    uri = os.getenv("NEO4J_URI", "")
    pwd = os.getenv("NEO4J_PASSWORD", "")
    
    if not uri or not pwd:
        logger.warning("Neo4j not configured, cannot check graph status")
        return {}
    
    result = {}
    driver = GraphDatabase.driver(uri, auth=("neo4j", pwd))
    try:
        import warnings
        warnings.filterwarnings("ignore", message=".*AggregationSkippedNull.*")
        with driver.session(database=os.getenv("NEO4J_DATABASE", "neo4j")) as session:
            # Get all VAN_BAN_GOC with entity count 
            records = session.run("""
                MATCH (vb:VAN_BAN_GOC)
                WHERE vb.law_number IS NOT NULL AND vb.law_number <> ''
                OPTIONAL MATCH (vb)-[:CHUA_CHUONG]->(:CHUONG)-[:CHUA_DIEU]->(d:DIEU_KHOAN)
                                <-[:EXTRACTED_FROM]-(e:Entity_""" + WORKSPACE + """)
                WITH vb, count(DISTINCT e) as entity_count
                RETURN vb.law_number as law_number, vb.name as name, 
                       entity_count > 0 as has_entities, entity_count
            """)
            for r in records:
                ln = normalize_law_number(r["law_number"])
                if ln:
                    result[ln] = {
                        "name": r["name"],
                        "law_number": r["law_number"],
                        "has_entities": r["has_entities"],
                        "entity_count": r["entity_count"],
                    }
    except Exception as e:
        logger.error(f"Failed to query Neo4j: {e}")
    finally:
        driver.close()
    
    return result


# ==================== Document status scanning ====================

class DocStatus:
    """Status of a single document across all pipeline stages."""
    
    def __init__(self, law_number: str):
        self.law_number = law_number
        self.normalized_law_number = normalize_law_number(law_number)
        
        # Paths (set during scan)
        self.pdf_path: Optional[Path] = None
        self.meta_path: Optional[Path] = None
        self.parsed_path: Optional[Path] = None
        
        # Metadata
        self.law_name: str = ""
        self.law_type: str = ""
        self.filename_stem: str = ""
        
        # Pipeline status
        self.has_metadata: bool = False
        self.has_parsed: bool = False
        self.in_batch_output: bool = False
        self.in_graph: bool = False
        self.has_entities: bool = False
    
    @property
    def needs_processing(self) -> bool:
        """True if this doc needs any pipeline work."""
        return not self.in_graph or not self.has_entities
    
    @property
    def next_step(self) -> str:
        """What step this doc needs next."""
        if not self.has_metadata:
            return "step1_metadata"
        if not self.has_parsed:
            return "step2_parse"
        if not self.in_batch_output:
            return "step3_batch"
        if not self.in_graph or not self.has_entities:
            return "step5_load"
        return "done"
    
    def __repr__(self):
        return (f"DocStatus({self.law_number}, meta={self.has_metadata}, "
                f"parsed={self.has_parsed}, batch={self.in_batch_output}, "
                f"graph={self.in_graph}, entities={self.has_entities})")


def scan_all_documents() -> Dict[str, DocStatus]:
    """
    Scan ALL pipeline stages and build a unified status map.
    Primary key: normalized law_number.
    
    Returns:
        Dict[normalized_law_number → DocStatus]
    """
    docs: Dict[str, DocStatus] = {}
    
    # ── Phase 1: Scan PDFs ───────────────────────────────────────
    pdf_dir = PATHS["pdf_dir"]
    if pdf_dir.exists():
        for pdf_path in pdf_dir.glob("*.pdf"):
            if pdf_path.name.startswith("~$"):
                continue
            # Extract law_number from filename: "Luật-45-2019-QH14.pdf" → "45/2019/QH14"
            stem = pdf_path.stem
            # Try to find corresponding metadata for law_number
            meta_path = PATHS["metadata_dir"] / f"{stem}.meta.json"
            if meta_path.exists():
                try:
                    with open(meta_path) as f:
                        meta = json.load(f).get("metadata", {})
                    ln = normalize_law_number(meta.get("law_number", ""))
                    if ln:
                        if ln not in docs:
                            docs[ln] = DocStatus(meta.get("law_number", ""))
                        doc = docs[ln]
                        doc.pdf_path = pdf_path
                        doc.meta_path = meta_path
                        doc.has_metadata = True
                        doc.law_name = meta.get("law_name", "")
                        doc.law_type = meta.get("law_type", "")
                        doc.filename_stem = stem
                        continue
                except Exception:
                    pass
            
            # No metadata yet — register with filename stem as placeholder
            # law_number will be filled after step1
            placeholder_key = f"_no_meta_{stem}"
            if placeholder_key not in docs:
                docs[placeholder_key] = DocStatus("")
            docs[placeholder_key].pdf_path = pdf_path
            docs[placeholder_key].filename_stem = stem
    
    # ── Phase 2: Scan metadata (in case there are orphan .meta.json) ──
    meta_dir = PATHS["metadata_dir"]
    if meta_dir.exists():
        for meta_path in meta_dir.glob("*.meta.json"):
            try:
                with open(meta_path) as f:
                    meta = json.load(f).get("metadata", {})
                ln = normalize_law_number(meta.get("law_number", ""))
                if ln and ln not in docs:
                    doc = DocStatus(meta.get("law_number", ""))
                    doc.meta_path = meta_path
                    doc.has_metadata = True
                    doc.law_name = meta.get("law_name", "")
                    doc.law_type = meta.get("law_type", "")
                    doc.filename_stem = meta_path.stem.replace(".meta", "")
                    docs[ln] = doc
                elif ln and ln in docs:
                    docs[ln].has_metadata = True
                    docs[ln].meta_path = meta_path
            except Exception:
                pass
    
    # ── Phase 3: Scan parsed JSON ────────────────────────────────
    parsed_dir = PATHS["parsed_dir"]
    if parsed_dir.exists():
        for json_path in parsed_dir.glob("*.json"):
            if json_path.name.startswith(("_", "test", "~$")):
                continue
            try:
                with open(json_path) as f:
                    d = json.load(f)
                m = d.get("law_metadata", {})
                ln = normalize_law_number(m.get("law_number", ""))
                if ln:
                    if ln not in docs:
                        doc = DocStatus(m.get("law_number", ""))
                        doc.law_name = m.get("law_name", "")
                        doc.law_type = m.get("law_type", "")
                        doc.filename_stem = json_path.stem
                        docs[ln] = doc
                    docs[ln].has_parsed = True
                    docs[ln].parsed_path = json_path
            except Exception:
                pass
    
    # ── Phase 4: Scan batch outputs ──────────────────────────────
    batch_output_dir = PATHS["batch_output_dir"]
    batch_law_numbers = set()
    if batch_output_dir.exists():
        for parsed_file in batch_output_dir.glob("*_parsed.json"):
            try:
                with open(parsed_file) as f:
                    data = json.load(f)
                for result in data.get("results", []):
                    source = result.get("source", {})
                    law_name = source.get("law_name", "")
                    # Try to find law_number by matching law_name to our docs
                    for ln, doc in docs.items():
                        if ln.startswith("_"):
                            continue
                        if doc.law_name and (
                            doc.law_name.upper() == law_name.upper() or
                            doc.law_name.upper() in law_name.upper() or
                            law_name.upper() in doc.law_name.upper()
                        ):
                            doc.in_batch_output = True
                            batch_law_numbers.add(ln)
            except Exception:
                pass
    
    # ── Phase 5: Check Neo4j graph ───────────────────────────────
    try:
        graph_docs = get_graph_law_numbers()
        for ln, graph_info in graph_docs.items():
            if ln in docs:
                docs[ln].in_graph = True
                docs[ln].has_entities = graph_info.get("has_entities", False)
            # If in graph but not in our local docs, it's likely an older import
    except Exception as e:
        logger.warning(f"Could not check graph status: {e}")
    
    return docs


def print_pipeline_status(docs: Dict[str, DocStatus]) -> dict:
    """Print a summary of pipeline status and return stats."""
    # Filter out placeholder entries
    real_docs = {k: v for k, v in docs.items() if not k.startswith("_")}
    no_meta = {k: v for k, v in docs.items() if k.startswith("_no_meta_")}
    
    total = len(real_docs) + len(no_meta)
    needs_meta = len(no_meta)
    needs_parse = sum(1 for d in real_docs.values() if d.has_metadata and not d.has_parsed)
    needs_batch = sum(1 for d in real_docs.values() if d.has_parsed and not d.in_batch_output and not d.has_entities)
    needs_load = sum(1 for d in real_docs.values() if d.in_batch_output and not d.has_entities)
    done = sum(1 for d in real_docs.values() if d.has_entities)
    
    stats = {
        "total": total,
        "needs_metadata": needs_meta,
        "needs_parse": needs_parse,
        "needs_batch": needs_batch,
        "needs_load": needs_load,
        "done": done,
    }
    
    print(f"\n{'='*65}")
    print(f"  PIPELINE STATUS OVERVIEW")
    print(f"{'='*65}")
    print(f"  Total documents:        {total}")
    print(f"  ✅ Done (in graph):      {done}")
    print(f"  📝 Needs metadata:       {needs_meta}")
    print(f"  📄 Needs parsing:        {needs_parse}")
    print(f"  🔬 Needs batch extract:  {needs_batch}")
    print(f"  📥 Needs graph load:     {needs_load}")
    print(f"{'='*65}")
    
    if needs_meta > 0:
        print(f"\n  📝 Files needing metadata (step 1):")
        for k, d in sorted(no_meta.items()):
            print(f"     - {d.filename_stem}.pdf")
    
    if needs_parse > 0:
        print(f"\n  📄 Files needing parsing (step 2):")
        for d in sorted(real_docs.values(), key=lambda x: x.filename_stem):
            if d.has_metadata and not d.has_parsed:
                print(f"     - {d.filename_stem} [{d.law_number}]")
    
    if needs_batch > 0:
        print(f"\n  🔬 Files needing batch extraction (step 3):")
        for d in sorted(real_docs.values(), key=lambda x: x.filename_stem):
            if d.has_parsed and not d.in_batch_output and not d.has_entities:
                print(f"     - {d.filename_stem} [{d.law_number}]")
    
    if needs_load > 0:
        print(f"\n  📥 Files needing graph load (step 5):")
        for d in sorted(real_docs.values(), key=lambda x: x.filename_stem):
            if d.in_batch_output and not d.has_entities:
                print(f"     - {d.filename_stem} [{d.law_number}]")
    
    print(f"{'='*65}\n")
    return stats
