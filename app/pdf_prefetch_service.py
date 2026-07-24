"""
PDF Prefetch Service - Background pre-fetching of PDF parsing for citations.

This service runs Landing AI parsing in background threads while the response
is being generated, so PDF viewing is instant when user clicks on citations.
"""

import threading
import time
import logging
import re
from typing import Dict, List, Optional, Any, Callable
from dataclasses import dataclass, field
from concurrent.futures import ThreadPoolExecutor
from collections import OrderedDict
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


def normalize_cache_key(article_number: str, law_name: str) -> str:
    """
    Chuẩn hóa cache key để đảm bảo prefetch và API dùng cùng key.
    
    Loại bỏ các từ không cần thiết, chuẩn hóa format.
    
    Examples:
        "Điều 169", "Bộ luật Lao động 2019" → "điều_169_bộ_luật_lao_động_2019"
        "Điều 169", "của Bộ luật Lao động năm 2019" → "điều_169_bộ_luật_lao_động_2019"
        "Điều 169", "Bộ luật Lao động số 45/2019/QH14" → "điều_169_bộ_luật_lao_động"
    """
    # Normalize article number
    article_normalized = article_number.lower().strip()
    
    # Normalize law name
    law_normalized = law_name.lower().strip()
    
    # Remove common prefixes and unnecessary words
    remove_patterns = [
        r'\s*(của|theo|tại|năm|số)\s*',  # Remove prepositions
        r'\s*\d+[/-]\d+[/-][a-z0-9]+\s*',  # Remove law numbers like 45/2019/QH14
        r'\s*\d{4}\s*$',  # Remove year at end (but keep in middle)
    ]
    
    for pattern in remove_patterns:
        law_normalized = re.sub(pattern, ' ', law_normalized, flags=re.IGNORECASE)
    
    # Clean up whitespace
    law_normalized = ' '.join(law_normalized.split())
    
    # Create key
    key = f"{article_normalized}_{law_normalized}"
    
    # Replace special chars with underscore
    key = re.sub(r'[/\-\s]+', '_', key)
    key = re.sub(r'_+', '_', key)  # Remove duplicate underscores
    key = key.strip('_')
    
    return key


@dataclass
class CacheEntry:
    """Entry in the prefetch cache"""
    data: Dict[str, Any]
    created_at: datetime = field(default_factory=datetime.now)
    accessed_at: datetime = field(default_factory=datetime.now)
    
    def is_expired(self, ttl_minutes: int = 30) -> bool:
        """Check if entry has expired"""
        return datetime.now() - self.created_at > timedelta(minutes=ttl_minutes)
    
    def touch(self):
        """Update last accessed time"""
        self.accessed_at = datetime.now()


class LRUCache:
    """Thread-safe LRU cache with TTL"""
    
    def __init__(self, max_size: int = 50, ttl_minutes: int = 30):
        self.max_size = max_size
        self.ttl_minutes = ttl_minutes
        self._cache: OrderedDict[str, CacheEntry] = OrderedDict()
        self._lock = threading.Lock()
    
    def _make_key(self, article_number: str, law_name: str) -> str:
        """Create cache key from article info using normalized format"""
        return normalize_cache_key(article_number, law_name)
    
    def get(self, article_number: str, law_name: str) -> Optional[Dict]:
        """Get item from cache if exists and not expired"""
        key = self._make_key(article_number, law_name)
        
        with self._lock:
            if key not in self._cache:
                return None
            
            entry = self._cache[key]
            
            # Check expiration
            if entry.is_expired(self.ttl_minutes):
                del self._cache[key]
                return None
            
            # Move to end (most recently used)
            self._cache.move_to_end(key)
            entry.touch()
            
            return entry.data
    
    def set(self, article_number: str, law_name: str, data: Dict):
        """Add item to cache"""
        key = self._make_key(article_number, law_name)
        
        with self._lock:
            # Remove if exists (to update position)
            if key in self._cache:
                del self._cache[key]
            
            # Add new entry
            self._cache[key] = CacheEntry(data=data)
            
            # Evict oldest if over capacity
            while len(self._cache) > self.max_size:
                self._cache.popitem(last=False)
    
    def has(self, article_number: str, law_name: str) -> bool:
        """Check if item exists in cache (without getting it)"""
        key = self._make_key(article_number, law_name)
        
        with self._lock:
            if key not in self._cache:
                return False
            
            entry = self._cache[key]
            if entry.is_expired(self.ttl_minutes):
                del self._cache[key]
                return False
            
            return True
    
    def clear(self):
        """Clear all cache entries"""
        with self._lock:
            self._cache.clear()
    
    def stats(self) -> Dict:
        """Get cache statistics"""
        with self._lock:
            return {
                "size": len(self._cache),
                "max_size": self.max_size,
                "ttl_minutes": self.ttl_minutes
            }


