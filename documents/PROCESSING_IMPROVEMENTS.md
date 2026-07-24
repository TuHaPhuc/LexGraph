# Processing Pipeline Improvements

## Last Updated: February 10, 2026

Tài liệu này ghi lại các cải tiến đã được thực hiện cho quy trình trích xuất văn bản pháp luật.

---

## 📋 Tổng quan

Trong quá trình extract 20 văn bản pháp luật mới (February 9-10, 2026), pipeline đã được cải tiến để xử lý các vấn đề phát sinh.

---

## 🔧 Cải tiến 1: Unused Table Extraction

### Vấn đề
Các bảng trong file DOCX không có từ khóa trigger (như "Phụ lục", "Bảng giá", "Mẫu") không được trích xuất vào content của điều luật.

### Nguyên nhân
`scripts/docx_parser/parser.py` chỉ trích xuất bảng khi có trigger pattern trong heading.

### Giải pháp
Cập nhật parser để theo dõi và chuyển đổi unused tables thành text:

```python
# Pseudo-code in parser.py
tables_used = set()

# After parsing all articles
unused_tables = [t for t in all_tables if t not in tables_used]

# Append unused tables to current/last article
if unused_tables:
    for table in unused_tables:
        current_article['content'] += f"\n\n[BẢNG DỮ LIỆU]\n{table_to_text(table)}"
```

### Kết quả
- Tables được bao gồm trong article content
- Có thể query được thông tin từ bảng
- Ví dụ: Nghị-định-145-2020 có 10 unused tables được chuyển đổi

---

## 🔧 Cải tiến 2: Large Article Handling

### Vấn đề
- Điều 3 của Thông-tư-11-2020 có **272,077 ký tự**
- Nguyên nhân: 42 bảng dữ liệu được chuyển thành text và nối vào điều
- Với chunking 3000 chars → cần ~90 API calls → ~45 phút chỉ cho 1 điều

### Giải pháp
Thêm ngưỡng giới hạn trong `main.py`:

```python
MAX_CONTENT_FOR_EXTRACTION = 50000  # 50KB threshold

def process_article(article):
    content = article.get('content', '')
    
    if len(content) > MAX_CONTENT_FOR_EXTRACTION:
        # Strip table content for extraction only
        content_for_extraction = re.sub(
            r'\[BẢNG DỮ LIỆU\].*?(?=\[BẢNG DỮ LIỆU\]|\Z)',
            '[Bảng dữ liệu đã được lược bỏ khi extract]\n',
            content,
            flags=re.DOTALL
        )
    else:
        content_for_extraction = content
```

### Hành vi
- Điều > 50KB: Table content bị strip khi extract entities
- JSON gốc: Vẫn giữ nguyên toàn bộ content (cho query)
- Tradeoff: Mất một số entities từ bảng nhưng tránh timeout

### Lưu ý
⚠️ Regex pattern `\[BẢNG DỮ LIỆU\]` cần được kiểm tra lại với format thực tế trong JSON.

---

## 🔧 Cải tiến 3: Manifest-based Processing

### Vấn đề
- Processing 16+ files mất ~8 tiếng
- Nếu bị interrupt sẽ mất dữ liệu đã xử lý
- Không có cách track tiến độ

### Giải pháp
Tạo manifest file `outputs/processed_manifest.json`:

```json
{
  "files": {
    "Nghị-định-70-2023-NĐ-CP": {
      "mtime": 1770644079.8746476,
      "processed_at": "2026-02-09T20:55:56.536266",
      "entities": 70,
      "relationships": 28
    },
    // ... more files
  },
  "last_updated": "2026-02-10T05:13:23.890122"
}
```

### Tính năng
1. **Track by mtime**: So sánh modification time để detect changes
2. **Skip processed**: Files đã xử lý được skip tự động
3. **Cumulative stats**: Tổng entities/relationships tích lũy
4. **Resume support**: Có thể tiếp tục từ file cuối cùng

### Cách sử dụng
```bash
# First run - processes all files
python main.py data/inputs-append

# Second run - skips processed files
python main.py data/inputs-append  # No re-processing

# Force re-process
rm outputs/processed_manifest.json
python main.py data/inputs-append
```

---

## 🔧 Cải tiến 4: Encoding Handling

### Vấn đề
- Vietnamese filenames trong manifest bị encode sai
- PowerShell/JSON confusion: `Nghị-định` → `Nghá»‹-Ä'á»‹nh`

### Giải pháp
Thay vì fix encoding, sử dụng folder organization:

```
data/
├── inputs-append/       # Files cần xử lý
└── inputs-append-done/  # Files đã xử lý hoặc skip
```

### Workflow
1. Copy files cần xử lý vào `inputs-append/`
2. Run extraction
3. Move files đã xử lý sang `inputs-append-done/`
4. Với files có vấn đề, move sang `inputs-append-done/` để skip

---

## 🔧 Cải tiến 5: Incremental Neo4j Import

### Vấn đề
Ban đầu: Batch import sau khi extract xong → Nếu fail mất hết

### Giải pháp
Real-time sync to Neo4j:

```python
# In main.py process_document()
for article in articles:
    result = extract_entities(article)
    
    # Sync immediately to Neo4j
    self.storage_pipeline._sync_to_neo4j([result], doc_name)
    logger.info(f"Synced: {len(result.entities)} entities")
```

### Lợi ích
- Data được lưu ngay sau mỗi article
- Interrupt không làm mất dữ liệu đã xử lý
- Có thể monitor progress trong Neo4j

---

## 📋 Timeline Cải tiến

| Ngày | Cải tiến | Files Changed |
|------|----------|---------------|
| Feb 9, 2026 | Unused table extraction | `scripts/docx_parser/parser.py` |
| Feb 9, 2026 | Large article handling | `main.py` |
| Feb 9, 2026 | Manifest processing | `main.py` |
| Feb 9, 2026 | Folder organization | Manual organization |
| Earlier | Incremental Neo4j import | `main.py` |

---

## 📊 Kết quả

### Trước cải tiến
- Tables không được extract
- Điều dài gây timeout
- Không thể resume interrupted processing

### Sau cải tiến
- ✅ All tables included (as text)
- ✅ Long articles handled gracefully
- ✅ Resume support via manifest
- ✅ 16 files processed successfully (~8 hours)
- ✅ 12,553 entities, 7,307 relationships

---

## ⚠️ Known Issues

### 1. Thông-tư-11-2020 Not Processed
- **Status**: Skipped
- **Reason**: Điều 3 = 272,077 chars with 42 tables
- **Fix needed**: Improve table stripping regex

### 2. Regex Pattern Issue
```python
# Current pattern (may not match actual format)
r'\[BẢNG DỮ LIỆU\].*?(?=\[BẢNG DỮ LIỆU\]|\Z)'

# Need to verify actual format in JSON files
```

---

## 🔜 Future Improvements

1. **Fix table stripping regex** - Match actual format
2. **Parallel processing** - With rate limiting
3. **Better progress UI** - tqdm or progress bar
4. **Automatic retry** - For failed articles
5. **Quality validation** - Check extracted entities

---

**Version**: 1.0  
**Author**: Legal Graph RAG Team  
**Last Updated**: February 10, 2026
