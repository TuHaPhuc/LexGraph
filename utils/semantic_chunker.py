"""
Semantic Chunker for Legal Documents
=====================================
Split long legal articles into semantically meaningful chunks using LangChain.

Key Features:
- Semantic chunking that respects Vietnamese legal structure boundaries
- Preserves clauses (khoản) and points (điểm) as atomic units
- Handles table markers [BẢNG DỮ LIỆU] — strips before chunking, re-attaches metadata
- Merge logic to reconstruct full articles from chunked batch responses
- Compatible with batch_extractor.py key format: {doc_id}_art{number}_chunk{i}of{n}

Usage:
    from utils.semantic_chunker import SemanticArticleChunker
    
    chunker = SemanticArticleChunker(max_chunk_size=3000, overlap=200)
    
    # Chunk a single article
    chunks = chunker.chunk_article(article_content)
    
    # Merge batch responses back
    merged = chunker.merge_chunk_responses(chunk_responses)
"""

import re
import logging
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

# ==================== LangChain Import ====================
try:
    from langchain_text_splitters import RecursiveCharacterTextSplitter
    LANGCHAIN_AVAILABLE = True
except ImportError:
    LANGCHAIN_AVAILABLE = False
    logger.warning("langchain-text-splitters not installed. Using fallback chunking.")


# ==================== Data Classes ====================

@dataclass
class ArticleChunk:
    """A chunk of an article"""
    chunk_index: int          # 0-based chunk index
    total_chunks: int         # Total number of chunks
    text: str                 # Chunk text content
    article_number: str       # Original article number
    article_title: str        # Original article title
    has_table: bool = False   # Whether original article had tables
    
    @property
    def chunk_label(self) -> str:
        """Human-readable label like 'phần 1/3'"""
        return f"phần {self.chunk_index + 1}/{self.total_chunks}"
    
    @property
    def batch_key_suffix(self) -> str:
        """Batch key suffix like '_chunk1of3'"""
        if self.total_chunks <= 1:
            return ""
        return f"_chunk{self.chunk_index + 1}of{self.total_chunks}"


@dataclass
class MergedExtractionResult:
    """Result from merging chunked extractions"""
    article_number: str
    entities: List[Dict[str, Any]] = field(default_factory=list)
    relationships: List[Dict[str, Any]] = field(default_factory=list)
    chunk_count: int = 0
    deduplicated_entities: int = 0  # How many duplicates removed


# ==================== Vietnamese Legal Text Separators ====================

# Ordered from largest to smallest semantic unit
VIETNAMESE_LEGAL_SEPARATORS = [
    # === Phase 1: Major structural boundaries ===
    "\nMục ",          # Section (Mục)
    "\nĐiều ",         # Article boundary (shouldn't appear within one article, but just in case)
    
    # === Phase 2: Clause boundaries (khoản) ===
    "\n1. ",           # Clause 1
    "\n2. ",           # Clause 2
    "\n3. ",           # Clause 3
    "\n4. ",
    "\n5. ",
    "\n6. ",
    "\n7. ",
    "\n8. ",
    "\n9. ",
    "\n10. ",
    "\n11. ",
    "\n12. ",
    "\n13. ",
    "\n14. ",
    "\n15. ",
    
    # === Phase 3: Point boundaries (điểm) ===
    "\na) ",
    "\nb) ",
    "\nc) ",
    "\nd) ",
    "\nđ) ",
    "\ne) ",
    "\ng) ",
    "\nh) ",
    "\ni) ",
    "\nk) ",
    "\nl) ",
    "\nm) ",
    "\nn) ",
    "\no) ",
    "\np) ",
    "\nq) ",
    "\nr) ",
    "\ns) ",
    "\nt) ",
    "\nu) ",
    "\nv) ",
    "\nx) ",
    
    # === Phase 4: Sentence and paragraph boundaries ===
    "\n\n",            # Paragraph break
    "\n",              # Line break
    ".\n",             # End of sentence + newline
    ". ",              # Sentence boundary
    "; ",              # Semi-colon (common in legal clauses)
    ", ",              # Comma
    " ",               # Word boundary (last resort)
]


# ==================== Main Chunker Class ====================

