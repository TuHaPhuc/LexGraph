"""
End-to-End Pipeline Verification
=================================
Trace and verify the full pipeline:
  DOCX → PDF → JSON → Batch (with semantic chunking) → Extract JSON → Neo4j
  Query → reverse-map to JSON (full content) + PDF (Landing AI OCR)

Run this to check pipeline integrity:
    python scripts/verify_pipeline.py
    python scripts/verify_pipeline.py --check-all
    python scripts/verify_pipeline.py --trace "Nghị-định-145-2020-NĐ-CP"
"""

import os
import sys
import json
import re
import logging
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple
from dataclasses import dataclass, field, asdict

# Add project root
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

logger = logging.getLogger(__name__)


# ==================== Data Classes ====================

@dataclass
class PipelineStep:
    """Status of a single pipeline step"""
    step: str
    status: str = "not_checked"  # ok, warning, error, not_checked
    details: str = ""
    path: str = ""

@dataclass
class DocumentTrace:
    """Full pipeline trace for a single document"""
    document_name: str
    steps: List[PipelineStep] = field(default_factory=list)
    
    @property
    def all_ok(self) -> bool:
        return all(s.status == "ok" for s in self.steps)


@dataclass
class VerificationReport:
    """Full pipeline verification report"""
    traces: List[DocumentTrace] = field(default_factory=list)
    query_checks: List[PipelineStep] = field(default_factory=list)
    summary: Dict[str, int] = field(default_factory=dict)
    
    def to_dict(self):
        return {
            "traces": [
                {
                    "document": t.document_name,
                    "all_ok": t.all_ok,
                    "steps": [{"step": s.step, "status": s.status, "details": s.details, "path": s.path} for s in t.steps],
                }
                for t in self.traces
            ],
            "query_checks": [{"step": s.step, "status": s.status, "details": s.details} for s in self.query_checks],
            "summary": self.summary,
        }


# ==================== Path Configuration ====================

class PipelinePaths:
    """All paths in the pipeline"""
    def __init__(self, project_root: Path = None):
        self.root = project_root or PROJECT_ROOT
        
        # Upload & conversion
        self.uploads_docx = self.root / "data" / "uploads" / "docx"
        self.uploads_pdf = self.root / "data" / "uploads" / "pdf"
        self.processed_docx = self.root / "data" / "processed" / "docx"
        self.processed_pdf = self.root / "data" / "processed" / "pdf"
        
        # Raw DOCX
        self.raw_docx = self.root / "data" / "raw"
        
        # Parsed JSON
        self.inputs_dir = self.root / "data" / "inputs"
        self.inputs_append_dir = self.root / "data" / "inputs-append"
        
        # Raw PDFs (for OCR)
        self.raw_pdf = self.root / "data" / "raw-pdf"
        self.pdf_page_index = self.root / "data" / "pdf-page-index.json"
        
        # Batch pipeline
        self.batch_inputs = self.root / "data" / "batch_inputs"
        self.batch_outputs = self.root / "data" / "batch_outputs"
        
        # Registry
        self.registry = self.root / "data" / "registry"


# ==================== Verifier ====================

