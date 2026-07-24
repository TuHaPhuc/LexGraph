# SOURCE_IDS Format Specification
# ================================

## Tổng quan

`source_ids` là trường quan trọng trong Entity và Relationship, dùng để track nguồn gốc (điều luật) mà entity/relationship được extract từ đó.

## ⚠️ QUAN TRỌNG: Format Mới (v2.2+)

### Định dạng chuẩn

```
"Điều {số}. {tiêu đề} - {tên văn bản pháp luật}"
```

### Ví dụ

```python
# ✅ ĐÚNG - Format mới (có tên luật)
source_ids = [
    "Điều 64. Xử lý vi phạm trong hoạt động thanh tra - Luật Phòng, chống tham nhũng 2018",
    "Điều 134. Tội cố ý gây thương tích - Bộ luật Hình sự 2015",
    "Điều 110. Hạn chế đối với quỹ đại chúng - Luật Chứng khoán 2019"
]

# ❌ SAI - Format cũ (không có tên luật) - GÂY NHẦM LẪN
source_ids = [
    "Điều 64. Xử lý vi phạm trong hoạt động thanh tra",  # Luật nào?
    "Điều 134",  # Có trong nhiều luật khác nhau!
]
```

## Lý do thay đổi

### Vấn đề với format cũ

1. **Ambiguity**: Cùng số điều có thể xuất hiện trong nhiều luật khác nhau
   - Điều 64 trong Luật Phòng chống tham nhũng ≠ Điều 64 trong Luật Lao động
   - Điều 134 trong Bộ luật Hình sự ≠ Điều 134 trong Luật Doanh nghiệp

2. **Query sai luật**: Khi query "Điều 64", hệ thống có thể trả về điều từ luật khác

3. **Traceability kém**: Không thể xác định chính xác nguồn gốc của entity

### Lợi ích của format mới

1. **Xác định chính xác** luật nguồn
2. **Query chính xác** - có thể filter theo tên luật
3. **Audit trail rõ ràng** - biết entity đến từ đâu

## Implementation

### Trong `storage/pipeline_storage.py`

```python
def _build_source_id(self, article: dict, law_name: str) -> str:
    """Build source_id với đầy đủ thông tin luật"""
    article_number = article.get('so_dieu', '')
    article_title = article.get('tieu_de', '')
    
    if article_title:
        base = f"Điều {article_number}. {article_title}"
    else:
        base = f"Điều {article_number}"
    
    # QUAN TRỌNG: Luôn append tên luật
    return f"{base} - {law_name}"
```

### Khi lưu Entity

```python
# Trong store_extraction_results()
source_id = self._build_source_id(article, law_name)

entity_data = {
    'name': entity['name'],
    'entity_type': entity['type'],
    'description': entity['description'],
    'source_ids': [source_id],  # ✅ Format mới với tên luật
    'keywords': entity.get('keywords', [])
}
```

### Khi lưu Relationship

```python
relationship_data = {
    'source': source_name,
    'target': target_name,
    'type': rel['type'],
    'description': rel['description'],
    'source_ids': [source_id],  # ✅ Format mới với tên luật
}
```

## Validation

### Check format đúng

```python
def is_valid_source_id(source_id: str) -> bool:
    """Kiểm tra source_id có đúng format mới không"""
    # Phải chứa " - " và tên loại văn bản
    if ' - ' not in source_id:
        return False
    
    law_keywords = ['bộ luật', 'luật', 'nghị định', 'thông tư', 'quyết định']
    return any(kw in source_id.lower() for kw in law_keywords)
```

### Verify trong Neo4j

```cypher
// Đếm entities với format mới
MATCH (e:Entity_legal_vn)
WHERE e.source_ids IS NOT NULL AND size(e.source_ids) > 0
WITH e, e.source_ids[0] as first_source
WHERE first_source CONTAINS ' - '
RETURN count(e) as new_format_count

// Tìm entities với format cũ (cần migrate)
MATCH (e:Entity_legal_vn)
WHERE e.source_ids IS NOT NULL AND size(e.source_ids) > 0
WITH e, e.source_ids[0] as first_source
WHERE NOT first_source CONTAINS ' - '
RETURN e.name, e.source_ids
LIMIT 10
```

## Migration từ format cũ

Nếu có data cũ với format không có tên luật, sử dụng script:

```bash
python scripts/migrate_source_ids_v2.py --dry-run  # Preview
python scripts/migrate_source_ids_v2.py            # Execute
```

Script sử dụng EXTRACTED_FROM relationship để xác định đúng luật:
```
Entity -[EXTRACTED_FROM]-> DIEU_KHOAN (có law_name)
```

## Best Practices

1. **Luôn lưu source_id với tên luật** khi extract entities mới
2. **Validate format** trước khi lưu vào Neo4j
3. **Sử dụng EXTRACTED_FROM** relationship để cross-reference
4. **Log warning** nếu phát hiện source_id format cũ

## Related Files

- `storage/pipeline_storage.py` - Nơi tạo source_ids khi extract
- `query/context_retriever.py` - Nơi parse source_ids khi query
- `scripts/migrate_source_ids_v2.py` - Migration script
- `scripts/verify_migration.py` - Verification script

---

**Version History:**
- v2.2 (2026-02-09): Thêm tên luật vào source_ids format
- v2.0: Format ban đầu chỉ có "Điều X. Tiêu đề"
