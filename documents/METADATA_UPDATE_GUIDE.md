# Hướng Dẫn Cập Nhật Metadata Văn Bản Pháp Luật

## Mục đích
Hệ thống này cho phép cập nhật metadata (thông tin cơ bản) của văn bản pháp luật vào các file JSON một cách tự động. Khi thêm Nghị định, Thông tư hoặc văn bản mới, chỉ cần cập nhật file `_conversion_statistics.json` và chạy script để đồng bộ metadata vào tất cả file JSON.

## Quy Trình Cập Nhật

### Bước 1: Cập nhật `_conversion_statistics.json`

File này là nguồn metadata chính thức cho tất cả văn bản. Cấu trúc:

```json
{
  "total_files": 16,
  "successful": 16,
  "failed": 0,
  "results": [
    {
      "filename": "Bộ-luật-100-2015-QH13-Hinh-su-2015.docx",
      "law_metadata": {
        "file_stem": "Bộ-luật-100-2015-QH13-Hinh-su-2015",
        "law_type": "Bộ luật",
        "law_number": "100/2015/QH13",
        "law_name": "Bộ luật Hình sự 2015 (Sửa đổi 2017)",
        "effective_date": "01/01/2018",
        "issuer": "Bộ",
        "expected_chapters": 26,
        "expected_articles": 426
      },
      "status": "SUCCESS"
    }
  ]
}
```

### Bước 2: Chạy Script Cập Nhật

```bash
conda activate legal_kg
python update_json_metadata.py
```

Script sẽ:
1. Đọc metadata từ `_conversion_statistics.json`
2. Cập nhật vào tất cả file JSON trong `data/inputs/`
3. Hiển thị kết quả cập nhật

## Các Trường Metadata Quan Trọng

### Trường Bắt Buộc
- **law_number**: Số hiệu văn bản (VD: "100/2015/QH13", "123/2023/NĐ-CP")
- **law_name**: Tên chính thức của văn bản
- **effective_date**: Ngày hiệu lực (format: "DD/MM/YYYY")
- **issuer**: Cơ quan ban hành ("Quốc hội", "Chính phủ", "Bộ", v.v.)

### Trường Tùy Chọn
- **expected_chapters**: Số chương expected (để kiểm tra độ chính xác extraction)
- **expected_articles**: Số điều expected (để kiểm tra độ chính xác extraction)

## Ví Dụ Thêm Nghị Định Mới

### 1. Thêm vào `_conversion_statistics.json`:

```json
{
  "filename": "Nghi-dinh-123-2023-ND-CP-Bo-tro-khoi-nghiep.docx",
  "law_metadata": {
    "file_stem": "Nghi-dinh-123-2023-ND-CP-Bo-tro-khoi-nghiep",
    "law_type": "Nghị định",
    "law_number": "123/2023/NĐ-CP",
    "law_name": "Nghị định về hỗ trợ khởi nghiệp sáng tạo",
    "effective_date": "15/06/2024",
    "issuer": "Chính phủ",
    "expected_chapters": 5,
    "expected_articles": 25
  },
  "status": "SUCCESS"
}
```

### 2. Chạy Update Script:

```bash
python update_json_metadata.py
```

### 3. Kết quả:

```
✓ Updated: Nghi-dinh-123-2023-ND-CP-Bo-tro-khoi-nghiep.json
  Nghị định về hỗ trợ khởi nghiệp sáng tạo (123/2023/NĐ-CP)
```

## Ví Dụ Thêm Thông Tư Mới

### 1. Thêm vào `_conversion_statistics.json`:

```json
{
  "filename": "Thong-tu-45-2023-TT-BTC-Huong-dan-thue.docx",
  "law_metadata": {
    "file_stem": "Thong-tu-45-2023-TT-BTC-Huong-dan-thue",
    "law_type": "Thông tư",
    "law_number": "45/2023/TT-BTC",
    "law_name": "Thông tư hướng dẫn thi hành thuế GTGT",
    "effective_date": "01/07/2024",
    "issuer": "Bộ Tài chính",
    "expected_chapters": 3,
    "expected_articles": 15
  },
  "status": "SUCCESS"
}
```

### 2. Chạy Update Script

### 3. Kết quả metadata trong JSON:

```json
{
  "law_metadata": {
    "law_type": "Thông tư",
    "law_number": "45/2023/TT-BTC",
    "law_name": "Thông tư hướng dẫn thi hành thuế GTGT",
    "effective_date": "01/07/2024",
    "issuer": "Bộ Tài chính",
    "expected_chapters": 3,
    "expected_articles": 15
  },
  "chapters": [...]
}
```

## Lưu Ý Quan Trọng

### 1. File Stem Matching
Script match file bằng `file_stem` (tên file không có extension):
- File JSON: `Bộ-luật-100-2015-QH13-Hinh-su-2015.json`
- File stem: `Bộ-luật-100-2015-QH13-Hinh-su-2015`
- Entry trong statistics phải có cùng `file_stem`

