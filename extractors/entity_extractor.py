"""
Entity Extractor cho Legal Knowledge Graph
==========================================
Trích xuất entities và relationships từ văn bản pháp luật sử dụng Vertex AI / Gemini.
"""

import asyncio
import concurrent.futures
import json
import re
import time
import hashlib
from pathlib import Path
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional, Tuple
from collections import defaultdict
import logging

# Legacy Gemini API (fallback)
import google.generativeai as genai

# Vertex AI client (preferred)
try:
    from utils.vertex_client import VertexAIClient, VertexAIConfig
    VERTEX_AVAILABLE = True
except ImportError:
    VERTEX_AVAILABLE = False

from config.settings import Settings, get_settings
from config.entity_types import (
    EntityType, 
    LEGAL_ENTITY_TYPES,
    is_valid_entity_type,
    register_entity_type,
)
from config.relationship_types import RelationshipType
from prompts.legal_extraction_prompts import (
    get_entity_extraction_system_prompt,
    get_entity_extraction_user_prompt,
    get_gleaning_prompt,
    get_batch_extraction_prompt,
    get_system_prompt_by_mode,
    ExtractionMode,
    TUPLE_DELIMITER,
    RECORD_DELIMITER,
    COMPLETION_DELIMITER,
)

logger = logging.getLogger(__name__)


@dataclass
class ExtractedEntity:
    """Cấu trúc dữ liệu cho Entity đã trích xuất"""
    name: str
    entity_type: str
    description: str
    source_article: str  # Điều luật nguồn
    source_law: str      # Văn bản nguồn
    confidence: float = 1.0
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "entity_type": self.entity_type,
            "description": self.description,
            "source_article": self.source_article,
            "source_law": self.source_law,
            "confidence": self.confidence,
        }
    
    @property
    def id(self) -> str:
        """Generate unique ID for entity"""
        return hashlib.md5(
            f"{self.name}_{self.entity_type}".encode()
        ).hexdigest()[:12]


@dataclass
class ExtractedRelationship:
    """Cấu trúc dữ liệu cho Relationship đã trích xuất"""
    source_entity: str
    target_entity: str
    keywords: str
    description: str
    source_article: str
    source_law: str
    weight: float = 1.0
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "source_entity": self.source_entity,
            "target_entity": self.target_entity,
            "keywords": self.keywords,
            "description": self.description,
            "source_article": self.source_article,
            "source_law": self.source_law,
            "weight": self.weight,
        }
    
    @property
    def id(self) -> str:
        """Generate unique ID for relationship"""
        # Sort để đảm bảo undirected relationship có cùng ID
        sorted_entities = sorted([self.source_entity, self.target_entity])
        return hashlib.md5(
            f"{sorted_entities[0]}_{sorted_entities[1]}_{self.keywords}".encode()
        ).hexdigest()[:12]


@dataclass
class ExtractionResult:
    """Kết quả extraction cho một điều luật"""
    article_id: str
    article_number: str
    law_name: str
    entities: List[ExtractedEntity] = field(default_factory=list)
    relationships: List[ExtractedRelationship] = field(default_factory=list)
    raw_response: str = ""
    processing_time: float = 0.0
    error: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "article_id": self.article_id,
            "article_number": self.article_number,
            "law_name": self.law_name,
            "entities": [e.to_dict() for e in self.entities],
            "relationships": [r.to_dict() for r in self.relationships],
            "processing_time": self.processing_time,
            "entity_count": len(self.entities),
            "relationship_count": len(self.relationships),
            "error": self.error,
        }


