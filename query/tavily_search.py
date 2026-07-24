"""
Tavily Web Search Service
=========================
Tìm kiếm web bằng Tavily Search API và lưu kết quả.
"""

import os
import json
import logging
import time
import httpx
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Any, Optional

logger = logging.getLogger(__name__)

# Cache directory
TAVILY_CACHE_DIR = Path(__file__).parent.parent / "data" / "tavily_cache"


class TavilySearchResult:
    """Một kết quả tìm kiếm từ Tavily"""
    
    def __init__(self, title: str, url: str, content: str, score: float,
                 raw_content: str = "", favicon: str = ""):
        self.title = title
        self.url = url
        self.content = content  # snippet/summary
        self.score = score
        self.raw_content = raw_content  # full page markdown
        self.favicon = favicon
    
    def to_dict(self) -> dict:
        return {
            "title": self.title,
            "url": self.url,
            "content": self.content,
            "score": self.score,
            "raw_content": self.raw_content,
            "favicon": self.favicon,
        }


class TavilySearchResponse:
    """Response đầy đủ từ Tavily Search API"""
    
    def __init__(self, query: str, results: List[TavilySearchResult],
                 response_time: float = 0, credits_used: int = 0,
                 raw_response: Dict = None):
        self.query = query
        self.results = results
        self.response_time = response_time
        self.credits_used = credits_used
        self.raw_response = raw_response or {}
    
    def to_dict(self) -> dict:
        return {
            "query": self.query,
            "results": [r.to_dict() for r in self.results],
            "response_time": self.response_time,
            "credits_used": self.credits_used,
        }