class PdfPrefetchService:
    """
    Service for background pre-fetching of PDF parsing results.
    
    Usage:
        # In engine.py after Step 2
        prefetch_service.prefetch_articles(context.articles[:3])
        
        # In API endpoint
        cached = prefetch_service.get_cached(article_number, law_name)
        if cached:
            return cached  # Instant!
    """
    
    def __init__(self, max_workers: int = 3, cache_size: int = 50, cache_ttl_minutes: int = 30):
        """
        Initialize the prefetch service.
        
        Args:
            max_workers: Max concurrent prefetch threads
            cache_size: Max items in LRU cache
            cache_ttl_minutes: Cache entry TTL in minutes
        """
        self.cache = LRUCache(max_size=cache_size, ttl_minutes=cache_ttl_minutes)
        self.executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="pdf_prefetch")
        self._pending: Dict[str, bool] = {}  # Track in-flight requests
        self._pending_lock = threading.Lock()
        self._pdf_service = None  # Lazy load to avoid circular imports
        
        logger.info(f"PdfPrefetchService initialized: workers={max_workers}, cache_size={cache_size}, ttl={cache_ttl_minutes}min")
    
    def _get_pdf_service(self):
        """Lazy load PDFService to avoid circular imports"""
        if self._pdf_service is None:
            from app.pdf_service import get_pdf_service
            self._pdf_service = get_pdf_service()
        return self._pdf_service
    
    def _make_pending_key(self, article_number: str, law_name: str) -> str:
        """Create key for pending tracking"""
        return f"{article_number}_{law_name}".lower()
    
    def _is_pending(self, article_number: str, law_name: str) -> bool:
        """Check if article is already being fetched"""
        key = self._make_pending_key(article_number, law_name)
        with self._pending_lock:
            return key in self._pending
    
    def _set_pending(self, article_number: str, law_name: str, value: bool):
        """Set pending status"""
        key = self._make_pending_key(article_number, law_name)
        with self._pending_lock:
            if value:
                self._pending[key] = True
            elif key in self._pending:
                del self._pending[key]
    
    def _prefetch_single(self, article_number: str, law_name: str, on_complete: Optional[Callable] = None):
        """
        Prefetch a single article (runs in background thread).
        
        Args:
            article_number: Article number like "Điều 35"
            law_name: Law name like "Bộ luật Lao động 2019"
            on_complete: Optional callback called when complete with status dict
        """
        status = 'error'
        try:
            # Build citation string
            citation = f"{article_number} {law_name}"
            
            logger.info(f"[Prefetch] Starting: {citation}")
            start_time = time.time()
            
            # Call PDF service
            pdf_service = self._get_pdf_service()
            result = pdf_service.parse_article(citation)
            
            elapsed = time.time() - start_time
            
            if result.get('status') == 'success':
                # Store in cache
                self.cache.set(article_number, law_name, result)
                status = 'completed'
                logger.info(f"[Prefetch] Success: {citation} ({elapsed:.2f}s, cached={result.get('cached', False)})")
            else:
                status = 'error'
                logger.warning(f"[Prefetch] Failed: {citation} - {result.get('message', 'Unknown error')}")
        
        except Exception as e:
            status = 'error'
            logger.error(f"[Prefetch] Error for {article_number} {law_name}: {e}")
        
        finally:
            # Clear pending status
            self._set_pending(article_number, law_name, False)
            
            # Call completion callback
            if on_complete:
                try:
                    on_complete({
                        'article_number': article_number,
                        'law_name': law_name,
                        'cache_key': normalize_cache_key(article_number, law_name),
                        'status': status
                    })
                except Exception as e:
                    logger.warning(f"[Prefetch] Callback error: {e}")
    
    def prefetch_articles(self, articles: List[Dict], max_articles: int = 3, on_status: Optional[Callable] = None):
        """
        Trigger background prefetch for articles.
        
        Args:
            articles: List of article dicts with 'article_number' and 'law_name'
            max_articles: Maximum number of articles to prefetch (None = all)
            on_status: Optional callback for status updates
        """
        if not articles:
            return
        
        # If max_articles is None, prefetch all
        limit = max_articles if max_articles is not None else len(articles)
        
        count = 0
        for article in articles:
            if count >= limit:
                break
            
            # Extract article info
            article_number = article.get('article_number', '')
            law_name = article.get('law_name', '')
            
            if not article_number or not law_name:
                continue
            
            # Skip if already cached - notify as completed
            if self.cache.has(article_number, law_name):
                logger.debug(f"[Prefetch] Skip (cached): {article_number} {law_name}")
                if on_status:
                    try:
                        on_status({
                            'article_number': article_number,
                            'law_name': law_name,
                            'cache_key': normalize_cache_key(article_number, law_name),
                            'status': 'completed',
                            'cached': True
                        })
                    except Exception as e:
                        logger.warning(f"[Prefetch] Status callback error: {e}")
                continue
            
            # Skip if already pending
            if self._is_pending(article_number, law_name):
                logger.debug(f"[Prefetch] Skip (pending): {article_number} {law_name}")
                continue
            
            # Mark as pending and submit task
            self._set_pending(article_number, law_name, True)
            
            # Notify pending status
            if on_status:
                try:
                    on_status({
                        'article_number': article_number,
                        'law_name': law_name,
                        'cache_key': normalize_cache_key(article_number, law_name),
                        'status': 'pending'
                    })
                except Exception as e:
                    logger.warning(f"[Prefetch] Status callback error: {e}")
            
            # Submit with callback
            self.executor.submit(self._prefetch_single, article_number, law_name, on_status)
            count += 1
            logger.info(f"[Prefetch] Queued: {article_number} {law_name}")
    
    def get_cached(self, article_number: str, law_name: str) -> Optional[Dict]:
        """
        Get cached prefetch result if available.
        
        Args:
            article_number: Article number like "Điều 35"
            law_name: Law name like "Bộ luật Lao động 2019"
        
        Returns:
            Cached result dict or None if not cached
        """
        return self.cache.get(article_number, law_name)
    
    def is_cached(self, article_number: str, law_name: str) -> bool:
        """Check if article is cached"""
        return self.cache.has(article_number, law_name)
    
    def get_stats(self) -> Dict:
        """Get service statistics"""
        with self._pending_lock:
            pending_count = len(self._pending)
        
        return {
            "cache": self.cache.stats(),
            "pending": pending_count
        }
    
    def shutdown(self):
        """Shutdown the executor"""
        self.executor.shutdown(wait=False)
        logger.info("PdfPrefetchService shutdown")


# Singleton instance
_prefetch_service: Optional[PdfPrefetchService] = None

def get_prefetch_service() -> PdfPrefetchService:
    """Get or create the prefetch service singleton"""
    global _prefetch_service
    if _prefetch_service is None:
        _prefetch_service = PdfPrefetchService()
    return _prefetch_service
