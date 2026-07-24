# Extraction Progress Report

## Last Updated: February 10, 2026

---

##  COMPLETED: Full Legal Document Extraction

### Final Statistics
| Metric | Value |
|--------|-------|
| **Total Documents** | 35 văn bản pháp luật |
| **Total Articles** | ~1,200+ điều |
| **Total Entities** | 12,553 |
| **Total Relationships** | 7,307 |
| **Average Entities/Article** | 17.39 |
| **Average Relationships/Article** | 10.12 |
| **Total Processing Time** | ~8 hours |

---

##  Processing History

### Phase 1: Original Documents (January 2026)
**Location**: ``data/inputs/``

15 văn bản pháp luật cơ bản:
- 4 Bộ luật (Hình sự, Lao động, Dân sự, Tố tụng dân sự)
- 11 Luật (Đấu thầu, GTĐB, Đất đai, Thương mại, v.v.)

### Phase 2: New Documents Extraction (February 9-10, 2026)
**Location**: ``data/inputs-append/``

#### Processing Timeline
| Time | Document | Entities (New) | Cumulative |
|------|----------|----------------|------------|
| 20:55 | Nghị-định-70-2023-NĐ-CP | 70 | 70 |
| 21:37 | Thông-tư-26-2025-TT-BNV | 49 | 119 |
| 21:40 | Nghị-định-83-2022-NĐ-CP | 58 | 177 |
| 21:45 | Nghị-định-135-2020-NĐ-CP | 142 | 319 |
| 21:54 | Thông-tư-10-2020-TT-BLĐTBXH | 284 | 603 |
| 22:02 | Thông-tư-09-2020-TT-BLĐTBXH | 167 | 770 |
| 22:14 | Nghị-định-128-2025-NĐ-CP | 294 | 1,064 |
| 22:32 | Luật-113-2025-QH15 | 488 | 1,552 |
| 22:51 | Nghị-định-337-2025-NĐ-CP | 464 | 2,016 |
| 23:22 | Nghị-định-44-2025-NĐ-CP | 830 | 2,846 |
| 23:45 | Nghị-định-219-2025-NĐ-CP | 676 | 3,522 |
| 00:15 | Luật-71-2025-QH15 | 910 | 4,432 |
| 01:17 | Nghị-định-12-2022-NĐ-CP | 1,265 | 5,697 |
| 01:59 | Nghị-định-129-2025-NĐ-CP | 1,234 | 6,931 |
| 03:16 | Nghị-định-145-2020-NĐ-CP | 2,129 | 9,060 |
| 05:13 | Văn-bản-hợp-nhất-125-VBHN-VPQH | 3,493 | 12,553 |

#### Previously Processed (Phase 2a)
| Document | Status | Notes |
|----------|--------|-------|
| Nghị-định-74-2024-NĐ-CP |  | Processed before main batch |
| Nghị-định-293-2025-NĐ-CP |  | Processed before main batch |
| Nghị-định-99-2024-NĐ-CP |  | Processed before main batch |

#### Skipped Documents
| Document | Reason | Details |
|----------|--------|---------|
| Thông-tư-11-2020-TT-BLĐTBXH |  Điều 3 quá dài | 272,077 ký tự (42 bảng dữ liệu) |

---

##  Pipeline Improvements During Extraction

### 1. Unused Table Extraction
**Issue**: Tables in DOCX without trigger keywords were not being extracted

**Solution**: Updated ``scripts/docx_parser/parser.py``
- Convert unused tables to text and append to articles
- Tables now included in article content for query responses

### 2. Large Article Handling
**Issue**: Certain articles (Điều 3 of Thông-tư-11-2020) had extreme content length (272KB)

**Solution**: Added extraction threshold in ``main.py``
- ``MAX_CONTENT_FOR_EXTRACTION = 50000`` (50KB threshold)
- Articles > 50KB have table content stripped during extraction
- Original content preserved in JSON for query responses

### 3. Manifest-based Resume
**File**: ``outputs/processed_manifest.json``

Features:
- Tracks processed files with mtime
- Records entity/relationship counts
- Enables resume after interruption

### 4. Encoding Handling
**Issue**: Vietnamese filenames caused encoding issues in manifest

**Solution**: 
- Moved previously processed files to ``data/inputs-append-done/``
- Process only files in ``data/inputs-append/``

---

##  Notes

### Performance Metrics
- **Extraction Model**: gemini-2.5-flash
- **Average Processing Speed**: ~30 seconds/chunk
- **Chunking**: max_article_length=3000 chars
- **API Rate**: Within Gemini rate limits

### Known Issues
-  Thông-tư-11-2020 skipped (Điều 3 = 272KB with 42 tables)
-  ChromaDB embedding errors (text-embedding-004) - silently ignored

---

**Completed**: February 10, 2026 05:13 AM
**Total Runtime**: ~8 hours (20:50  05:13)