class EntityExtractor:
    """
    Trích xuất entities và relationships từ văn bản pháp luật.
    Sử dụng Vertex AI (preferred) hoặc Gemini API (fallback) với batch processing và caching.
    
    Supports two extraction modes:
    - ExtractionMode.WITH_DESCRIPTION (default): Full extraction with descriptions
    - ExtractionMode.NO_DESCRIPTION: Lightweight extraction without descriptions (saves ~40% tokens)
    """
    
    def __init__(
        self, 
        settings: Optional[Settings] = None,
        extraction_mode: ExtractionMode = ExtractionMode.WITH_DESCRIPTION,
        topic_context: Optional[str] = None,
    ):
        """
        Initialize EntityExtractor.
        
        Args:
            settings: Application settings
            extraction_mode: Extraction mode (WITH_DESCRIPTION or NO_DESCRIPTION)
            topic_context: Optional topic context (e.g., "giáo dục, đào tạo")
        """
        self.settings = settings or get_settings()
        self.extraction_mode = extraction_mode
        self.topic_context = topic_context
        self._setup_llm()
        self._setup_cache()
        
        # Rate limiting
        self._last_request_time = 0
        self._request_count = 0
        self._request_lock = asyncio.Lock()
        
        # Statistics
        self.stats = {
            "total_articles": 0,
            "successful": 0,
            "failed": 0,
            "total_entities": 0,
            "total_relationships": 0,
            "cache_hits": 0,
        }
        
        logger.info(f"EntityExtractor initialized with mode: {extraction_mode.value}")
    
    def _setup_llm(self):
        """Configure LLM (Vertex AI preferred, Gemini API fallback)"""
        self.use_vertex = self.settings.use_vertex_ai and VERTEX_AVAILABLE
        
        if self.use_vertex:
            self._setup_vertex()
        else:
            self._setup_gemini()
    
    def _setup_vertex(self):
        """Configure Vertex AI client"""
        config = VertexAIConfig(
            project_id=self.settings.vertex_ai.project_id,
            location=self.settings.vertex_ai.location,
            model_name=self.settings.vertex_ai.model_name,
            temperature=self.settings.vertex_ai.temperature,
            top_p=self.settings.vertex_ai.top_p,
            top_k=self.settings.vertex_ai.top_k,
            max_output_tokens=self.settings.vertex_ai.max_output_tokens,
        )
        
        self.vertex_client = VertexAIClient(config)
        
        # System prompt based on extraction mode
        self.system_prompt = get_system_prompt_by_mode(self.extraction_mode)
        
        logger.info(f"Initialized Vertex AI: project={config.project_id}, model={config.model_name}")
    
    def _setup_gemini(self):
        """Configure Gemini API (legacy/fallback)"""
        if not self.settings.gemini.api_key:
            raise ValueError("GEMINI_API_KEY is required. Set it in .env file or environment variable.")
        
        genai.configure(api_key=self.settings.gemini.api_key)
        
        # Configure model
        generation_config = genai.GenerationConfig(
            temperature=self.settings.gemini.temperature,
            top_p=self.settings.gemini.top_p,
            top_k=self.settings.gemini.top_k,
            max_output_tokens=self.settings.gemini.max_output_tokens,
        )
        
        self.model = genai.GenerativeModel(
            model_name=self.settings.gemini.model_name,
            generation_config=generation_config,
        )
        
        # System prompt based on extraction mode
        self.system_prompt = get_system_prompt_by_mode(self.extraction_mode)
        
        logger.info(f"Initialized Gemini model: {self.settings.gemini.model_name}")
    
    def _setup_cache(self):
        """Setup caching for LLM responses"""
        self.cache_dir = self.settings.storage.cache_dir / "extraction_cache"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.cache: Dict[str, Dict] = {}
        
        # Load existing cache
        if self.settings.storage.enable_cache:
            self._load_cache()
    
    def _load_cache(self):
        """Load cache from disk"""
        cache_file = self.cache_dir / "extraction_cache.json"
        if cache_file.exists():
            try:
                with open(cache_file, "r", encoding="utf-8") as f:
                    self.cache = json.load(f)
                logger.info(f"Loaded {len(self.cache)} cached extractions")
            except Exception as e:
                logger.warning(f"Failed to load cache: {e}")
                self.cache = {}
    
    def _save_cache(self):
        """Save cache to disk"""
        if self.settings.storage.enable_cache:
            cache_file = self.cache_dir / "extraction_cache.json"
            try:
                with open(cache_file, "w", encoding="utf-8") as f:
                    json.dump(self.cache, f, ensure_ascii=False, indent=2)
            except Exception as e:
                logger.warning(f"Failed to save cache: {e}")
    
    def _get_cache_key(self, article_content: str, law_name: str) -> str:
        """Generate cache key"""
        return hashlib.md5(
            f"{law_name}_{article_content}".encode()
        ).hexdigest()
    
    async def _rate_limit(self):
        """Apply rate limiting"""
        async with self._request_lock:
            current_time = time.time()
            
            # Reset counter every minute
            if current_time - self._last_request_time > 60:
                self._request_count = 0
                self._last_request_time = current_time
            
            # Get rate limit based on backend
            rpm_limit = (
                self.settings.vertex_ai.requests_per_minute 
                if self.use_vertex 
                else self.settings.gemini.requests_per_minute
            )
            
            # Check rate limit
            if self._request_count >= rpm_limit:
                wait_time = 60 - (current_time - self._last_request_time)
                if wait_time > 0:
                    logger.debug(f"Rate limit reached, waiting {wait_time:.1f}s")
                    await asyncio.sleep(wait_time)
                    self._request_count = 0
                    self._last_request_time = time.time()
            
            self._request_count += 1
    
    async def _call_llm(
        self,
        prompt: str,
        retry_count: int = 0
    ) -> str:
        """
        Call LLM (Vertex AI or Gemini) with retries.
        """
        await self._rate_limit()
        
        # Get retry settings based on backend
        max_retries = (
            self.settings.vertex_ai.max_retries 
            if self.use_vertex 
            else self.settings.gemini.max_retries
        )
        retry_delay = (
            self.settings.vertex_ai.retry_delay 
            if self.use_vertex 
            else self.settings.gemini.retry_delay
        )
        
        try:
            if self.use_vertex:
                # Use Vertex AI
                logger.info(f"Calling Vertex AI (attempt {retry_count + 1})...")
                
                response = await asyncio.to_thread(
                    self.vertex_client.generate,
                    prompt,
                    self.system_prompt,
                )
                
                logger.info(f"Vertex AI response received ({len(response)} chars)")
                return response
            else:
                # Use legacy Gemini API
                full_prompt = f"{self.system_prompt}\n\n{prompt}"
                
                logger.info(f"Calling Gemini API (attempt {retry_count + 1})...")
                
                response = await asyncio.to_thread(
                    self.model.generate_content,
                    full_prompt
                )
                
                logger.info(f"Gemini API response received ({len(response.text)} chars)")
                return response.text
            
        except Exception as e:
            if retry_count < max_retries:
                wait_time = retry_delay * (2 ** retry_count)
                logger.warning(f"LLM API error: {e}. Retrying in {wait_time}s...")
                await asyncio.sleep(wait_time)
                return await self._call_llm(prompt, retry_count + 1)
            else:
                logger.error(f"LLM API failed after {retry_count} retries: {e}")
                raise
    
    # Backward compatibility alias
    async def _call_gemini(self, prompt: str, retry_count: int = 0) -> str:
        """Backward compatibility - calls _call_llm"""
        return await self._call_llm(prompt, retry_count)
    
    def _parse_extraction_result(
        self,
        raw_response: str,
        article_id: str,
        article_number: str,
        law_name: str
    ) -> Tuple[List[ExtractedEntity], List[ExtractedRelationship]]:
        """
        Parse LLM response to extract entities and relationships.
        """
        entities = []
        relationships = []
        
        # Remove completion delimiter
        content = raw_response.replace(COMPLETION_DELIMITER, "").strip()
        
        # Split by lines
        lines = content.split("\n")
        
        for line in lines:
            line = line.strip()
            if not line:
                continue
            
            # Parse entity
            if line.startswith("entity"):
                entity = self._parse_entity_line(line, article_number, law_name)
                if entity:
                    entities.append(entity)
            
            # Parse relationship
            elif line.startswith("relationship"):
                rel = self._parse_relationship_line(line, article_number, law_name)
                if rel:
                    relationships.append(rel)
        
        return entities, relationships
    
    def _parse_entity_line(
        self,
        line: str,
        article_number: str,
        law_name: str
    ) -> Optional[ExtractedEntity]:
        """
        Parse entity line.
        
        Supports both formats:
        - WITH description: entity<|#|>NAME<|#|>TYPE<|#|>DESCRIPTION (4+ parts)
        - WITHOUT description: entity<|#|>NAME<|#|>TYPE (3 parts)
        """
        try:
            parts = line.split(TUPLE_DELIMITER)
            
            # Need at least 3 parts: "entity", name, type
            if len(parts) >= 3:
                name = parts[1].strip()
                entity_type = parts[2].strip().upper()
                
                # Description is optional (may be empty or missing)
                description = parts[3].strip() if len(parts) >= 4 else ""
                
                # Validate and auto-register entity type
                if not is_valid_entity_type(entity_type):
                    logger.warning(f"Unknown entity type: {entity_type}")
                    
                    # Auto-register new entity type
                    if register_entity_type(entity_type):
                        logger.info(f"✓ Auto-registered new entity type: {entity_type}")
                    else:
                        # Fallback to infer type if registration fails
                        logger.warning(f"Failed to register {entity_type}, inferring type...")
                        entity_type = self._infer_entity_type(name, description)
                
                return ExtractedEntity(
                    name=name,
                    entity_type=entity_type,
                    description=description,
                    source_article=article_number,
                    source_law=law_name,
                )
        except Exception as e:
            logger.warning(f"Failed to parse entity line: {line}. Error: {e}")
        
        return None
    
    def _parse_relationship_line(
        self,
        line: str,
        article_number: str,
        law_name: str
    ) -> Optional[ExtractedRelationship]:
        """
        Parse relationship line.
        
        Supports both formats:
        - WITH description: relationship<|#|>SOURCE<|#|>TARGET<|#|>KEYWORDS<|#|>DESCRIPTION (5+ parts)
        - WITHOUT description: relationship<|#|>SOURCE<|#|>TARGET<|#|>KEYWORDS (4 parts)
        """
        try:
            parts = line.split(TUPLE_DELIMITER)
            
            # Need at least 4 parts: "relationship", source, target, keywords
            if len(parts) >= 4:
                # Description is optional (may be empty or missing)
                description = parts[4].strip() if len(parts) >= 5 else ""
                
                return ExtractedRelationship(
                    source_entity=parts[1].strip(),
                    target_entity=parts[2].strip(),
                    keywords=parts[3].strip(),
                    description=description,
                    source_article=article_number,
                    source_law=law_name,
                )
        except Exception as e:
            logger.warning(f"Failed to parse relationship line: {line}. Error: {e}")
        
        return None
    
    def _infer_entity_type(self, name: str, description: str) -> str:
        """Infer entity type from name and description"""
        text = f"{name} {description}".lower()
        
        # Check keywords for each entity type
        for entity_type, info in LEGAL_ENTITY_TYPES.items():
            for keyword in info.keywords:
                if keyword.lower() in text:
                    return entity_type.value
        
        # Default to most common type
        return EntityType.CA_NHAN.value
    
    async def extract_from_article(
        self,
        article: Dict[str, Any],
        law_name: str,
        chapter_name: str = ""
    ) -> ExtractionResult:
        """
        Extract entities and relationships from a single article.
        
        Args:
            article: Dict with keys: article_id, article_number, article_title, full_content
            law_name: Name of the law document
            chapter_name: Name of the chapter (optional)
        
        Returns:
            ExtractionResult with extracted entities and relationships
        """
        start_time = time.time()
        
        article_id = article.get("article_id", "")
        article_number = article.get("article_number", "")
        article_title = article.get("article_title", "")
        article_content = article.get("full_content", "")
        
        # Check cache
        cache_key = self._get_cache_key(article_content, law_name)
        if self.settings.storage.enable_cache and cache_key in self.cache:
            cached = self.cache[cache_key]
            self.stats["cache_hits"] += 1
            logger.debug(f"Cache hit for {article_number}")
            
            entities = [ExtractedEntity(**e) for e in cached["entities"]]
            relationships = [ExtractedRelationship(**r) for r in cached["relationships"]]
            
            return ExtractionResult(
                article_id=article_id,
                article_number=article_number,
                law_name=law_name,
                entities=entities,
                relationships=relationships,
                raw_response="[FROM CACHE]",
                processing_time=0.0,
            )
        
        # Generate prompt
        prompt = get_entity_extraction_user_prompt(
            article_number=article_number,
            article_title=article_title,
            article_content=article_content,
            law_name=law_name,
            chapter_name=chapter_name,
            topic_context=self.topic_context,
        )
        
        try:
            # Call Gemini
            raw_response = await self._call_gemini(prompt)
            
            # Parse response
            entities, relationships = self._parse_extraction_result(
                raw_response,
                article_id,
                article_number,
                law_name,
            )
            
            # Optional: Gleaning (extract more)
            if self.settings.extraction.enable_gleaning and len(entities) < 3:
                gleaning_prompt = prompt + "\n\n" + raw_response + "\n\n" + get_gleaning_prompt()
                gleaning_response = await self._call_gemini(gleaning_prompt)
                
                more_entities, more_relationships = self._parse_extraction_result(
                    gleaning_response,
                    article_id,
                    article_number,
                    law_name,
                )
                
                entities.extend(more_entities)
                relationships.extend(more_relationships)
            
            # Update statistics
            self.stats["successful"] += 1
            self.stats["total_entities"] += len(entities)
            self.stats["total_relationships"] += len(relationships)
            
            # Cache result
            if self.settings.storage.enable_cache:
                self.cache[cache_key] = {
                    "entities": [e.to_dict() for e in entities],
                    "relationships": [r.to_dict() for r in relationships],
                }
            
            processing_time = time.time() - start_time
            
            return ExtractionResult(
                article_id=article_id,
                article_number=article_number,
                law_name=law_name,
                entities=entities,
                relationships=relationships,
                raw_response=raw_response,
                processing_time=processing_time,
            )
            
        except Exception as e:
            self.stats["failed"] += 1
            logger.error(f"Failed to extract from {article_number}: {e}")
            
            return ExtractionResult(
                article_id=article_id,
                article_number=article_number,
                law_name=law_name,
                error=str(e),
                processing_time=time.time() - start_time,
            )
    
    async def extract_from_law_document(
        self,
        law_document: Dict[str, Any],
        progress_callback: Optional[callable] = None
    ) -> List[ExtractionResult]:
        """
        Extract entities and relationships from entire law document.
        
        Args:
            law_document: Parsed law document with chapters and articles
            progress_callback: Optional callback(current, total, article_number)
        
        Returns:
            List of ExtractionResult for each article
        """
        results = []
        law_name = law_document.get("law_metadata", {}).get("law_name", "Unknown")
        
        # Collect all articles
        all_articles = []
        for chapter in law_document.get("chapters", []):
            chapter_name = chapter.get("chapter_name", "")
            for article in chapter.get("articles", []):
                all_articles.append((article, chapter_name))
        
        total = len(all_articles)
        self.stats["total_articles"] += total
        
        logger.info(f"Extracting from {total} articles in {law_name}")
        
        # Process articles with batch size
        batch_size = self.settings.gemini.batch_size
        
        for i in range(0, total, batch_size):
            batch = all_articles[i:i + batch_size]
            
            # Process batch concurrently (but respect rate limits)
            tasks = []
            for article, chapter_name in batch:
                task = self.extract_from_article(article, law_name, chapter_name)
                tasks.append(task)
            
            batch_results = await asyncio.gather(*tasks, return_exceptions=True)
            
            for idx, result in enumerate(batch_results):
                if isinstance(result, Exception):
                    logger.error(f"Extraction failed: {result}")
                    continue
                
                results.append(result)
                
                if progress_callback:
                    progress_callback(i + idx + 1, total, result.article_number)
        
        # Save cache
        self._save_cache()
        
        return results
    
    def merge_duplicate_entities(
        self,
        entities: List[ExtractedEntity]
    ) -> List[ExtractedEntity]:
        """
        Merge duplicate entities based on similarity.
        Similar to LightRAG's approach.
        """
        # Group by entity type and name similarity
        merged = {}
        
        for entity in entities:
            # Normalize name
            name_key = entity.name.lower().strip()
            
            # Check if similar entity exists
            found = False
            for key, existing in merged.items():
                if self._is_similar(name_key, key):
                    # Merge descriptions
                    existing.description = self._merge_descriptions(
                        existing.description,
                        entity.description
                    )
                    found = True
                    break
            
            if not found:
                merged[name_key] = entity
        
        return list(merged.values())
    
    def _is_similar(self, name1: str, name2: str, threshold: float = 0.85) -> bool:
        """Check if two entity names are similar"""
        # Simple character-based similarity
        if name1 == name2:
            return True
        
        # Check if one contains the other
        if name1 in name2 or name2 in name1:
            return True
        
        # Jaccard similarity on words
        words1 = set(name1.split())
        words2 = set(name2.split())
        
        if not words1 or not words2:
            return False
        
        intersection = len(words1 & words2)
        union = len(words1 | words2)
        
        return (intersection / union) >= threshold
    
    def _merge_descriptions(self, desc1: str, desc2: str) -> str:
        """Merge two descriptions"""
        if desc1 == desc2:
            return desc1
        
        if len(desc2) > len(desc1):
            return desc2
        
        return desc1
    
    def get_statistics(self) -> Dict[str, Any]:
        """Get extraction statistics"""
        return {
            **self.stats,
            "cache_size": len(self.cache),
            "success_rate": (
                self.stats["successful"] / max(1, self.stats["total_articles"])
            ) * 100,
        }
    
    def extract(self, text: str) -> ExtractionResult:
        """
        Synchronous wrapper for entity extraction.
        
        Args:
            text: Text content to extract from (includes article metadata)
        
        Returns:
            ExtractionResult with entities and relationships
        """
        import asyncio
        
        # Parse text to get article info
        # Expected format: "Văn bản: ...\nĐiều X: Title\n\nContent"
        lines = text.strip().split("\n")
        
        law_name = ""
        article_number = ""
        article_title = ""
        article_content = text
        
        for line in lines:
            if line.startswith("Văn bản:"):
                law_name = line.replace("Văn bản:", "").strip()
            elif line.startswith("Điều"):
                parts = line.split(":", 1)
                article_number = parts[0].strip()
                article_title = parts[1].strip() if len(parts) > 1 else ""
        
        # Find content after article title
        for i, line in enumerate(lines):
            if line.startswith("Điều"):
                article_content = "\n".join(lines[i+1:]).strip()
                break
        
        article = {
            "article_number": article_number,
            "article_title": article_title,
            "full_content": article_content,
        }
        
        # Run async method - handle both sync and async contexts
        try:
            # Check if there's already a running event loop
            loop = asyncio.get_running_loop()
            # If we're in an async context, create a task and run it
            with concurrent.futures.ThreadPoolExecutor() as pool:
                future = pool.submit(
                    asyncio.run,
                    self.extract_from_article(article, law_name)
                )
                return future.result()
        except RuntimeError:
            # No running loop, create a new one (sync context)
            return asyncio.run(self.extract_from_article(article, law_name))