class PipelineVerifier:
    """Verify the end-to-end pipeline integrity"""
    
    def __init__(self):
        self.paths = PipelinePaths()
    
    def verify_all(self) -> VerificationReport:
        """Run full pipeline verification"""
        report = VerificationReport()
        
        # 1. Check folder structure
        self._check_folders(report)
        
        # 2. Trace each document through pipeline
        self._trace_all_documents(report)
        
        # 3. Check query reverse-mapping
        self._check_query_mapping(report)
        
        # 4. Compute summary
        report.summary = self._compute_summary(report)
        
        return report
    
    def trace_document(self, doc_name: str) -> DocumentTrace:
        """Trace a single document through the full pipeline"""
        trace = DocumentTrace(document_name=doc_name)
        
        # Step 1: DOCX → PDF
        self._check_docx_to_pdf(trace, doc_name)
        
        # Step 2: PDF → JSON (parsed structure)
        self._check_pdf_to_json(trace, doc_name)
        
        # Step 3: JSON → Batch input
        self._check_json_to_batch(trace, doc_name)
        
        # Step 4: Batch → Extract JSON
        self._check_batch_output(trace, doc_name)
        
        # Step 5: Extract → Neo4j
        self._check_neo4j(trace, doc_name)
        
        # Step 6: Query → JSON (reverse map)
        self._check_json_reverse_map(trace, doc_name)
        
        # Step 7: Query → PDF (OCR via Landing AI)
        self._check_pdf_reverse_map(trace, doc_name)
        
        return trace
    
    # ==================== Folder Structure ====================
    
    def _check_folders(self, report: VerificationReport):
        """Check all required folders exist"""
        required_dirs = [
            (self.paths.uploads_docx, "uploads/docx"),
            (self.paths.uploads_pdf, "uploads/pdf"),
            (self.paths.processed_docx, "processed/docx"),
            (self.paths.processed_pdf, "processed/pdf"),
            (self.paths.inputs_dir, "data/inputs"),
            (self.paths.raw_pdf, "data/raw-pdf"),
            (self.paths.batch_inputs, "data/batch_inputs"),
            (self.paths.batch_outputs, "data/batch_outputs"),
        ]
        
        for dir_path, name in required_dirs:
            step = PipelineStep(step=f"Folder: {name}")
            if dir_path.exists():
                step.status = "ok"
                step.path = str(dir_path)
                file_count = len(list(dir_path.iterdir())) if dir_path.is_dir() else 0
                step.details = f"{file_count} files"
            else:
                step.status = "warning"
                step.details = "Directory not found (will be created on first use)"
            report.query_checks.append(step)
    
    # ==================== Document Tracing ====================
    
    def _trace_all_documents(self, report: VerificationReport):
        """Trace all documents found in the pipeline"""
        # Collect document names from various sources
        doc_names = set()
        
        # From inputs JSON
        for json_dir in [self.paths.inputs_dir, self.paths.inputs_append_dir]:
            if json_dir.exists():
                for f in json_dir.glob("*.json"):
                    if not f.name.startswith('_'):
                        doc_names.add(f.stem)
        
        # From raw DOCX
        if self.paths.raw_docx.exists():
            for f in self.paths.raw_docx.glob("*.docx"):
                doc_names.add(f.stem)
        
        for name in sorted(doc_names):
            trace = self.trace_document(name)
            report.traces.append(trace)
    
    def _check_docx_to_pdf(self, trace: DocumentTrace, doc_name: str):
        """Step 1: Check DOCX → PDF conversion"""
        step = PipelineStep(step="1. DOCX → PDF")
        
        docx_found = False
        for d in [self.paths.raw_docx, self.paths.processed_docx, self.paths.uploads_docx]:
            if d.exists():
                docx_file = d / f"{doc_name}.docx"
                if docx_file.exists():
                    step.path = str(docx_file)
                    docx_found = True
                    break
        
        pdf_found = False
        for d in [self.paths.raw_pdf, self.paths.processed_pdf, self.paths.uploads_pdf]:
            if d.exists():
                pdf_file = d / f"{doc_name}.pdf"
                if pdf_file.exists():
                    pdf_found = True
                    break
        
        if docx_found and pdf_found:
            step.status = "ok"
            step.details = "DOCX found, PDF exists"
        elif not docx_found and pdf_found:
            step.status = "ok"
            step.details = "PDF exists (direct upload, no DOCX source)"
        elif docx_found and not pdf_found:
            step.status = "warning"
            step.details = "DOCX found but no PDF (conversion needed)"
        else:
            step.status = "ok"
            step.details = "No DOCX/PDF (may be JSON-only input)"
        
        trace.steps.append(step)
    
    def _check_pdf_to_json(self, trace: DocumentTrace, doc_name: str):
        """Step 2: Check PDF → JSON parsing"""
        step = PipelineStep(step="2. PDF → JSON")
        
        json_found = False
        for d in [self.paths.inputs_dir, self.paths.inputs_append_dir]:
            if d.exists():
                json_file = d / f"{doc_name}.json"
                if json_file.exists():
                    json_found = True
                    step.path = str(json_file)
                    
                    # Validate JSON structure
                    try:
                        with open(json_file, 'r', encoding='utf-8') as f:
                            data = json.load(f)
                        
                        chapters = data.get("chapters", [])
                        total_articles = sum(len(ch.get("articles", [])) for ch in chapters)
                        metadata = data.get("law_metadata", data.get("metadata", {}))
                        law_name = metadata.get("law_name", "N/A")
                        
                        step.status = "ok"
                        step.details = f"{len(chapters)} chapters, {total_articles} articles, name='{law_name}'"
                    except Exception as e:
                        step.status = "error"
                        step.details = f"Invalid JSON: {e}"
                    break
        
        if not json_found:
            step.status = "error"
            step.details = "No JSON file found in data/inputs or data/inputs-append"
        
        trace.steps.append(step)
    
    def _check_json_to_batch(self, trace: DocumentTrace, doc_name: str):
        """Step 3: Check JSON → Batch input"""
        step = PipelineStep(step="3. JSON → Batch input")
        
        if self.paths.batch_inputs.exists():
            # Check if any batch input references this document
            batch_files = list(self.paths.batch_inputs.glob("*.jsonl"))
            found = False
            for bf in batch_files:
                if doc_name.lower().replace('-', '') in bf.stem.lower().replace('-', ''):
                    found = True
                    step.path = str(bf)
                    step.status = "ok"
                    step.details = f"Batch input: {bf.name}"
                    break
            
            if not found and batch_files:
                step.status = "ok"
                step.details = f"Batch inputs exist ({len(batch_files)} files), likely included"
            elif not batch_files:
                step.status = "warning"
                step.details = "No batch input files yet (run: python utils/batch_extractor.py create)"
        else:
            step.status = "warning"
            step.details = "Batch inputs dir not found"
        
        trace.steps.append(step)
    
    def _check_batch_output(self, trace: DocumentTrace, doc_name: str):
        """Step 4: Check Batch → Extract output"""
        step = PipelineStep(step="4. Batch → Extract JSON")
        
        if self.paths.batch_outputs.exists():
            output_files = list(self.paths.batch_outputs.glob("*.jsonl"))
            if output_files:
                step.status = "ok"
                step.details = f"{len(output_files)} output files"
            else:
                step.status = "warning"
                step.details = "No batch outputs yet (job may be pending)"
        else:
            step.status = "warning"
            step.details = "Batch outputs dir not found"
        
        trace.steps.append(step)
    
    def _check_neo4j(self, trace: DocumentTrace, doc_name: str):
        """Step 5: Check Neo4j graph"""
        step = PipelineStep(step="5. Extract → Neo4j")
        
        try:
            from core.document_registry import get_document_registry, ProcessingPhase, DocumentRegistry
            registry = get_document_registry()
            
            doc_id = DocumentRegistry.generate_doc_id(Path(doc_name))
            entry = registry.get(doc_id)
            
            if entry:
                if entry.has_phase(ProcessingPhase.GRAPHED):
                    step.status = "ok"
                    step.details = f"GRAPHED: {entry.entity_count} entities, {entry.relationship_count} rels"
                elif entry.has_phase(ProcessingPhase.EXTRACTED):
                    step.status = "warning"
                    step.details = f"EXTRACTED but not GRAPHED: {entry.entity_count} entities"
                else:
                    step.status = "warning"
                    step.details = f"PARSED only (pending extraction)"
            else:
                step.status = "warning"
                step.details = "Not in registry (not yet processed)"
                
        except ImportError:
            step.status = "warning"
            step.details = "Registry not available"
        except Exception as e:
            step.status = "warning"
            step.details = f"Check failed: {e}"
        
        trace.steps.append(step)
    
    def _check_json_reverse_map(self, trace: DocumentTrace, doc_name: str):
        """
        Step 6: Verify query can reverse-map to JSON for full article content.
        
        context_retriever._load_article_content_from_json() searches:
        - data/inputs/*.json
        - data/inputs-append/*.json
        
        It matches by law_name scoring and returns full_content + tables.
        """
        step = PipelineStep(step="6. Query → JSON (reverse)")
        
        json_found = False
        for d in [self.paths.inputs_dir, self.paths.inputs_append_dir]:
            if d.exists():
                json_file = d / f"{doc_name}.json"
                if json_file.exists():
                    json_found = True
                    
                    # Verify structure has full_content
                    try:
                        with open(json_file, 'r', encoding='utf-8') as f:
                            data = json.load(f)
                        
                        chapters = data.get("chapters", [])
                        has_content = False
                        has_tables = False
                        sample_article = None
                        
                        for ch in chapters:
                            for art in ch.get("articles", []):
                                content = art.get("full_content", "")
                                if content and len(content) > 50:
                                    has_content = True
                                    if not sample_article:
                                        sample_article = art.get("article_number", "?")
                                if art.get("tables"):
                                    has_tables = True
                        
                        if has_content:
                            step.status = "ok"
                            step.details = f"✓ JSON has full_content (sample: {sample_article})"
                            if has_tables:
                                step.details += ", has tables"
                        else:
                            step.status = "error"
                            step.details = "JSON exists but no full_content in articles"
                    except Exception as e:
                        step.status = "error"
                        step.details = f"JSON read error: {e}"
                    break
        
        if not json_found:
            step.status = "error"
            step.details = "No JSON for reverse mapping (query won't find full content)"
        
        trace.steps.append(step)
    
    def _check_pdf_reverse_map(self, trace: DocumentTrace, doc_name: str):
        """
        Step 7: Verify query can find PDF for Landing AI OCR.
        
        pdf_service.py uses:
        - data/pdf-page-index.json (maps law_number → articles → pages)
        - data/raw-pdf/*.pdf (actual PDF files)
        """
        step = PipelineStep(step="7. Query → PDF (OCR)")
        
        # Check pdf-page-index.json
        if not self.paths.pdf_page_index.exists():
            step.status = "warning"
            step.details = "pdf-page-index.json not found (run: build_pdf_page_index.py)"
            trace.steps.append(step)
            return
        
        # Try to find this document in the index
        try:
            with open(self.paths.pdf_page_index, 'r', encoding='utf-8') as f:
                index = json.load(f)
            
            # Extract law number from doc_name
            num_match = re.search(r'(\d+[-/]\d{4})', doc_name)
            law_number = num_match.group(1).replace('-', '/') if num_match else None
            
            found_in_index = False
            if law_number:
                for key in index:
                    key_normalized = key.replace('-', '/')
                    if law_number in key_normalized:
                        law_data = index[key]
                        articles = law_data.get("articles", {})
                        pdf_file = law_data.get("pdf_file", "")
                        
                        # Check if PDF file exists
                        pdf_path = self.paths.raw_pdf / pdf_file
                        if pdf_path.exists():
                            step.status = "ok"
                            step.details = (
                                f"✓ In pdf-page-index ({len(articles)} articles mapped), "
                                f"PDF: {pdf_file}"
                            )
                        else:
                            step.status = "warning"
                            step.details = f"In index but PDF not found: {pdf_file}"
                        
                        found_in_index = True
                        break
            
            if not found_in_index:
                step.status = "warning"
                step.details = "Not in pdf-page-index.json (OCR unavailable, run: build_pdf_page_index.py)"
                
        except Exception as e:
            step.status = "error"
            step.details = f"Index check failed: {e}"
        
        trace.steps.append(step)
    
    # ==================== Query Mapping Checks ====================
    
    def _check_query_mapping(self, report: VerificationReport):
        """Check that query system can find articles"""
        # Check context_retriever can import
        step = PipelineStep(step="Query: context_retriever import")
        try:
            from query.context_retriever import ContextRetriever
            step.status = "ok"
            step.details = "ContextRetriever available"
        except ImportError as e:
            step.status = "warning"
            step.details = f"Import error: {e}"
        report.query_checks.append(step)
        
        # Check pdf_service can import
        step = PipelineStep(step="Query: pdf_service import")
        try:
            from app.pdf_service import PDFService
            step.status = "ok"
            step.details = "PDFService available"
        except ImportError as e:
            step.status = "warning"
            step.details = f"Import error: {e}"
        report.query_checks.append(step)
        
        # Check pdf-page-index exists
        step = PipelineStep(step="Query: pdf-page-index.json")
        if self.paths.pdf_page_index.exists():
            with open(self.paths.pdf_page_index, 'r', encoding='utf-8') as f:
                index = json.load(f)
            step.status = "ok"
            step.details = f"{len(index)} laws indexed"
        else:
            step.status = "warning"
            step.details = "Not found"
        report.query_checks.append(step)
        
        # Check data/inputs has JSON files
        step = PipelineStep(step="Query: data/inputs JSON files")
        json_count = 0
        for d in [self.paths.inputs_dir, self.paths.inputs_append_dir]:
            if d.exists():
                json_count += len([f for f in d.glob("*.json") if not f.name.startswith('_')])
        step.status = "ok" if json_count > 0 else "warning"
        step.details = f"{json_count} JSON files available for reverse mapping"
        report.query_checks.append(step)
    
    def _compute_summary(self, report: VerificationReport) -> Dict[str, int]:
        """Compute summary statistics"""
        total_docs = len(report.traces)
        ok_docs = sum(1 for t in report.traces if t.all_ok)
        
        step_status = {"ok": 0, "warning": 0, "error": 0}
        for t in report.traces:
            for s in t.steps:
                step_status[s.status] = step_status.get(s.status, 0) + 1
        
        return {
            "total_documents": total_docs,
            "fully_ok_documents": ok_docs,
            "total_steps": sum(step_status.values()),
            "steps_ok": step_status.get("ok", 0),
            "steps_warning": step_status.get("warning", 0),
            "steps_error": step_status.get("error", 0),
        }