class TavilySearchService:
    """
    Service tìm kiếm web qua Tavily Search API.
    
    Flow:
    1. search(query) → gọi Tavily Search API với include_raw_content
    2. select_top_results() → chọn top N kết quả theo score
    3. Lưu kết quả vào JSON cache file
    """
    
    SEARCH_URL = "https://api.tavily.com/search"
    
    def __init__(
        self,
        api_key: Optional[str] = None,
        search_depth: str = "basic",
        max_results: int = 5,
        topic: str = "general",
        time_range: Optional[str] = None,
        include_raw_content: str = "markdown",
        include_images: bool = False,
        include_answer: bool = False,
        include_domains: Optional[List[str]] = None,
        exclude_domains: Optional[List[str]] = None,
        country: str = "vietnam",
        cache_dir: Path = TAVILY_CACHE_DIR,
    ):
        self.api_key = api_key or os.getenv("TAVILY_API_KEY", "")
        if not self.api_key:
            logger.warning("⚠️ TAVILY_API_KEY not set - web search will fail")
        
        self.search_depth = search_depth
        self.max_results = max_results
        self.topic = topic
        self.time_range = time_range  # None, "d", "w", "m", "y"
        self.include_raw_content = include_raw_content  # "markdown", True, False
        self.include_images = include_images
        self.include_answer = include_answer
        self.include_domains = include_domains or []
        self.exclude_domains = exclude_domains or []
        self.country = country
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
    
    def search(
        self,
        query: str,
        max_results: Optional[int] = None,
        search_depth: Optional[str] = None,
        conversation_id: Optional[str] = None,
    ) -> TavilySearchResponse:
        """
        Tìm kiếm web qua Tavily Search API.
        
        Args:
            query: Câu hỏi tìm kiếm
            max_results: Số kết quả tối đa (override default)
            search_depth: Độ sâu tìm kiếm (override default)
            conversation_id: ID conversation để lưu cache
            
        Returns:
            TavilySearchResponse chứa danh sách kết quả
        """
        if not self.api_key:
            raise ValueError("TAVILY_API_KEY chưa được cấu hình")
        
        _max_results = max_results or self.max_results
        _search_depth = search_depth or self.search_depth
        
        logger.info(f"🌐 Tavily Search: query='{query[:80]}...', depth={_search_depth}, max={_max_results}")
        
        payload = {
            "query": query,
            "search_depth": _search_depth,
            "max_results": _max_results,
            "include_answer": self.include_answer,
            "include_raw_content": self.include_raw_content,
            "include_images": self.include_images,
            "topic": self.topic,
            "country": self.country,
        }
        
        # Optional params — only include if set
        if self.time_range:
            payload["time_range"] = self.time_range
        if self.include_domains:
            payload["include_domains"] = self.include_domains
        if self.exclude_domains:
            payload["exclude_domains"] = self.exclude_domains
        
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }
        
        start_time = time.time()
        
        try:
            with httpx.Client(timeout=30.0) as client:
                response = client.post(self.SEARCH_URL, json=payload, headers=headers)
                response.raise_for_status()
                data = response.json()
        except httpx.HTTPStatusError as e:
            logger.error(f"❌ Tavily API error: {e.response.status_code} - {e.response.text}")
            raise RuntimeError(f"Tavily Search API error: {e.response.status_code}") from e
        except httpx.RequestError as e:
            logger.error(f"❌ Tavily network error: {e}")
            raise RuntimeError(f"Tavily Search network error: {e}") from e
        
        elapsed = time.time() - start_time
        
        # Parse results
        results = []
        for item in data.get("results", []):
            results.append(TavilySearchResult(
                title=item.get("title", ""),
                url=item.get("url", ""),
                content=item.get("content", ""),
                score=item.get("score", 0.0),
                raw_content=item.get("raw_content", ""),
                favicon=item.get("favicon", ""),
            ))
        
        credits = data.get("usage", {}).get("credits", 0)
        api_time = data.get("response_time", elapsed)
        
        logger.info(f"✅ Tavily Search completed: {len(results)} results in {api_time:.2f}s (credits: {credits})")
        
        search_response = TavilySearchResponse(
            query=query,
            results=results,
            response_time=api_time,
            credits_used=credits,
            raw_response=data,
        )
        
        # Save to JSON cache
        self._save_to_json(search_response, conversation_id)
        
        return search_response
    
    def select_top_results(
        self,
        response: TavilySearchResponse,
        top_n: int = 3,
    ) -> List[TavilySearchResult]:
        """
        Chọn top N kết quả có score cao nhất và có raw_content.
        
        Args:
            response: Response từ Tavily Search
            top_n: Số kết quả tối đa cần chọn
            
        Returns:
            List top results sorted by score
        """
        # Ưu tiên kết quả có raw_content (full page)
        with_content = [r for r in response.results if r.raw_content]
        without_content = [r for r in response.results if not r.raw_content]
        
        # Sort by score descending
        with_content.sort(key=lambda r: r.score, reverse=True)
        without_content.sort(key=lambda r: r.score, reverse=True)
        
        # Chọn top_n, ưu tiên có raw_content
        selected = with_content[:top_n]
        if len(selected) < top_n:
            remaining = top_n - len(selected)
            selected.extend(without_content[:remaining])
        
        logger.info(f"📋 Selected top {len(selected)}/{len(response.results)} results "
                     f"({len([r for r in selected if r.raw_content])} with full content)")
        
        return selected
    
    def _save_to_json(self, response: TavilySearchResponse, conversation_id: Optional[str] = None):
        """Lưu toàn bộ response vào file JSON"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        conv_prefix = conversation_id[:8] if conversation_id else "no_conv"
        filename = f"{conv_prefix}_{timestamp}.json"
        filepath = self.cache_dir / filename
        
        save_data = {
            "timestamp": datetime.now().isoformat(),
            "conversation_id": conversation_id,
            **response.to_dict(),
            "raw_api_response": response.raw_response,
        }
        
        try:
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(save_data, f, ensure_ascii=False, indent=2)
            logger.info(f"💾 Saved Tavily response to {filepath}")
        except Exception as e:
            logger.warning(f"⚠️ Failed to save Tavily cache: {e}")
    
    def format_results_for_llm(
        self,
        results: List[TavilySearchResult],
        max_content_length: int = 3000,
    ) -> str:
        """
        Format kết quả tìm kiếm thành context string cho LLM.
        
        Args:
            results: Danh sách kết quả đã chọn
            max_content_length: Độ dài tối đa nội dung mỗi nguồn
            
        Returns:
            Formatted context string
        """
        if not results:
            return "(Không có kết quả tìm kiếm)"
        
        lines = []
        for i, r in enumerate(results, 1):
            lines.append(f"\n### [{i}] {r.title}")
            lines.append(f"**URL:** {r.url}")
            
            # Dùng raw_content nếu có, fallback về content snippet
            content = r.raw_content or r.content or ""
            if len(content) > max_content_length:
                content = content[:max_content_length] + "..."
            
            lines.append(f"**Nội dung:**\n{content}")
        
        return "\n".join(lines)