class SemanticArticleChunker:
    """
    Chunk legal articles using semantic boundaries.
    
    Uses LangChain's RecursiveCharacterTextSplitter with Vietnamese legal-specific
    separators to ensure chunks break at clause/point/sentence boundaries rather
    than mid-sentence.
    """
    
    def __init__(
        self,
        max_chunk_size: int = 3000,
        overlap: int = 200,
        strip_tables: bool = True,
    ):
        """
        Initialize chunker.
        
        Args:
            max_chunk_size: Maximum characters per chunk
            overlap: Overlap between consecutive chunks (characters)
            strip_tables: Whether to strip [BẢNG DỮ LIỆU] sections before chunking
        """
        self.max_chunk_size = max_chunk_size
        self.overlap = overlap
        self.strip_tables = strip_tables
        
        # Initialize LangChain splitter
        if LANGCHAIN_AVAILABLE:
            self._splitter = RecursiveCharacterTextSplitter(
                chunk_size=max_chunk_size,
                chunk_overlap=overlap,
                separators=VIETNAMESE_LEGAL_SEPARATORS,
                keep_separator=True,
                is_separator_regex=False,
            )
        else:
            self._splitter = None
        
        logger.info(
            f"SemanticArticleChunker initialized: "
            f"max_chunk={max_chunk_size}, overlap={overlap}, "
            f"langchain={'yes' if LANGCHAIN_AVAILABLE else 'fallback'}"
        )
    
    # ==================== Core Chunking ====================
    
    def chunk_article(
        self,
        content: str,
        article_number: str = "",
        article_title: str = "",
    ) -> List[ArticleChunk]:
        """
        Chunk a single article's content.
        
        If content fits within max_chunk_size, returns a single chunk.
        Otherwise, splits semantically using LangChain.
        
        Args:
            content: Full article content text
            article_number: Article number (e.g., "Điều 125")
            article_title: Article title
            
        Returns:
            List of ArticleChunk objects
        """
        if not content or not content.strip():
            return []
        
        # Strip tables if configured
        has_table = False
        content_for_chunking = content
        
        if self.strip_tables and '[BẢNG DỮ LIỆU]' in content:
            has_table = True
            content_for_chunking = re.sub(
                r'\[BẢNG DỮ LIỆU\].*?(?=\[BẢNG DỮ LIỆU\]|\Z)',
                '[Bảng dữ liệu đã được lược bỏ]\n',
                content,
                flags=re.DOTALL
            )
        
        # No chunking needed
        if len(content_for_chunking) <= self.max_chunk_size:
            return [
                ArticleChunk(
                    chunk_index=0,
                    total_chunks=1,
                    text=content_for_chunking,
                    article_number=article_number,
                    article_title=article_title,
                    has_table=has_table,
                )
            ]
        
        # Split using LangChain or fallback
        if self._splitter:
            raw_chunks = self._splitter.split_text(content_for_chunking)
        else:
            raw_chunks = self._fallback_chunk(content_for_chunking)
        
        # Create ArticleChunk objects
        total = len(raw_chunks)
        chunks = []
        for i, text in enumerate(raw_chunks):
            chunks.append(
                ArticleChunk(
                    chunk_index=i,
                    total_chunks=total,
                    text=text.strip(),
                    article_number=article_number,
                    article_title=article_title,
                    has_table=has_table,
                )
            )
        
        if total > 1:
            logger.debug(
                f"Chunked {article_number}: {len(content_for_chunking)} chars → "
                f"{total} chunks (avg {len(content_for_chunking)//total} chars)"
            )
        
        return chunks
    
    def chunk_articles_batch(
        self,
        articles: List[Dict[str, Any]],
        doc_id: str,
        doc_name: str,
    ) -> List[Tuple[ArticleChunk, str, str, str]]:
        """
        Chunk all articles in a document for batch processing.
        
        Args:
            articles: List of article dicts with article_number, article_title, full_content
            doc_id: Document ID
            doc_name: Document name
            
        Returns:
            List of (ArticleChunk, doc_id, doc_name, chapter_name) tuples
        """
        all_chunks = []
        chunked_count = 0
        
        for article in articles:
            article_number = article.get("article_number", "")
            article_title = article.get("article_title", "")
            content = article.get("full_content", "")
            chapter_name = article.get("_chapter_name", "")
            
            if not content or len(content) < 50:
                continue
            
            chunks = self.chunk_article(content, article_number, article_title)
            
            if len(chunks) > 1:
                chunked_count += 1
            
            for chunk in chunks:
                all_chunks.append((chunk, doc_id, doc_name, chapter_name))
        
        if chunked_count > 0:
            logger.info(
                f"Chunked {chunked_count} long articles into "
                f"{sum(1 for c, _, _, _ in all_chunks if c.total_chunks > 1)} extra chunks"
            )
        
        return all_chunks
    
    def _fallback_chunk(self, content: str) -> List[str]:
        """
        Fallback chunking when LangChain is not available.
        Uses clause-based splitting similar to legal-graph-workflow.
        """
        if len(content) <= self.max_chunk_size:
            return [content]
        
        chunks = []
        
        # Try to split by clauses first (khoản: "1. ", "2. ", etc.)
        clause_pattern = r'(\n\d+\.\s+)'
        parts = re.split(clause_pattern, content)
        
        current_chunk = ""
        
        for part in parts:
            if len(current_chunk) + len(part) > self.max_chunk_size:
                if current_chunk:
                    chunks.append(current_chunk.strip())
                
                # Start new chunk with overlap
                if self.overlap > 0 and current_chunk:
                    overlap_text = current_chunk[-self.overlap:]
                    current_chunk = overlap_text + part
                else:
                    current_chunk = part
            else:
                current_chunk += part
        
        if current_chunk.strip():
            chunks.append(current_chunk.strip())
        
        return chunks
    
    # ==================== Merge Logic ====================
    
    @staticmethod
    def parse_chunk_key(key: str) -> Tuple[str, int, int]:
        """
        Parse batch key to extract article key and chunk info.
        
        Format: {doc_id}_art{number}_chunk{i}of{n}
        
        Args:
            key: Batch response key
            
        Returns:
            Tuple of (article_key, chunk_index, total_chunks)
            chunk_index is 0-based
        """
        chunk_pattern = re.compile(r'^(.+?)_chunk(\d+)of(\d+)$')
        
        match = chunk_pattern.match(key)
        if match:
            article_key = match.group(1)
            chunk_idx = int(match.group(2)) - 1  # Convert to 0-based
            total = int(match.group(3))
            return (article_key, chunk_idx, total)
        
        # Not a chunked key — treat as single chunk
        return (key, 0, 1)
    
    @staticmethod
    def merge_chunk_responses(
        responses: List[Dict[str, Any]],
        parse_fn=None,
    ) -> Dict[str, MergedExtractionResult]:
        """
        Merge chunked batch responses back into per-article results.
        
        Groups responses by article key, sorts by chunk index,
        merges entities/relationships, and deduplicates.
        
        Args:
            responses: List of batch response dicts with 'key' and 'text' fields
            parse_fn: Optional function to parse response text into (entities, relationships)
                      If None, returns raw text merged
                      
        Returns:
            Dict of article_key -> MergedExtractionResult
        """
        chunk_pattern = re.compile(r'^(.+?)_chunk(\d+)of(\d+)$')
        
        # Group by article key
        article_groups: Dict[str, List[Tuple[int, Dict]]] = {}
        
        for response in responses:
            key = response.get('key', '')
            
            match = chunk_pattern.match(key)
            if match:
                article_key = match.group(1)
                chunk_idx = int(match.group(2))
            else:
                article_key = key
                chunk_idx = 0
            
            if article_key not in article_groups:
                article_groups[article_key] = []
            article_groups[article_key].append((chunk_idx, response))
        
        # Process each article group
        results = {}
        
        for article_key, chunks in article_groups.items():
            # Sort by chunk index
            chunks.sort(key=lambda x: x[0])
            
            # Extract article number from key
            try:
                article_number = article_key.rsplit("_art", 1)[1] if "_art" in article_key else article_key
            except IndexError:
                article_number = article_key
            
            merged = MergedExtractionResult(
                article_number=article_number,
                chunk_count=len(chunks),
            )
            
            all_entities = []
            all_relationships = []
            
            for chunk_idx, response in chunks:
                text = response.get('text', '')
                if not text:
                    continue
                
                if parse_fn:
                    entities, relationships = parse_fn(text)
                    all_entities.extend(entities)
                    all_relationships.extend(relationships)
            
            # Deduplicate entities by name (keep first occurrence)
            seen_names = set()
            unique_entities = []
            for entity in all_entities:
                name = entity.get('name', '') if isinstance(entity, dict) else getattr(entity, 'name', '')
                if name and name not in seen_names:
                    seen_names.add(name)
                    unique_entities.append(entity)
            
            merged.deduplicated_entities = len(all_entities) - len(unique_entities)
            merged.entities = unique_entities
            merged.relationships = all_relationships
            
            results[article_key] = merged
        
        return results
    
    @staticmethod
    def generate_batch_key(doc_id: str, article_number: str, chunk: ArticleChunk) -> str:
        """
        Generate batch key for a chunk.
        
        Format: {doc_id}_art{article_number}            (single chunk)
                {doc_id}_art{article_number}_chunk1of3   (multi-chunk)
        """
        # Clean article number: "Điều 125" → "125"
        num_match = re.search(r'\d+', article_number)
        art_num = num_match.group() if num_match else article_number
        
        base_key = f"{doc_id}_art{art_num}"
        return f"{base_key}{chunk.batch_key_suffix}"
