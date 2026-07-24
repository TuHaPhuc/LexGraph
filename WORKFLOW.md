# Legal Graph Pipeline Workflow

> Complete workflow for extracting entities and relationships from legal PDF documents into a Neo4j knowledge graph.

## Overview

```
PDF → Metadata → JSON → Batch → Parse → Neo4j
```

| Step | Script | Input | Output | Model |
|------|--------|-------|--------|-------|
| 1 | `step1_extract_metadata.py` | `data/uploads/pdf/` | `data/metadata/` | gemini-2.0-flash-lite |
| 2 | `step2_pdf_to_json.py` | `data/uploads/pdf/` + metadata | `data/inputs-append/` | - (PyMuPDF) |
| 3 | `step3_create_batch.py` | `data/inputs-append/` | `data/batch_inputs/` + GCS | gemini-2.5-flash (batch) |
| 4 | `step4_download_parse.py` | GCS output | `data/batch_outputs/` | - |
| 5 | `step5_load_neo4j.py` | `data/batch_outputs/` | Neo4j | - |

## Folder Structure

```
data/
├── uploads/
│   ├── pdf/              # Drop PDF files here
│   └── docx/             # Drop DOCX files here (needs conversion)
├── metadata/             # Step 1 output: extracted metadata
│   └── *.meta.json
├── inputs-append/        # Step 2 output: parsed JSON documents
│   └── *.json
├── batch_inputs/         # Step 3 output: batch job files + stats
│   ├── {job_name}.jsonl
│   └── {job_name}_stats.json
└── batch_outputs/        # Step 4 output: parsed results
    ├── {job_name}_output.jsonl
    ├── {job_name}_parsed.json
    └── {job_name}_results_stats.json
```

## Quick Start

```bash
# Activate virtual environment
source legal-graph/bin/activate

# Step 1: Extract metadata from PDF
python scripts/pipeline/step1_extract_metadata.py

# Step 2: Parse PDF to JSON
python scripts/pipeline/step2_pdf_to_json.py

# Step 3: Create batch job (shows cost estimate)
python scripts/pipeline/step3_create_batch.py --confirm

# Step 4: Download results when job completes
python scripts/pipeline/step4_download_parse.py --list
python scripts/pipeline/step4_download_parse.py --job <JOB_NAME>

# Step 5: Load to Neo4j
python scripts/pipeline/step5_load_neo4j.py --input data/batch_outputs/job_parsed.json
```

---

## Step 1: Extract Metadata

Extract structured metadata from PDF first pages using Gemini Flash-Lite.

**Why first?** Metadata extraction must happen BEFORE JSON parsing so we can:
- Include metadata in the JSON structure
- Suggest standardized filenames
- Validate document type

**Usage:**
```bash
# Process all PDFs in uploads
python scripts/pipeline/step1_extract_metadata.py

# Process single file
python scripts/pipeline/step1_extract_metadata.py --input document.pdf

# Preview without API calls
python scripts/pipeline/step1_extract_metadata.py --dry-run
```

**Output:** `data/metadata/{filename}.meta.json`
```json
{
  "source_file": "document.pdf",
  "extracted_at": "2025-03-01T12:00:00",
  "metadata": {
    "law_type": "Luật",
    "law_number": "45/2019/QH14",
    "law_name": "Luật Lao động",
    "issuer": "Quốc hội",
    "issued_date": "2019-11-20",
    "effective_date": "2021-01-01"
  },
  "suggested_filename": "45-2019-QH14_Luat_Luat-Lao-dong.json"
}
```

**Model:** `gemini-2.0-flash-lite` (realtime API, fast and cheap)

---

## Step 2: Parse PDF to JSON

Convert PDF to structured JSON with chapters and articles.

**Usage:**
```bash
# Parse all PDFs
python scripts/pipeline/step2_pdf_to_json.py

# Force re-parse existing
python scripts/pipeline/step2_pdf_to_json.py --force
```

**Output:** `data/inputs-append/{filename}.json`
```json
{
  "law_metadata": {
    "law_type": "Luật",
    "law_number": "45/2019/QH14",
    "law_name": "Luật Lao động",
    "issued_date": "2019-11-20",
    "effective_date": "2021-01-01"
  },
  "chapters": [
    {
      "chapter_number": "I",
      "chapter_title": "QUY ĐỊNH CHUNG",
      "articles": [
        {
          "article_number": "1",
          "article_title": "Phạm vi điều chỉnh",
          "full_content": "Điều 1. Phạm vi điều chỉnh\n..."
        }
      ]
    }
  ],
  "total_articles": 220
}
```

**Library:** PyMuPDF (fitz)

---

## Step 3: Create Batch Job

Submit batch extraction job to Vertex AI with cost estimation.

**Usage:**
```bash
# Estimate cost only
python scripts/pipeline/step3_create_batch.py --estimate-only

# Create with confirmation
python scripts/pipeline/step3_create_batch.py --confirm

# With topic context (for education documents)
python scripts/pipeline/step3_create_batch.py --topic "giáo dục, đào tạo, nghề nghiệp"

# With extraction mode
python scripts/pipeline/step3_create_batch.py --mode no-desc  # 40% token savings
```