# Convenience function
async def extract_entities(
    law_document: Dict[str, Any],
    settings: Optional[Settings] = None
) -> List[ExtractionResult]:
    """
    Extract entities from a law document.
    
    Args:
        law_document: Parsed law document
        settings: Optional settings
    
    Returns:
        List of extraction results
    """
    extractor = EntityExtractor(settings)
    return await extractor.extract_from_law_document(law_document)


if __name__ == "__main__":
    # Test
    import asyncio
    
    # Sample article
    sample_article = {
        "article_id": "dieu_5",
        "article_number": "Điều 5",
        "article_title": "Xử phạt người điều khiển xe mô tô",
        "full_content": """Phạt tiền từ 200.000 đồng đến 300.000 đồng đối với người điều khiển xe mô tô, xe gắn máy (kể cả xe máy điện), các loại xe tương tự xe mô tô và các loại xe tương tự xe gắn máy thực hiện một trong các hành vi vi phạm sau đây:
a) Không đội mũ bảo hiểm hoặc đội mũ bảo hiểm không đúng quy cách khi tham gia giao thông;
b) Chở người ngồi trên xe không đội mũ bảo hiểm hoặc đội mũ bảo hiểm không đúng quy cách."""
    }
    
    async def test():
        extractor = EntityExtractor()
        result = await extractor.extract_from_article(
            sample_article,
            "Nghị định 100/2019/NĐ-CP"
        )
        
        print("=" * 60)
        print("EXTRACTION RESULT")
        print("=" * 60)
        print(f"Article: {result.article_number}")
        print(f"Entities: {len(result.entities)}")
        for e in result.entities:
            print(f"  - {e.name} ({e.entity_type}): {e.description[:100]}...")
        
        print(f"\nRelationships: {len(result.relationships)}")
        for r in result.relationships:
            print(f"  - {r.source_entity} --[{r.keywords}]--> {r.target_entity}")
    
    # asyncio.run(test())
    print("EntityExtractor module loaded successfully")