# ==================== CLI ====================

def main():
    import argparse
    
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s'
    )
    
    parser = argparse.ArgumentParser(description="Verify end-to-end pipeline integrity")
    parser.add_argument("--trace", help="Trace a specific document by name (stem)")
    parser.add_argument("--check-all", action="store_true", help="Full verification of all documents")
    parser.add_argument("-o", "--output", help="Save report to JSON file")
    
    args = parser.parse_args()
    
    verifier = PipelineVerifier()
    
    if args.trace:
        # Trace single document
        trace = verifier.trace_document(args.trace)
        
        print(f"\n{'='*60}")
        print(f"Pipeline Trace: {trace.document_name}")
        print(f"{'='*60}")
        
        for step in trace.steps:
            icon = "✓" if step.status == "ok" else "⚠" if step.status == "warning" else "✗"
            print(f"  {icon} {step.step}")
            print(f"    {step.details}")
            if step.path:
                print(f"    Path: {step.path}")
        
        print(f"\n  Overall: {'ALL OK' if trace.all_ok else 'ISSUES FOUND'}")
        print(f"{'='*60}")
    else:
        # Full verification
        report = verifier.verify_all()
        
        print(f"\n{'='*60}")
        print("End-to-End Pipeline Verification Report")
        print(f"{'='*60}")
        
        # Summary
        s = report.summary
        print(f"\n  Documents: {s.get('total_documents', 0)}")
        print(f"  Fully OK: {s.get('fully_ok_documents', 0)}")
        print(f"  Steps OK: {s.get('steps_ok', 0)} | Warning: {s.get('steps_warning', 0)} | Error: {s.get('steps_error', 0)}")
        
        # Infrastructure checks
        print(f"\n  Infrastructure:")
        for check in report.query_checks:
            icon = "✓" if check.status == "ok" else "⚠" if check.status == "warning" else "✗"
            print(f"    {icon} {check.step}: {check.details}")
        
        # Per-document status (condensed)
        if report.traces:
            print(f"\n  Documents:")
            for trace in report.traces:
                ok_count = sum(1 for s in trace.steps if s.status == "ok")
                total = len(trace.steps)
                icon = "✓" if trace.all_ok else "⚠"
                print(f"    {icon} {trace.document_name}: {ok_count}/{total} steps OK")
                
                # Show issues only
                for step in trace.steps:
                    if step.status != "ok":
                        print(f"      → {step.step}: {step.details}")
        
        print(f"\n{'='*60}")
        
        # Save report if requested
        if args.output:
            with open(args.output, 'w', encoding='utf-8') as f:
                json.dump(report.to_dict(), f, ensure_ascii=False, indent=2)
            print(f"\n✓ Report saved to: {args.output}")


if __name__ == "__main__":
    main()
