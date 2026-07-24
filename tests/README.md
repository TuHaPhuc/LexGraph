# Tests Folder

Các test scripts cho Legal Knowledge Graph Extraction pipeline.

## Available Tests

### 1. test_connections.py
Test kết nối Gemini API và ChromaDB Cloud.

**Usage:**
```bash
python tests/test_connections.py
```

**Kiểm tra:**
- ✓ GEMINI_API_KEY trong .env
- ✓ Gemini API connection (sample request)
- ✓ CHROMA_API_KEY, CHROMA_TENANT, CHROMA_DATABASE
- ✓ ChromaDB Cloud connection
- ✓ List existing collections

## Quy Ước

- Tất cả test scripts đặt trong folder này
- Prefix: `test_*.py`
- Có thể run trực tiếp: `python tests/test_*.py`
- Self-contained: load .env từ project root
