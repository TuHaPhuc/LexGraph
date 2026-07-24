"""
Query Result Logger
===================
Lưu toàn bộ quá trình truy vấn: keywords, prompts, context, và kết quả.
"""

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional

# Output directory
OUTPUT_DIR = Path(__file__).parent / "ket_qua"
OUTPUT_DIR.mkdir(exist_ok=True)


def save_query_result(
    query: str,
    mode: str,
    keywords: Dict[str, Any],
    prompts: Dict[str, str],
    context: Dict[str, Any],
    response: str,
    references: list,
    metadata: Optional[Dict[str, Any]] = None
) -> str:
    """
    Lưu toàn bộ kết quả truy vấn ra file JSON.
    
    Args:
        query: Câu hỏi người dùng
        mode: Chế độ query (local/global/hybrid)
        keywords: Keywords đã extract
        prompts: Các prompts đã dùng
        context: Context đã truy xuất
        response: Câu trả lời
        references: Danh sách nguồn tham khảo
        metadata: Thông tin bổ sung
    
    Returns:
        Đường dẫn file đã lưu
    """
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    
    # Tạo tên file từ câu hỏi (rút gọn)
    safe_query = "".join(c if c.isalnum() or c in " _-" else "" for c in query[:30])
    safe_query = safe_query.replace(" ", "_")
    filename = f"query_{timestamp}_{safe_query}.json"
    filepath = OUTPUT_DIR / filename
    
    # Build result object
    result = {
        "timestamp": datetime.now().isoformat(),
        "query": query,
        "mode": mode,
        
        # 1. Keywords extraction
        "keywords": {
            "high_level": keywords.get("high_level", []),
            "low_level": keywords.get("low_level", []),
            "extraction_prompt": prompts.get("keyword_extraction", "")
        },
        
        # 2. Context retrieval
        "context": {
            "entities": context.get("entities", []),
            "relationships": context.get("relationships", []),
            "chunks": context.get("chunks", []),
            "articles": context.get("articles", []),  # NEW: Top relevant articles
            "summary": {
                "num_entities": len(context.get("entities", [])),
                "num_relationships": len(context.get("relationships", [])),
                "num_chunks": len(context.get("chunks", [])),
                "num_articles": len(context.get("articles", []))  # NEW
            }
        },
        
        # 3. Response generation
        "response_generation": {
            "prompt": prompts.get("response_generation", ""),
            "formatted_context": prompts.get("formatted_context", ""),
            "answer": response
        },
        
        # 4. References
        "references": references,
        
        # 5. Metadata
        "metadata": metadata or {}
    }
    
    # Save to file
    with open(filepath, 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    
    return str(filepath)


def load_query_result(filepath: str) -> Dict[str, Any]:
    """Load a saved query result"""
    with open(filepath, 'r', encoding='utf-8') as f:
        return json.load(f)


def list_saved_results() -> list:
    """List all saved query results"""
    files = sorted(OUTPUT_DIR.glob("query_*.json"), reverse=True)
    return [str(f) for f in files]


def get_latest_result() -> Optional[Dict[str, Any]]:
    """Get the most recent query result"""
    files = list_saved_results()
    if files:
        return load_query_result(files[0])
    return None