### 2. Backup Trước Khi Update
```bash
# Backup _conversion_statistics.json
Copy-Item data\inputs\_conversion_statistics.json data\inputs\_conversion_statistics_backup.json

# Backup toàn bộ inputs folder
Copy-Item data\inputs data\inputs_backup -Recurse
```

### 3. Format Ngày Hiệu Lực
Sử dụng format: `DD/MM/YYYY`
- ✓ Đúng: "01/01/2024"
- ✗ Sai: "2024-01-01"
- ✗ Sai: "1/1/24"

### 4. Law Type Standards
Các loại văn bản chuẩn:
- "Bộ luật" - Code (VD: Bộ luật Dân sự)
- "Luật" - Law (VD: Luật Đầu tư)
- "Nghị định" - Decree (VD: Nghị định hướng dẫn Luật Đầu tư)
- "Thông tư" - Circular (VD: Thông tư hướng dẫn Nghị định)
- "Quyết định" - Decision
- "Chỉ thị" - Directive

### 5. Issuer Standards
Cơ quan ban hành chuẩn:
- "Quốc hội" - National Assembly (ban hành Luật, Bộ luật)
- "Chính phủ" - Government (ban hành Nghị định)
- "Thủ tướng Chính phủ" - Prime Minister (ban hành Quyết định, Chỉ thị)
- "Bộ [Tên bộ]" - Ministry (ban hành Thông tư)

## Kiểm Tra Sau Khi Update

### 1. Verify Metadata Đã Update

```bash
# Kiểm tra một file cụ thể
python -c "import json; print(json.load(open('data/inputs/Bộ-luật-100-2015-QH13-Hinh-su-2015.json', encoding='utf-8'))['law_metadata'])"
```

### 2. Kiểm Tra Statistics

```bash
# View conversion statistics
python -c "import json; data=json.load(open('data/inputs/_conversion_statistics.json', encoding='utf-8')); print(f'Total: {data[\"total_files\"]}'); print(f'Success: {data[\"successful\"]}'); print(f'Failed: {data[\"failed\"]}')"
```

### 3. Validate All Files

```bash
# Kiểm tra tất cả file JSON có metadata đầy đủ
python -c "
import json
from pathlib import Path
for f in Path('data/inputs').glob('*.json'):
    if f.name.startswith('_'): continue
    data = json.load(open(f, encoding='utf-8'))
    meta = data.get('law_metadata', {})
    missing = [k for k in ['law_number', 'law_name', 'effective_date', 'issuer'] if k not in meta]
    if missing:
        print(f'⚠ {f.name}: Missing {missing}')
    else:
        print(f'✓ {f.name}')
"
```

## Workflow Cập Nhật Định Kỳ

### Khi Có Văn Bản Mới (Nghị định/Thông tư)

1. **Convert DOCX → JSON**:
   ```bash
   python scripts/convert_docx_to_json.py data/raw data/inputs -s "Nghi-dinh-123-2023.docx"
   ```

2. **Cập nhật metadata thủ công** vào `_conversion_statistics.json`:
   - Thêm entry mới với đầy đủ thông tin
   - Cập nhật `total_files`, `successful`

3. **Chạy update script**:
   ```bash
   python update_json_metadata.py
   ```

4. **Verify**:
   - Kiểm tra file JSON đã có metadata đúng
   - Kiểm tra statistics đã cập nhật

### Khi Cập Nhật Metadata Hiện Tại

1. **Sửa trực tiếp** trong `_conversion_statistics.json`
2. **Chạy update script** để đồng bộ
3. **Verify** các file đã cập nhật

## Troubleshooting

### File không được update

**Nguyên nhân**: `file_stem` không khớp
**Giải pháp**: 
```bash
# Check file stem
python -c "from pathlib import Path; print(Path('Bộ-luật-100-2015-QH13-Hinh-su-2015.json').stem)"
```

### Metadata bị mất sau update

**Nguyên nhân**: Script overwrite metadata cũ
**Giải pháp**: Restore từ backup
```bash
Copy-Item data\inputs_backup\*.json data\inputs\
```

### Expected counts không chính xác

**Nguyên nhân**: Đếm thủ công có thể sai
**Giải pháp**: So sánh với văn bản gốc trên website chính thức

## Maintenance

### Monthly Checks
- Verify tất cả file JSON có metadata đầy đủ
- Check effective dates với lịch sử sửa đổi
- Update expected counts nếu văn bản có sửa đổi

### Quarterly Updates
- Review tất cả metadata accuracy
- Update law_name nếu có tên chính thức mới
- Backup toàn bộ `data/inputs/`

## Liên Hệ & Hỗ Trợ

Nếu cần hỗ trợ hoặc có câu hỏi về metadata update:
- Tham khảo file: `scripts/docx_parser/README.md`
- Kiểm tra logs: `conversion.log`
- Review statistics: `data/inputs/_conversion_statistics.json`