**Output:**
- `data/batch_inputs/{job_name}.jsonl` - Batch requests
- `data/batch_inputs/{job_name}_stats.json` - Cost estimate

**Cost Estimation:**
```
📊 Batch Statistics
   Documents: 2
   Articles: 118
   Requests: 118
   Input tokens: 291,115
   Est. output tokens: 94,400
   💰 Estimated cost: $0.0540
```

**Model:** `gemini-2.5-flash` (Batch API - 50% discount)

**Pricing (Batch API):**
| Token Type | Price per 1M |
|------------|--------------|
| Input | $0.0375 |
| Output | $0.15 |
| Thinking | FREE |

---

## Step 4: Download and Parse Results

Download batch output from GCS and parse entities/relationships.

**Usage:**
```bash
# List recent jobs
python scripts/pipeline/step4_download_parse.py --list

# Check job status
python scripts/pipeline/step4_download_parse.py --status --job <JOB_NAME>

# Download when complete
python scripts/pipeline/step4_download_parse.py --job <JOB_NAME>

# Wait for completion then download
python scripts/pipeline/step4_download_parse.py --job <JOB_NAME> --wait
```

**Output:**
- `data/batch_outputs/{job_name}_output.jsonl` - Raw output
- `data/batch_outputs/{job_name}_parsed.json` - Parsed entities/relationships
- `data/batch_outputs/{job_name}_results_stats.json` - Actual token usage and cost

**Results Summary:**
```
✅ RESULTS SUMMARY
   Total Results:     118
   Successful Parses: 118
   Parse Rate:        100.0%

📊 Extraction Results:
   Entities:      2,271
   Relationships: 1,489

📈 Token Usage:
   Input:    291,115
   Output:   107,132
   Thinking: 625,385 (free)

💰 ACTUAL COST: $0.0540
```

---

## Step 5: Load to Neo4j

Load parsed entities and relationships into Neo4j graph database.

**Prerequisites:**
```bash
export NEO4J_URI="bolt://localhost:7687"
export NEO4J_USER="neo4j"
export NEO4J_PASSWORD="your_password"
```

**Usage:**
```bash
# Load from parsed JSON
python scripts/pipeline/step5_load_neo4j.py --input data/batch_outputs/job_parsed.json

# Dry run (validate only)
python scripts/pipeline/step5_load_neo4j.py --input file.json --dry-run

# Load all pending files
python scripts/pipeline/step5_load_neo4j.py --dir data/batch_outputs/
```

**Output:**
```
✅ LOADING COMPLETE
   Entities loaded:      2,271
   Relationships loaded: 1,489
```

---

## Cost Reference

### Per-Document Estimates

Based on test runs with education law documents (~60 articles each):

| Metric | Value |
|--------|-------|
| Articles per document | ~60 |
| Input tokens per article | ~900 |
| Output tokens per article | ~800 |
| Cost per document | ~$0.027 |

### Batch vs Realtime Pricing

| API | Input/1M | Output/1M | Savings |
|-----|----------|-----------|---------|
| Realtime | $0.075 | $0.30 | - |
| Batch | $0.0375 | $0.15 | 50% |

### Example: Processing 100 Documents

```
Documents: 100
Articles: ~6,000
Input tokens: ~5.4M
Output tokens: ~4.8M

Batch cost: $0.075 + $0.72 = ~$0.80
Realtime cost: $0.075*2 + $0.72*2 = ~$1.60
```

---

## Extraction Mode

Two extraction modes available:

### WITH_DESCRIPTION (full)
Full entity format with descriptions:
```json
{
  "entities": [
    ["ENTITY_NAME", "ENTITY_TYPE", "Description text..."]
  ]
}
```

### NO_DESCRIPTION (recommended)
Compact format without descriptions:
```json
{
  "entities": [
    ["ENTITY_NAME", "ENTITY_TYPE", "parent_article"]
  ]
}
```

**Token savings:** ~40% with NO_DESCRIPTION mode.

---

## Topic Context

Add topic context to improve extraction accuracy for specific domains:

```bash
# Education documents
python scripts/pipeline/step3_create_batch.py --topic "giáo dục, đào tạo, nghề nghiệp"

# Labor law
python scripts/pipeline/step3_create_batch.py --topic "lao động, việc làm, bảo hiểm xã hội"

# Tax law
python scripts/pipeline/step3_create_batch.py --topic "thuế, tài chính, ngân sách"
```

---

## Troubleshooting

### "PyMuPDF not installed"
```bash
pip install PyMuPDF
```

### "Neo4j not configured"
```bash
export NEO4J_URI="bolt://localhost:7687"
export NEO4J_PASSWORD="your_password"
```

### Job stuck in PENDING
- Check Vertex AI quotas
- Verify GCS bucket permissions
- Check batch job logs in Cloud Console

### Low parse rate
- Check JSON structure in `_parsed.json`
- Verify extraction prompts match document type
- Try with `--topic` context

---

## Files Reference

| File | Purpose |
|------|---------|
| `utils/pdf_parser.py` | PyMuPDF-based PDF text extraction |
| `utils/metadata_extractor.py` | Metadata extraction with Gemini |
| `utils/batch_extractor.py` | Batch job creation and management |
| `prompts/legal_extraction_prompts.py` | Entity extraction prompts |
| `config/settings.py` | Project configuration |
