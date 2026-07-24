"""
Context Retriever for Legal Knowledge Graph
===========================================
Retrieves relevant context from Neo4j (graph) and ChromaDB (vectors)

IMPORTANT - source_ids Format (v2.2+):
======================================
source_ids must include law name to avoid ambiguity.

Format: "Điều X. Article Title - Law Name"

Example:
  ✅ "Điều 64. Xử lý vi phạm - Luật Phòng, chống tham nhũng 2018"
  ❌ "Điều 64. Xử lý vi phạm"  (ambiguous)

This module parses law_name from source_ids using ' - ' separator.
See documents/SOURCE_IDS_FORMAT.md for full specification.
"""

import logging
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional

logger = logging.getLogger(__name__)


@dataclass
class RetrievedEntity:
    """Retrieved entity from knowledge graph"""
    id: str
    name: str
    entity_type: str
    description: str = ""
    source_ids: List[str] = field(default_factory=list)
    similarity: float = 0.0
    
    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "entity_type": self.entity_type,
            "description": self.description,
            "source_ids": self.source_ids,
            "similarity": self.similarity
        }


@dataclass
class RetrievedRelationship:
    """Retrieved relationship from knowledge graph"""
    source_entity: str
    target_entity: str
    relation_type: str
    description: str = ""
    source_ids: List[str] = field(default_factory=list)
    similarity: float = 0.0
    
    def to_dict(self) -> dict:
        return {
            "source_entity": self.source_entity,
            "target_entity": self.target_entity,
            "relation_type": self.relation_type,
            "description": self.description,
            "source_ids": self.source_ids,
            "similarity": self.similarity
        }


@dataclass
class RetrievedArticle:
    """Retrieved article (DIEU_KHOAN) from knowledge graph"""
    id: str
    article_number: str
    article_title: str
    content: str
    law_name: str
    chapter_number: str = ""
    relevance_score: float = 0.0
    issued_date: str = ""  # Ngày ban hành văn bản (YYYY-MM-DD)
    is_amendment: bool = False  # True if this article is from an amendment law
    
    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "article_number": self.article_number,
            "article_title": self.article_title,
            "content": self.content,
            "law_name": self.law_name,
            "chapter_number": self.chapter_number,
            "relevance_score": self.relevance_score,
            "issued_date": self.issued_date,
            "is_amendment": self.is_amendment
        }


@dataclass
class RetrievedContext:
    """Container for all retrieved context"""
    entities: List[RetrievedEntity] = field(default_factory=list)
    relationships: List[RetrievedRelationship] = field(default_factory=list)
    chunks: List[Dict[str, Any]] = field(default_factory=list)
    articles: List[RetrievedArticle] = field(default_factory=list)  # Top relevant articles
    
    def is_empty(self) -> bool:
        return not self.entities and not self.relationships and not self.chunks and not self.articles
    
    def to_dict(self) -> dict:
        return {
            "entities": [e.to_dict() for e in self.entities],
            "relationships": [r.to_dict() for r in self.relationships],
            "chunks": self.chunks,
            "articles": [a.to_dict() for a in self.articles]
        }


class ContextRetriever:
    """
    Retrieves context from Neo4j and ChromaDB.
    
    Supports 3 retrieval modes:
    - LOCAL: Entity-focused (vector search entities → traverse relationships)
    - GLOBAL: Relationship-focused (vector search relationships → get connected entities)
    - HYBRID: Combined (both local and global)
    """
    
    def __init__(
        self,
        neo4j_storage,
        entity_vdb=None,
        relationship_vdb=None,
        top_k: int = 10,
        top_k_articles: int = 10,
        max_hops: int = 1,
        entity_selector_model: str = "gemini-2.5-flash",  # Model for entity selection
        entity_selector_provider=None  # Optional LLM provider for entity selection
    ):
        """
        Initialize context retriever.
        
        Args:
            neo4j_storage: Neo4jStorage instance for graph queries
            entity_vdb: ChromaDB storage for entity embeddings
            relationship_vdb: ChromaDB storage for relationship embeddings
            top_k: Number of results to retrieve from vector search
            top_k_articles: Number of articles (DIEU_KHOAN) to retrieve
            max_hops: Maximum hops for graph traversal (default: 1)
            entity_selector_model: Model for entity selection (from settings.yaml)
            entity_selector_provider: Optional LLM provider for entity selection
        """
        self.neo4j = neo4j_storage
        self.entity_vdb = entity_vdb
        self.relationship_vdb = relationship_vdb
        self.top_k = top_k
        self.top_k_articles = top_k_articles
        self.max_hops = max_hops
        self.entity_selector_model = entity_selector_model
        self.entity_selector_provider = entity_selector_provider
        
        # Cache all entities from Neo4j for entity extraction
        self._all_entities_cache = None
        self._load_all_entities()
        
        # Regenerate dynamic_entity_types.json from current DB
        self._regenerate_dynamic_entity_types()
        
        # Build exact mapping: VAN_BAN_GOC name -> JSON file paths
        # Only load articles from JSON files whose law_name EXACTLY matches a DB law
        self._valid_json_paths = None   # Set of valid JSON file paths (for DB filter)
        self._law_name_to_json_paths = {}  # law_name_lower -> [filepath, ...] (for direct lookup)
        self._build_json_law_map()
        
        # Build law date lookup: law_name -> {issued_date, effective_date}
        self._law_date_map = {}  # law_name_lower -> {"issued_date": "...", "effective_date": "..."}
        self._build_law_date_map()
        
        # Build amendment map: original_law -> [amending_laws]
        # This allows retrieval to automatically fetch articles from amendment laws
        self._amendment_map = {}  # original_law_name_lower -> [{amending_law_name, amending_law_number, json_paths}]
        self._reverse_amendment_map = {}  # amending_law_name_lower -> [original_law_name]
        self._build_amendment_map()
        
        logger.info(f"ContextRetriever initialized (top_k={top_k}, top_k_articles={top_k_articles}, max_hops={max_hops}, entity_selector={entity_selector_model})")
    
    def search_articles_directly(self, keywords: List[str]) -> List[RetrievedArticle]:
        """
        Search articles DIRECTLY from JSON files when keywords contain specific article references.
        
        This is useful when we know exactly which articles to find (e.g., "Điều 117 Bộ luật Dân sự").
        
        Args:
            keywords: Keywords that may contain article references like "Điều 117", "Bộ luật Dân sự"
            
        Returns:
            List of RetrievedArticle directly matched
        """
        import re
        
        articles = []
        
        # Detect target laws from keywords
        target_laws = self._detect_target_laws_from_keywords(keywords)
        
        # Find article number references in keywords
        keywords_str = ' '.join(keywords)
        article_matches = re.findall(r'Điều\s*(\d+)', keywords_str, re.IGNORECASE)
        
        if not article_matches:
            return articles
        
        logger.info(f"Direct article search: articles={article_matches}, target_laws={target_laws}")
        
        for article_num in article_matches:
            article_key = f"Điều {article_num}"
            
            # Try each target law
            for law_hint in (target_laws if target_laws else [None]):
                article_data = self._load_article_content_from_json(
                    article_key,
                    law_name_hint=law_hint
                )
                
                if article_data and article_data.get('content'):
                    articles.append(RetrievedArticle(
                        id=f"DIRECT_{article_key.replace(' ', '_')}",
                        article_number=article_data['article_number'],
                        article_title=article_data['article_title'],
                        content=article_data['content'],
                        law_name=article_data['law_name'],
                        chapter_number=article_data['chapter_number'],
                        relevance_score=100,  # High score for direct matches
                        issued_date=self._lookup_issued_date(article_data['law_name'])
                    ))
                    logger.info(f"✓ Direct match: {article_key} from {article_data['law_name']}")
                    break  # Found for this article
        
        return articles
    
    def search_articles_by_law_name(self, law_name: str, question: str, max_articles: int = 5) -> List[dict]:
        """
        Search for relevant articles from a specific law by law name + question keywords.
        Used when LLM knows the relevant law but not specific article numbers.
        
        Args:
            law_name: Law name hint (e.g., "Luật Giáo dục Đại học", "Luật Giá")
            question: User question for keyword matching
            max_articles: Maximum articles to return
            
        Returns:
            List of dicts with article_number, article_title, content, law_name, chapter_number, score
        """
        import os
        import json as json_lib
        import re
        
        # Step 1: Find matching JSON file(s) using existing law name map
        hint_key = ' '.join(law_name.split()).strip().lower()
        target_files = []
        
        # Direct lookup
        if hint_key in self._law_name_to_json_paths:
            target_files = self._law_name_to_json_paths[hint_key]
        else:
            # Strip law type prefix
            hint_core = re.sub(
                r'^(Luật|Bộ luật|Nghị quyết|Nghị định|Thông tư|Quyết định)\s+',
                '', law_name, count=1, flags=re.IGNORECASE
            ).strip().lower()
            hint_core = ' '.join(hint_core.split())
            
            if hint_core in self._law_name_to_json_paths:
                target_files = self._law_name_to_json_paths[hint_core]
            else:
                # Strip year and parens
                hint_clean = re.sub(r'\s*\(.*?\)', '', hint_core)
                hint_clean = re.sub(r'\s+\d{4}\b', '', hint_clean)
                hint_clean = re.sub(r'\d+[/-]\d+[/-]?\w*', '', hint_clean)
                hint_clean = ' '.join(hint_clean.split()).strip()
                
                if hint_clean and hint_clean in self._law_name_to_json_paths:
                    target_files = self._law_name_to_json_paths[hint_clean]
                else:
                    # Substring match
                    for map_key, paths in self._law_name_to_json_paths.items():
                        if len(map_key) >= 3 and (map_key in (hint_clean or hint_core) or (hint_clean or hint_core) in map_key):
                            target_files = paths
                            break
        
        if not target_files:
            logger.warning(f"search_articles_by_law_name: No JSON files for law '{law_name}'")
            return []
        
        logger.info(f"search_articles_by_law_name: Found {len(target_files)} file(s) for '{law_name}'")
        
        # Step 2: Extract keywords from question
        q_lower = question.lower()
        q_words = set(w for w in re.findall(r'\w+', q_lower) if len(w) > 2)
        stop_words = {
            'của', 'các', 'được', 'trong', 'những', 'theo', 'với', 'cho', 'này',
            'khi', 'là', 'có', 'không', 'về', 'từ', 'đến', 'và', 'hoặc', 'nhưng',
            'một', 'hai', 'ban', 'hành', 'quy', 'định', 'điều', 'khoản', 'luật',
            'nào', 'gì', 'như', 'thế', 'nên', 'cần', 'phải', 'sẽ', 'đã', 'đang',
            'thì', 'mà', 'vì', 'nếu', 'còn', 'cũng', 'rất', 'chỉ', 'đó', 'đây',
        }
        q_words -= stop_words
        
        # Build bigrams from question for compound Vietnamese terms
        # "học phí trường đại học công lập" → ["học phí", "phí trường", "trường đại", "đại học", "học công", "công lập"]
        q_token_list = [w for w in re.findall(r'\w+', q_lower) if len(w) > 1]
        q_bigrams = set()
        for i in range(len(q_token_list) - 1):
            bigram = f"{q_token_list[i]} {q_token_list[i+1]}"
            q_bigrams.add(bigram)
        
        # Step 3: Scan articles and score by keyword relevance
        candidates = []
        
        def score_article(art_title: str, content: str) -> int:
            """Score an article by keyword + bigram matching"""
            text = f"{art_title} {content}".lower()
            title_lower = art_title.lower()
            
            # Unigram score
            score = sum(1 for w in q_words if w in text)
            
            # Title unigram bonus (×2)
            score += sum(2 for w in q_words if w in title_lower)
            
            # Bigram score (higher weight - compound terms are more specific)
            score += sum(5 for bg in q_bigrams if bg in text)
            
            # Title bigram bonus (×3 extra)
            score += sum(8 for bg in q_bigrams if bg in title_lower)
            
            return score
        for filepath in target_files:
            try:
                with open(filepath, 'r', encoding='utf-8') as f:
                    data = json_lib.load(f)
                
                meta = data.get('law_metadata', {})
                file_law_type = (meta.get('law_type', '') or '').strip()
                file_law_number = (meta.get('law_number', '') or '').strip()
                raw_law_name = (meta.get('law_name', '') or '').strip()
                
                if file_law_type and file_law_number:
                    formatted_number = file_law_number.replace('-', '/')
                    file_law_name = f"{file_law_type} {formatted_number} {raw_law_name.lower()}"
                elif file_law_type:
                    file_law_name = f"{file_law_type} {raw_law_name}"
                else:
                    file_law_name = raw_law_name
                
                # Iterate through chapters → articles
                for chapter in data.get('chapters', []):
                    chapter_num = chapter.get('chapter_number', '')
                    for article in chapter.get('articles', []):
                        art_num = str(article.get('article_number', ''))
                        art_title = article.get('article_title', '') or ''
                        content = article.get('full_content', '') or ''
                        
                        score = score_article(art_title, content)
                        
                        if score > 0:
                            candidates.append({
                                'article_number': art_num,
                                'article_title': art_title,
                                'content': content,
                                'law_name': file_law_name,
                                'chapter_number': chapter_num,
                                'score': score
                            })
                
                # Also handle parts → chapters → articles structure
                for part in data.get('parts', []):
                    for chapter in part.get('chapters', []):
                        chapter_num = chapter.get('chapter_number', '')
                        for article in chapter.get('articles', []):
                            art_num = str(article.get('article_number', ''))
                            art_title = article.get('article_title', '') or ''
                            content = article.get('full_content', '') or ''
                            
                            score = score_article(art_title, content)
                            
                            if score > 0:
                                candidates.append({
                                    'article_number': art_num,
                                    'article_title': art_title,
                                    'content': content,
                                    'law_name': file_law_name,
                                    'chapter_number': chapter_num,
                                    'score': score
                                })
                                
            except Exception as e:
                logger.error(f"search_articles_by_law_name: Error reading {filepath}: {e}")
        
        # Sort by score descending, deduplicate by article_number, return top N
        candidates.sort(key=lambda x: x['score'], reverse=True)
        seen_articles = set()
        result = []
        for c in candidates:
            dedup_key = f"{c['article_number']}_{c['law_name']}"
            if dedup_key not in seen_articles:
                seen_articles.add(dedup_key)
                result.append(c)
                if len(result) >= max_articles:
                    break
        
        if result:
            logger.info(f"search_articles_by_law_name: Returning {len(result)} articles (top scores: {[c['score'] for c in result]})")
            for c in result:
                logger.info(f"  → Điều {c['article_number']}: {c['article_title'][:60]} (score={c['score']})")
        
        return result
    
    def retrieve_local(self, keywords: List[str]) -> RetrievedContext:
        """
        LOCAL mode: Entity-focused retrieval.
        
        1. Check if keywords contain explicit law names → direct article search (shortcut)
        2. Extract entities from query by matching with graph entities
        3. Get matched entities from Neo4j
        4. Traverse to get related relationships
        5. Merge shortcut articles with entity-based articles
        
        Args:
            keywords: Low-level keywords (specific entities)
            
        Returns:
            RetrievedContext with entities and their relationships
        """
        import re as _re
        context = RetrievedContext()
        
        if not keywords:
            return context
        
        # P0 FIX: Law-name shortcut — if keywords contain an explicit law name,
        # directly search articles from that law. This bypasses entity selection
        # which may fail to find the right entities for a specific law.
        shortcut_articles = []
        if hasattr(self, '_law_name_to_json_paths') and self._law_name_to_json_paths:
            for kw in keywords:
                kw_normalized = ' '.join(kw.split()).strip().lower()
                # Try exact match first
                matched_key = None
                if kw_normalized in self._law_name_to_json_paths:
                    matched_key = kw_normalized
                else:
                    # Strip law type prefix and try
                    kw_core = _re.sub(
                        r'^(luật|bộ luật|nghị quyết|nghị định|thông tư|quyết định)\s+',
                        '', kw_normalized, count=1
                    ).strip()
                    if kw_core and kw_core in self._law_name_to_json_paths:
                        matched_key = kw_core
                
                if matched_key:
                    logger.info(f"🎯 Law-name shortcut: keyword '{kw}' matches law '{matched_key}' in JSON map")
                    # Use search_articles_by_law_name with the original query keywords as question
                    question_text = ' '.join(keywords)
                    found = self.search_articles_by_law_name(
                        law_name=kw,
                        question=question_text,
                        max_articles=5
                    )
                    for art_data in found:
                        # Normalize score to 0-1 range; raw score can exceed 10 (bigram+title bonus)
                        raw_score = art_data.get('score', 5)
                        normalized_score = min(raw_score / 20.0, 0.95)  # cap at 0.95
                        shortcut_articles.append(RetrievedArticle(
                            id=f"SHORTCUT_{art_data['article_number']}_{art_data.get('law_name', '').replace(' ', '_')}",
                            article_number=f"Điều {art_data['article_number']}",
                            article_title=art_data.get('article_title', ''),
                            content=art_data['content'],
                            law_name=art_data.get('law_name', kw),
                            chapter_number=art_data.get('chapter_number', ''),
                            relevance_score=normalized_score,
                            issued_date=self._lookup_issued_date(art_data.get('law_name', kw))
                        ))
                    if found:
                        logger.info(f"  → Shortcut found {len(found)} articles from '{kw}'")
        
        # Step 1: Extract entities from query by matching with all entities in graph
        # This avoids LLM keyword extraction mismatches (e.g., "làm việc ban đêm" vs "làm việc vào ban đêm")
        raw_entities = self._extract_entities_from_query(keywords)
        
        # P2 FIX: Deduplicate entities with same name but different types
        context.entities = self._deduplicate_entities_by_name(raw_entities)
        
        # Step 4: Get related relationships (1-hop)
        if context.entities:
            entity_names = [e.name for e in context.entities]
            context.relationships = self._get_relationships_for_entities(entity_names)
        
        # Step 5: Get top relevant articles with full content
        if context.entities:
            context.articles = self._get_top_articles_from_entities(context.entities)
        
        # P0 FIX: Merge shortcut articles with entity-based articles (dedup by article_number + law_name)
        if shortcut_articles:
            existing_keys = set(
                (a.article_number, a.law_name) for a in context.articles
            )
            for art in shortcut_articles:
                key = (art.article_number, art.law_name)
                if key not in existing_keys:
                    context.articles.append(art)
                    existing_keys.add(key)
            # Re-sort by relevance score
            context.articles.sort(key=lambda x: x.relevance_score, reverse=True)
            # Cap to top_k_articles
            context.articles = context.articles[:self.top_k_articles]
        
        logger.info(f"LOCAL retrieval: {len(context.entities)} entities, {len(context.relationships)} relationships, {len(context.articles)} articles (shortcut: {len(shortcut_articles)})")
        return context
    
    def retrieve_global(self, keywords: List[str]) -> RetrievedContext:
        """
        GLOBAL mode: Relationship-focused retrieval.
        
        1. Check if keywords contain explicit law names → direct article search (shortcut)
        2. Extract entities from query by matching with graph entities
        3. Get relationships for matched entities from Neo4j
        4. Get entities connected by these relationships
        5. Merge shortcut articles with entity-based articles
        
        Args:
            keywords: High-level keywords (concepts, themes)
            
        Returns:
            RetrievedContext with relationships and connected entities
        """
        import re as _re2
        context = RetrievedContext()
        
        if not keywords:
            return context
        
        # P0 FIX: Law-name shortcut (same as retrieve_local)
        shortcut_articles = []
        if hasattr(self, '_law_name_to_json_paths') and self._law_name_to_json_paths:
            for kw in keywords:
                kw_normalized = ' '.join(kw.split()).strip().lower()
                matched_key = None
                if kw_normalized in self._law_name_to_json_paths:
                    matched_key = kw_normalized
                else:
                    kw_core = _re2.sub(
                        r'^(luật|bộ luật|nghị quyết|nghị định|thông tư|quyết định)\s+',
                        '', kw_normalized, count=1
                    ).strip()
                    if kw_core and kw_core in self._law_name_to_json_paths:
                        matched_key = kw_core
                
                if matched_key:
                    logger.info(f"🎯 [GLOBAL] Law-name shortcut: keyword '{kw}' matches law '{matched_key}'")
                    question_text = ' '.join(keywords)
                    found = self.search_articles_by_law_name(law_name=kw, question=question_text, max_articles=5)
                    for art_data in found:
                        raw_score = art_data.get('score', 5)
                        normalized_score = min(raw_score / 20.0, 0.95)
                        shortcut_articles.append(RetrievedArticle(
                            id=f"SHORTCUT_{art_data['article_number']}_{art_data.get('law_name', '').replace(' ', '_')}",
                            article_number=f"Điều {art_data['article_number']}",
                            article_title=art_data.get('article_title', ''),
                            content=art_data['content'],
                            law_name=art_data.get('law_name', kw),
                            chapter_number=art_data.get('chapter_number', ''),
                            relevance_score=normalized_score,
                            issued_date=self._lookup_issued_date(art_data.get('law_name', kw))
                        ))
                    if found:
                        logger.info(f"  → [GLOBAL] Shortcut found {len(found)} articles from '{kw}'")
        
        # Step 1: Extract entities from query, then get their relationships
        matched_entities = self._extract_entities_from_query(keywords)
        if matched_entities:
            entity_names = [e.name for e in matched_entities]
            context.relationships = self._get_relationships_for_entities(entity_names)
        
        # Step 3: Get connected entities
        if context.relationships:
            entity_names = set()
            for rel in context.relationships:
                entity_names.add(rel.source_entity)
                entity_names.add(rel.target_entity)
            raw_entities = self._get_entities_by_names(list(entity_names))
            
            # P2 FIX: Deduplicate entities with same name but different types
            context.entities = self._deduplicate_entities_by_name(raw_entities)
        
        # Step 4: Get top relevant articles with full content
        if context.entities:
            context.articles = self._get_top_articles_from_entities(context.entities)
        
        # P0 FIX: Merge shortcut articles (dedup by article_number + law_name)
        if shortcut_articles:
            existing_keys = set((a.article_number, a.law_name) for a in context.articles)
            for art in shortcut_articles:
                key = (art.article_number, art.law_name)
                if key not in existing_keys:
                    context.articles.append(art)
                    existing_keys.add(key)
            context.articles.sort(key=lambda x: x.relevance_score, reverse=True)
            context.articles = context.articles[:self.top_k_articles]
        
        logger.info(f"GLOBAL retrieval: {len(context.entities)} entities, {len(context.relationships)} relationships, {len(context.articles)} articles (shortcut: {len(shortcut_articles)})")
        return context
    
    def retrieve_hybrid(self, high_keywords: List[str], low_keywords: List[str]) -> RetrievedContext:
        """
        HYBRID mode: Combined local and global retrieval.
        
        1. Run LOCAL retrieval with low-level keywords
        2. Run GLOBAL retrieval with high-level keywords
        3. Merge results (deduplicate)
        
        Args:
            high_keywords: High-level keywords for GLOBAL
            low_keywords: Low-level keywords for LOCAL
            
        Returns:
            Merged RetrievedContext
        """
        # Run both retrievals
        local_context = self.retrieve_local(low_keywords)
        global_context = self.retrieve_global(high_keywords)
        
        # Merge results
        merged = self._merge_contexts(local_context, global_context)
        
        logger.info(f"HYBRID retrieval: {len(merged.entities)} entities, {len(merged.relationships)} relationships, {len(merged.articles)} articles")
        return merged
    
    # ==================== Vector Search Methods (DISABLED) ====================
    # Vector search via ChromaDB is NOT used in current graph building/query flow.
    # The graph is built and queried using Neo4j directly with keyword matching.
    # ==========================================================================
    
    def _vector_search_entities(self, keywords: List[str]) -> List[str]:
        """Vector search entities in ChromaDB - DISABLED"""
        # if not self.entity_vdb:
        #     logger.debug("No entity VDB configured, skipping vector search")
        #     return []
        # 
        # try:
        #     import asyncio
        #     
        #     # Combine keywords into search query
        #     query_text = " ".join(keywords)
        #     logger.debug(f"Vector searching entities: '{query_text}'")
        #     
        #     # Search entities (ChromaDB async query)
        #     async def search():
        #         results = await self.entity_vdb.query(query_text, top_k=self.top_k)
        #         return results
        #     
        #     results = asyncio.run(search())
        #     
        #     # Extract entity IDs from ChromaDB results
        #     entity_ids = []
        #     for r in results:
        #         # ChromaDB returns {id, similarity, metadata, content}
        #         entity_id = r.get('id') or r.get('metadata', {}).get('entity_id')
        #         if entity_id:
        #             entity_ids.append(entity_id)
        #     
        #     logger.info(f"✓ Vector search found {len(entity_ids)} entities (similarity-ranked)")
        #     return entity_ids
        #     
        # except Exception as e:
        #     logger.warning(f"Vector search entities failed: {e}")
        #     return []
        logger.debug("Vector search disabled - using Neo4j text search only")
        return []
    
    def _vector_search_relationships(self, keywords: List[str]) -> List[RetrievedRelationship]:
        """Vector search relationships in ChromaDB - DISABLED"""
        # if not self.relationship_vdb:
        #     logger.debug("No relationship VDB configured, skipping vector search")
        #     return []
        # 
        # try:
        #     import asyncio
        #     
        #     query_text = " ".join(keywords)
        #     logger.debug(f"Vector searching relationships: '{query_text}'")
        #     
        #     async def search():
        #         results = await self.relationship_vdb.query(query_text, top_k=self.top_k)
        #         return results
        #     
        #     results = asyncio.run(search())
        #     
        #     # Convert ChromaDB results to RetrievedRelationship
        #     relationships = []
        #     for r in results:
        #         metadata = r.get('metadata', {})
        #         relationships.append(RetrievedRelationship(
        #             source_entity=metadata.get('source_entity', ''),
        #             target_entity=metadata.get('target_entity', ''),
        #             relation_type=metadata.get('relation_type', ''),
        #             description=r.get('content', metadata.get('description', '')),
        #             source_ids=metadata.get('source_ids', []),
        #             similarity=r.get('similarity', 0.0)
        #         ))
        #     
        #     logger.info(f"✓ Vector search found {len(relationships)} relationships (similarity-ranked)")
        #     return relationships
        #     
        # except Exception as e:
        #     logger.warning(f"Vector search relationships failed: {e}")
        #     return []
        logger.debug("Vector search disabled - using Neo4j text search only")
        return []
    
    # ==================== Entity Loading and Extraction ====================
    
    def _load_all_entities(self):
        """
        Load all entities from Neo4j into memory cache.
        This enables direct entity extraction from queries without LLM keyword extraction.
        
        Filter out structural entities (CHUONG, VAN_BAN_GOC) and keep only content entities.
        """
        try:
            with self.neo4j.driver.session() as session:
                query = """
                MATCH (n:Entity_legal_vn)
                WHERE n.entity_type IS NOT NULL 
                  AND n.entity_type <> 'CHUONG' 
                  AND n.entity_type <> 'VAN_BAN_GOC'
                  AND n.entity_type <> 'VAN_BAN_PHAM_LUAT'
                RETURN n.id as id, n.name as name, n.entity_type as entity_type,
                       coalesce(n.description, '') as description,
                       coalesce(n.source_ids, []) as source_ids
                """
                result = session.run(query)
                
                self._all_entities_cache = []
                for record in result:
                    self._all_entities_cache.append({
                        'id': record['id'],
                        'name': record['name'],
                        'name_lower': record['name'].lower(),
                        'entity_type': record['entity_type'] or 'UNKNOWN',
                        'description': record['description'],
                        'source_ids': record['source_ids']
                    })
                
                logger.info(f"✓ Loaded {len(self._all_entities_cache)} entities into cache (filtered: no CHUONG, VAN_BAN_GOC)")
                
        except Exception as e:
            logger.warning(f"Failed to load all entities: {e}")
            self._all_entities_cache = []
    
    def _regenerate_dynamic_entity_types(self):
        """
        Regenerate dynamic_entity_types.json from current DB's actual entity types.
        This ensures the entity types config matches the current DB, not a stale cache.
        
        Also stores the current DB URI so we can detect DB changes on next startup.
        """
        try:
            if not self._all_entities_cache:
                return
            
            from config.entity_types import DYNAMIC_TYPES_FILE, save_dynamic_entity_types, load_dynamic_entity_types
            from config.entity_types import EntityType
            
            # Step 1: Delete stale config BEFORE regeneration
            # This prevents any code from using old entity types during startup
            import os
            if DYNAMIC_TYPES_FILE.exists():
                os.remove(DYNAMIC_TYPES_FILE)
                logger.info(f"🗑️ Deleted stale dynamic_entity_types.json")
            
            # Step 2: Collect unique entity types from current DB entities
            db_entity_types = set()
            for entity in self._all_entities_cache:
                et = entity.get('entity_type', '')
                if et and et not in ('UNKNOWN', 'CHUONG', 'VAN_BAN_GOC', 'VAN_BAN_PHAM_LUAT'):
                    db_entity_types.add(et)
            
            # Step 3: Filter to only types not in the base EntityType enum
            base_types = {e.value for e in EntityType}
            dynamic_only = db_entity_types - base_types
            
            # Step 4: Save with DB URI for change detection
            save_dynamic_entity_types(dynamic_only)
            
            # Step 5: Reload globally so all code uses fresh types
            load_dynamic_entity_types()
            
            logger.info(f"✓ Regenerated dynamic_entity_types.json from current DB: {len(dynamic_only)} dynamic types")
            
        except Exception as e:
            logger.warning(f"Failed to regenerate dynamic entity types: {e}")
    
    def _build_json_law_map(self):
        """
        Build EXACT mapping between VAN_BAN_GOC names in DB and JSON file paths.
        
        Strategy:
        1. Load VAN_BAN_GOC names from Neo4j
        2. Strip type prefix (Luật/Nghị quyết/etc.) to get core law name
        3. Scan all JSON files, get law_name from metadata
        4. Match: core_name == json_law_name (case-insensitive, whitespace-normalized)
        5. Build whitelist of valid JSON file paths
        
        This ensures ONLY articles from laws in the current DB are loaded.
        No fuzzy/keyword matching - exact name matching only.
        """
        import os
        import json as json_lib
        import re
        
        # Step 1: Load VAN_BAN_GOC names from Neo4j
        db_laws = []
        try:
            with self.neo4j.driver.session() as session:
                result = session.run('MATCH (v:VAN_BAN_GOC) RETURN v.name as name')
                db_laws = [r['name'] for r in result if r['name']]
        except Exception as e:
            logger.warning(f"Failed to load VAN_BAN_GOC: {e}")
        
        if not db_laws:
            logger.warning("⚠️ No VAN_BAN_GOC found in DB - allowing ALL JSON files (fallback)")
            self._valid_json_paths = None  # None = allow all
            return
        
        logger.info(f"📋 Found {len(db_laws)} VAN_BAN_GOC in Neo4j DB")
        
        # Step 2: Extract core names from DB laws (strip type prefix)
        def normalize_ws(s):
            """Normalize whitespace: collapse newlines/spaces into single space"""
            return ' '.join(s.split()).strip()
        
        db_core_names = {}  # core_name_lower_normalized -> db_law_name_original
        for db_law in db_laws:
            core = re.sub(
                r'^(Luật|Bộ luật|Nghị quyết|Nghị định|Thông tư|Quyết định)\s+',
                '', db_law, count=1, flags=re.IGNORECASE
            )
            core_key = normalize_ws(core).lower()
            db_core_names[core_key] = db_law
            logger.info(f"  📋 DB law: [{db_law}] -> core: [{core_key}]")
        
        # Step 3: Scan all JSON files and build maps
        base_dir = os.path.dirname(os.path.dirname(__file__))
        inputs_dirs = [
            os.path.join(base_dir, 'data', 'inputs'),
            os.path.join(base_dir, 'data', 'inputs-append')
        ]
        
        self._valid_json_paths = set()
        self._law_name_to_json_paths = {}  # law_name_lower -> [filepath, ...] (ONLY graph-matched files)
        self._law_number_to_json_paths = {}  # normalized_law_number -> [filepath, ...] (ONLY graph-matched files)
        
        skipped_count = 0
        
        for inputs_dir in inputs_dirs:
            if not os.path.exists(inputs_dir):
                continue
            for filename in os.listdir(inputs_dir):
                if not filename.endswith('.json') or filename.startswith('_') or filename == 'test_5_dieu.json':
                    continue
                filepath = os.path.join(inputs_dir, filename)
                try:
                    with open(filepath, 'r', encoding='utf-8') as f:
                        data = json_lib.load(f)
                    meta = data.get('law_metadata', {})
                    json_law_name = (meta.get('law_name', '') or '').strip()
                    json_law_number = (meta.get('law_number', '') or '').strip()
                    if not json_law_name:
                        continue
                    
                    json_law_key = normalize_ws(json_law_name).lower()
                    json_law_type = (meta.get('law_type', '') or '').strip()
                    
                    # Step 4: Check EXACT match against any DB VAN_BAN_GOC core name
                    # ONLY add to lookup maps if the file matches a law in the graph.
                    # This ensures queries NEVER return articles from laws not in Neo4j.
                    matched_db_law = None
                    for core_key, db_law_name in db_core_names.items():
                        if core_key == json_law_key:
                            matched_db_law = db_law_name
                            break
                    
                    if matched_db_law:
                        self._valid_json_paths.add(filepath)
                        
                        # Store in law_name -> paths map (for direct lookup by hint)
                        if json_law_key not in self._law_name_to_json_paths:
                            self._law_name_to_json_paths[json_law_key] = []
                        self._law_name_to_json_paths[json_law_key].append(filepath)
                        
                        # Also store composite key: "luật giáo dục đại học" (type + name)
                        if json_law_type:
                            composite_key = normalize_ws(f"{json_law_type} {json_law_name}").lower()
                            if composite_key not in self._law_name_to_json_paths:
                                self._law_name_to_json_paths[composite_key] = []
                            self._law_name_to_json_paths[composite_key].append(filepath)
                        
                        # Store in law_number -> paths map (e.g. "81/2021/nđ-cp" -> filepath)
                        if json_law_number:
                            num_key = json_law_number.replace('-', '/').lower()
                            if num_key not in self._law_number_to_json_paths:
                                self._law_number_to_json_paths[num_key] = []
                            self._law_number_to_json_paths[num_key].append(filepath)
                        
                        logger.info(f"  ✅ {filename} -> '{json_law_name}' MATCHES DB law '{matched_db_law}'")
                    else:
                        skipped_count += 1
                        logger.debug(f"  ⏭️ {filename} -> '{json_law_name}' NOT in graph DB, excluded from query")
                    
                except Exception as e:
                    logger.debug(f"Error reading {filename}: {e}")
        
        logger.info(f"✓ Built JSON law map: {len(self._valid_json_paths)} valid files for {len(db_laws)} DB laws ({skipped_count} files excluded - not in graph)")
        logger.info(f"  Total law_name entries in map: {len(self._law_name_to_json_paths)}")
        
        # Log unmatched DB laws
        matched_cores = set()
        for core_key in db_core_names:
            if core_key in self._law_name_to_json_paths:
                matched_cores.add(core_key)
        unmatched = set(db_core_names.keys()) - matched_cores
        if unmatched:
            for core_key in unmatched:
                logger.warning(f"  ⚠️ DB law '{db_core_names[core_key]}' has NO matching JSON file (core: '{core_key}')")
    
    def _build_amendment_map(self):
        """
        Build amendment map: original_law -> [amending_laws].
        
        Scans metadata files for laws whose law_name contains amendment keywords
        ("sửa đổi", "bổ sung", "thay thế", "bãi bỏ") and extracts target laws.
        
        Strategies:
        1. Extract law_number from law_name → match to existing law by number
        2. Extract target law name → match to existing law by name
        
        Result:
        - _amendment_map: {original_law_core_key: [{amending_law_name, amending_law_number, json_paths}]}
        - _reverse_amendment_map: {amending_law_core_key: [original_law_core_key]}
        """
        import os
        import json as json_lib
        import re
        
        self._amendment_map = {}
        self._reverse_amendment_map = {}
        
        base_dir = os.path.dirname(os.path.dirname(__file__))
        meta_dir = os.path.join(base_dir, 'data', 'metadata')
        
        if not os.path.exists(meta_dir):
            logger.warning("No metadata directory found — cannot build amendment map")
            return
        
        # Build law_number -> core_name_key lookup from JSON files
        law_number_to_core_key = {}  # normalized_number -> core_name key in _law_name_to_json_paths
        inputs_dirs = [
            os.path.join(base_dir, 'data', 'inputs'),
            os.path.join(base_dir, 'data', 'inputs-append')
        ]
        for inputs_dir in inputs_dirs:
            if not os.path.exists(inputs_dir):
                continue
            for filename in os.listdir(inputs_dir):
                if not filename.endswith('.json'):
                    continue
                filepath = os.path.join(inputs_dir, filename)
                try:
                    with open(filepath, 'r', encoding='utf-8') as f:
                        data = json_lib.load(f)
                    meta = data.get('law_metadata', {})
                    num = (meta.get('law_number', '') or '').strip()
                    name = (meta.get('law_name', '') or '').strip()
                    if num and name:
                        num_normalized = num.replace('-', '/').replace(' ', '').lower()
                        name_lower = ' '.join(name.split()).lower()
                        # Find the core key that maps in our _law_name_to_json_paths
                        if name_lower in self._law_name_to_json_paths:
                            law_number_to_core_key[num_normalized] = name_lower
                        else:
                            # Try stripping type prefix
                            core = re.sub(
                                r'^(luật|bộ luật|nghị quyết|nghị định|thông tư|quyết định)\s+',
                                '', name_lower, count=1
                            ).strip()
                            if core in self._law_name_to_json_paths:
                                law_number_to_core_key[num_normalized] = core
                except Exception:
                    pass
        
        amendment_count = 0
        
        for filename in os.listdir(meta_dir):
            if not filename.endswith('.meta.json'):
                continue
            try:
                with open(os.path.join(meta_dir, filename), 'r', encoding='utf-8') as f:
                    data = json_lib.load(f)
                m = data.get('metadata', {})
                law_name = (m.get('law_name', '') or '').strip()
                law_number = (m.get('law_number', '') or '').strip()
                law_type = (m.get('law_type', '') or '').strip()
                
                if not law_name:
                    continue
                
                ln_lower = law_name.lower()
                is_amendment = any(kw in ln_lower for kw in ['sửa đổi', 'bổ sung', 'thay thế', 'bãi bỏ'])
                if not is_amendment:
                    continue
                
                # Build the amending law's core key (for finding its JSON paths)
                amending_full = f"{law_type} {law_name}".strip() if law_type else law_name
                amending_name_lower = ' '.join(law_name.split()).lower()
                # Find core key for the amending law in our map
                amending_core_key = None
                if amending_name_lower in self._law_name_to_json_paths:
                    amending_core_key = amending_name_lower
                else:
                    amending_core = re.sub(
                        r'^(luật|bộ luật|nghị quyết|nghị định|thông tư|quyết định)\s+',
                        '', amending_name_lower, count=1
                    ).strip()
                    if amending_core in self._law_name_to_json_paths:
                        amending_core_key = amending_core
                
                own_num_normalized = law_number.replace('-', '/').replace(' ', '').lower() if law_number else ''
                
                targets_found = []
                
                # Strategy 1: Extract target law_numbers from law_name
                target_numbers = re.findall(r'(?:số\s+)?(\d+[/-]\d{4}[/-][\w-]+)', law_name)
                for tn in target_numbers:
                    tn_normalized = tn.replace('-', '/').replace(' ', '').lower()
                    if tn_normalized == own_num_normalized:
                        continue  # Skip self-reference
                    target_core_key = law_number_to_core_key.get(tn_normalized)
                    if target_core_key:
                        targets_found.append(target_core_key)
                
                # Strategy 2: Extract target law name from text
                if not targets_found:
                    # Pattern: "...của Luật Giáo dục đại học" or "...kèm theo Nghị định..."
                    name_patterns = [
                        r'(?:của|kèm theo)\s+((?:Luật|Bộ luật|Nghị định|Thông tư|Quyết định)\s+[^,;(]+?)(?:\s+ngày|\s+số|\s*$)',
                        r'(?:của|kèm theo)\s+((?:Luật|Bộ luật|Nghị định|Thông tư|Quyết định)\s+[^,;(]+?)(?:,|\s+và)',
                    ]
                    for pattern in name_patterns:
                        name_match = re.search(pattern, law_name, re.IGNORECASE)
                        if name_match:
                            target_name_raw = name_match.group(1).strip()
                            target_core = re.sub(
                                r'^(Luật|Bộ luật|Nghị quyết|Nghị định|Thông tư|Quyết định)\s+',
                                '', target_name_raw, count=1, flags=re.IGNORECASE
                            ).strip().lower()
                            
                            # Exact match
                            if target_core in self._law_name_to_json_paths:
                                targets_found.append(target_core)
                                break
                            
                            # Substring match (for partial names)
                            for map_key in self._law_name_to_json_paths:
                                if target_core in map_key and 'sửa đổi' not in map_key:
                                    targets_found.append(map_key)
                                    break
                            if targets_found:
                                break
                
                # Register in amendment map
                for target_key in targets_found:
                    if target_key not in self._amendment_map:
                        self._amendment_map[target_key] = []
                    
                    amending_paths = self._law_name_to_json_paths.get(amending_core_key, []) if amending_core_key else []
                    
                    # Avoid duplicates
                    existing_nums = {entry.get('amending_law_number', '') for entry in self._amendment_map[target_key]}
                    if law_number in existing_nums:
                        continue
                    
                    self._amendment_map[target_key].append({
                        'amending_law_name': amending_full,
                        'amending_law_number': law_number,
                        'json_paths': amending_paths,
                        'amending_core_key': amending_core_key,
                    })
                    
                    # Reverse map
                    if amending_core_key:
                        if amending_core_key not in self._reverse_amendment_map:
                            self._reverse_amendment_map[amending_core_key] = []
                        self._reverse_amendment_map[amending_core_key].append(target_key)
                    
                    amendment_count += 1
                    logger.info(f"  🔗 Amendment: [{amending_full}] SỬA ĐỔI [{target_key}]")
                    
            except Exception as e:
                logger.debug(f"Error reading metadata {filename}: {e}")
        
        logger.info(f"✓ Built amendment map: {amendment_count} amendment links, {len(self._amendment_map)} amended laws")
    
    def _get_amendment_laws(self, law_name: str) -> list:
        """
        Get list of amending laws for a given original law name.
        Returns list of dicts with amending_law_name, amending_law_number, json_paths, amending_core_key.
        
        Handles various law_name formats:
        - "Luật Giáo dục đại học" → key: "giáo dục đại học"
        - "Luật 08/2012/QH13 giáo dục đại học" → strip number → "giáo dục đại học"
        """
        if not self._amendment_map:
            return []
        
        import re
        law_lower = ' '.join(law_name.split()).lower()
        
        # Direct match
        if law_lower in self._amendment_map:
            return self._amendment_map[law_lower]
        
        # Strip type prefix
        core = re.sub(
            r'^(luật|bộ luật|nghị quyết|nghị định|thông tư|quyết định)\s+',
            '', law_lower, count=1
        ).strip()
        if core in self._amendment_map:
            return self._amendment_map[core]
        
        # Strip law_number prefix (e.g., "08/2012/qh13 giáo dục đại học" → "giáo dục đại học")
        core_no_num = re.sub(r'^\d+[/-]\d{4}[/-][\w-]+\s+', '', core).strip()
        if core_no_num and core_no_num in self._amendment_map:
            return self._amendment_map[core_no_num]
        
        # Bidirectional substring match
        search_terms = [t for t in [core, core_no_num] if t and len(t) >= 5]
        for key in self._amendment_map:
            for term in search_terms:
                if term in key or key in term:
                    return self._amendment_map[key]
        
        return []
    
    def _extract_relevant_amendment_sections(self, content: str, article_nums: set) -> str:
        """
        Extract sections from a large umbrella amendment article (e.g., Điều 1)
        that relate to specific article numbers from the original law.
        
        Amendment laws typically structure Điều 1 as numbered paragraphs:
        "33. Sửa đổi, bổ sung Điều 65 như sau:
         "Điều 65. Học phí và khoản thu dịch vụ khác
         1. Học phí là khoản tiền ...
         2. Cơ sở giáo dục đại học công lập ..."
        "34. Sửa đổi, bổ sung Điều 66 như sau: ..."
        
        This method splits by major modification headers and extracts
        complete sections (including sub-items) for target articles.
        
        Args:
            content: Full text of the umbrella article
            article_nums: Set of article numbers found in original law (e.g., {"65", "4"})
            
        Returns:
            Trimmed content with only relevant sections, or empty string if
            no relevant sections found (signaling caller should skip).
        """
        import re
        
        if not article_nums:
            return content
        
        # Build regex patterns for target articles
        target_patterns = [rf'Điều\s+{num}\b' for num in article_nums]
        
        # Strategy 1: Split by major modification headers
        # Pattern: "\n{number}. Sửa đổi" or "\n{number}. Bổ sung" or "\n{number}. Thay thế" or "\n{number}. Bãi bỏ"
        major_split = re.split(
            r'(?=\n\d+\.\s+(?:Sửa đổi|Bổ sung|Thay thế|Bãi bỏ))',
            content
        )
        
        if len(major_split) > 2:
            # Successfully split by major headers
            relevant_sections = []
            header = ""
            
            for i, section in enumerate(major_split):
                if i == 0 and len(section) < 500:
                    header = section
                    continue
                
                # Check if this major section mentions any target article
                for pattern in target_patterns:
                    if re.search(pattern, section, re.IGNORECASE):
                        relevant_sections.append(section.strip())
                        break
            
            if relevant_sections:
                result_parts = []
                if header:
                    result_parts.append(header.strip())
                result_parts.append(f"\n[Các phần sửa đổi liên quan đến Điều {', '.join(sorted(article_nums))}:]")
                result_parts.extend(relevant_sections)
                return '\n\n'.join(result_parts)
            else:
                # Split succeeded but no sections matched — definitively irrelevant
                logger.debug(f"  Amendment article has {len(major_split)} major sections but none mention Điều {', '.join(sorted(article_nums))} — skipping")
                return ""
        
        # Strategy 2: Fallback — split by numbered items, but use proximity matching
        # When a section mentions a target article, also include subsequent sections
        # until the next modification header
        sections = re.split(r'(?=\n\d+\.\s)', content)
        
        if len(sections) <= 1:
            sections = re.split(r'\n\n+', content)
        
        if len(sections) <= 3:
            # Can't parse reliably, return original
            return content
        
        relevant_sections = []
        header = ""
        capturing = False  # When True, capture subsequent sub-sections
        
        for i, section in enumerate(sections):
            if i == 0 and len(section) < 500:
                header = section
                continue
            
            # Check if this starts a new major modification (stops capturing)
            if re.match(r'\s*\n?\d+\.\s+(?:Sửa đổi|Bổ sung|Thay thế|Bãi bỏ)', section):
                capturing = False
            
            # Check if this section mentions any target article
            matched = False
            for pattern in target_patterns:
                if re.search(pattern, section, re.IGNORECASE):
                    matched = True
                    capturing = True
                    break
            
            if matched or capturing:
                relevant_sections.append(section.strip())
        
        if relevant_sections:
            result_parts = []
            if header:
                result_parts.append(header.strip())
            result_parts.append(f"\n[Các phần sửa đổi liên quan đến Điều {', '.join(sorted(article_nums))}:]")
            result_parts.extend(relevant_sections)
            return '\n\n'.join(result_parts)
        
        # No relevant sections found
        logger.debug(f"  Amendment article has {len(sections)} sections but none mention Điều {', '.join(sorted(article_nums))} — skipping")
        return ""

    def _build_law_date_map(self):
        """
        Build lookup: law_name -> {issued_date, effective_date} from metadata files.
        
        Sources (in priority order):
        1. data/metadata/*.meta.json (richest metadata from vbpl.vn)
        2. data/inputs-append/*.json → law_metadata (for older files without .meta.json)
        
        If issued_date is empty, tries to extract year from law_number (e.g. "45/2019/QH14" → "2019-01-01").
        
        Stores multiple key variants (law_name, "law_type law_name", stripped prefix)
        so lookup from different formats all resolve correctly.
        """
        import os
        import json as json_lib
        import re
        
        base_dir = os.path.dirname(os.path.dirname(__file__))
        
        def normalize_ws(s):
            return ' '.join(s.split()).strip()
        
        def extract_year_from_law_number(law_number):
            """Extract year from law_number like '45/2019/QH14' → '2019-01-01'"""
            if not law_number:
                return ""
            m = re.search(r'/(\d{4})/', law_number)
            if m:
                return f"{m.group(1)}-01-01"
            m = re.search(r'-(\d{4})-', law_number)
            if m:
                return f"{m.group(1)}-01-01"
            return ""
        
        def store_date_entry(law_name, law_type, issued_date, effective_date, law_number=""):
            """Store date info under multiple key variants"""
            if not law_name:
                return
            
            # Fallback: extract year from law_number if issued_date is empty
            if not issued_date and law_number:
                issued_date = extract_year_from_law_number(law_number)
            
            date_info = {
                "issued_date": issued_date,
                "effective_date": effective_date
            }
            
            keys = set()
            name_lower = normalize_ws(law_name).lower()
            keys.add(name_lower)
            if law_type:
                keys.add(normalize_ws(f"{law_type} {law_name}").lower())
                stripped = re.sub(
                    r'^(Luật|Bộ luật|Nghị quyết|Nghị định|Thông tư|Quyết định)\s+',
                    '', law_name, count=1, flags=re.IGNORECASE
                ).strip()
                if stripped:
                    keys.add(normalize_ws(stripped).lower())
            
            for key in keys:
                if key in self._law_date_map:
                    existing = self._law_date_map[key].get('issued_date', '')
                    if issued_date and issued_date > existing:
                        self._law_date_map[key] = date_info
                else:
                    self._law_date_map[key] = date_info
        
        count = 0
        
        # Source 1: data/metadata/*.meta.json (primary, most complete)
        metadata_dir = os.path.join(base_dir, 'data', 'metadata')
        if os.path.exists(metadata_dir):
            for filename in os.listdir(metadata_dir):
                if not filename.endswith('.meta.json'):
                    continue
                filepath = os.path.join(metadata_dir, filename)
                try:
                    with open(filepath, 'r', encoding='utf-8') as f:
                        data = json_lib.load(f)
                    meta = data.get('metadata', {})
                    store_date_entry(
                        law_name=(meta.get('law_name', '') or '').strip(),
                        law_type=(meta.get('law_type', '') or '').strip(),
                        issued_date=(meta.get('issued_date', '') or '').strip(),
                        effective_date=(meta.get('effective_date', '') or '').strip(),
                        law_number=(meta.get('law_number', '') or '').strip()
                    )
                    count += 1
                except Exception as e:
                    logger.debug(f"Error reading metadata {filename}: {e}")
        
        # Source 2: data/inputs-append/*.json (fallback for older files)
        for subdir in ['inputs', 'inputs-append']:
            inputs_dir = os.path.join(base_dir, 'data', subdir)
            if not os.path.exists(inputs_dir):
                continue
            for filename in os.listdir(inputs_dir):
                if not filename.endswith('.json') or filename.startswith('_'):
                    continue
                filepath = os.path.join(inputs_dir, filename)
                try:
                    with open(filepath, 'r', encoding='utf-8') as f:
                        data = json_lib.load(f)
                    meta = data.get('law_metadata', {})
                    law_name = (meta.get('law_name', '') or '').strip()
                    if not law_name:
                        continue
                    store_date_entry(
                        law_name=law_name,
                        law_type=(meta.get('law_type', '') or '').strip(),
                        issued_date=(meta.get('issued_date', '') or '').strip(),
                        effective_date=(meta.get('effective_date', '') or '').strip(),
                        law_number=(meta.get('law_number', '') or '').strip()
                    )
                except Exception as e:
                    logger.debug(f"Error reading {subdir}/{filename}: {e}")
        
        logger.info(f"✓ Built law date map: {count} metadata files + inputs → {len(self._law_date_map)} lookup entries")
    
    def _lookup_issued_date(self, law_name: str) -> str:
        """
        Look up issued_date for a law_name from the date map.
        Tries multiple normalization strategies. Skips entries with empty dates
        and continues looking for a non-empty match.
        
        Returns issued_date string (YYYY-MM-DD) or empty string.
        """
        import re
        
        if not law_name or not self._law_date_map:
            return ""
        
        def normalize_ws(s):
            return ' '.join(s.split()).strip()
        
        def get_date(key):
            """Get issued_date from map, return empty string if not found or empty"""
            entry = self._law_date_map.get(key)
            if entry:
                return entry.get('issued_date', '')
            return None  # None means key not found, "" means found but empty
        
        law_key = normalize_ws(law_name).lower()
        
        # Strategy 1: Direct lookup
        result = get_date(law_key)
        if result:  # non-empty string
            return result
        
        # Strategy 2: Strip type prefix and try
        stripped = re.sub(
            r'^(luật|bộ luật|nghị quyết|nghị định|thông tư|quyết định)\s+',
            '', law_key, count=1, flags=re.IGNORECASE
        ).strip()
        if stripped and stripped != law_key:
            result = get_date(stripped)
            if result:
                return result
        
        # Strategy 3: Add common type prefixes and try
        for prefix in ['luật', 'bộ luật', 'nghị định', 'thông tư', 'nghị quyết', 'quyết định']:
            composite = f"{prefix} {law_key}"
            result = get_date(composite)
            if result:
                return result
            if stripped and stripped != law_key:
                composite = f"{prefix} {stripped}"
                result = get_date(composite)
                if result:
                    return result
        
        # Strategy 4: Fuzzy substring match (prefer entries with non-empty dates)
        best_date = ""
        best_len_diff = 999
        for k, v in self._law_date_map.items():
            if law_key in k or k in law_key:
                d = v.get('issued_date', '')
                if d:
                    len_diff = abs(len(k) - len(law_key))
                    if len_diff < best_len_diff:
                        best_date = d
                        best_len_diff = len_diff
        
        return best_date
    
    def _extract_entities_from_query(self, keywords: List[str]) -> List[RetrievedEntity]:
        """
        Extract entities from query by using LLM to select relevant entities.
        
        Strategy:
        1. Load all entities from graph (cached)
        2. Pass entity list + query to Gemini LLM
        3. LLM selects entities relevant to the query
        4. Return selected entities
        
        This avoids keyword extraction mismatches by letting LLM do semantic matching.
        
        Args:
            keywords: Keywords from query (used to construct full query text)
            
        Returns:
            List of RetrievedEntity selected by LLM
        """
        if not self._all_entities_cache:
            logger.warning("Entity cache is empty, loading...")
            self._load_all_entities()
        
        if not self._all_entities_cache:
            return []
        
        # Use LLM to extract relevant entities — no fallback in dev mode
        return self._llm_entity_extraction(keywords)
    
    def _llm_entity_extraction(self, keywords: List[str]) -> List[RetrievedEntity]:
        """
        Use Gemini LLM to extract relevant entities from the full entity list.
        
        Args:
            keywords: Keywords from user query
            
        Returns:
            List of RetrievedEntity selected by LLM
        """
        import os
        import json
        
        # Configure Gemini — use new API for gemini-2.5+/3+ models
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise RuntimeError("GEMINI_API_KEY not found in environment — entity extraction requires LLM")
        
        _use_new_api = False
        try:
            from google import genai as _new_genai
            from google.genai import types as _genai_types
            _use_new_api = ("gemini-2.5" in self.entity_selector_model.lower() or "gemini-3" in self.entity_selector_model.lower())
        except ImportError:
            _new_genai = None
            _genai_types = None
        
        if _use_new_api:
            _client = _new_genai.Client(api_key=api_key)
        else:
            import google.generativeai as genai
            genai.configure(api_key=api_key)
            _legacy_model = genai.GenerativeModel(self.entity_selector_model)
        
        # Construct query text
        query_text = " ".join(keywords)
        
        # Pre-filter entities using text matching before sending to LLM
        # P0 FIX: Score-based pre-filter — entities from explicitly named laws rank higher
        scored_entities = []  # (entity, score)
        keywords_lower = [k.lower() for k in keywords]
        
        for entity in self._all_entities_cache:
            entity_name_lower = entity['name'].lower()
            entity_desc_lower = (entity.get('description', '') or '').lower()
            source_ids_str = ' '.join(entity.get('source_ids', [])).lower()
            
            # Score: how many keywords match, and where
            match_score = 0
            for kw in keywords_lower:
                if kw in entity_name_lower:
                    match_score += 3  # Name match = strongest signal
                if kw in entity_desc_lower:
                    match_score += 1
                if kw in source_ids_str:
                    match_score += 2  # Source_ids match = strong (identifies which law)
            
            if match_score > 0:
                scored_entities.append((entity, match_score))
        
        # Sort by score descending — entities most relevant to the keywords come first
        scored_entities.sort(key=lambda x: x[1], reverse=True)
        filtered_entities = [e for e, _ in scored_entities]
        
        # If too few matches, add some based on entity type relevance
        if len(filtered_entities) < 50:
            # Add entities with common legal types
            filtered_set = set(id(e) for e in filtered_entities)
            legal_types = ['QUY_DINH', 'DIEU_KHOAN', 'QUYEN', 'NGHIA_VU', 'CHE_DO', 'THOI_HAN']
            for entity in self._all_entities_cache:
                if entity['entity_type'] in legal_types and id(entity) not in filtered_set:
                    filtered_entities.append(entity)
                    filtered_set.add(id(entity))
                    if len(filtered_entities) >= 200:
                        break
        
        # Cap at reasonable size for LLM
        max_entities = 800
        if len(filtered_entities) > max_entities:
            filtered_entities = filtered_entities[:max_entities]
        
        logger.info(f"Pre-filtered to {len(filtered_entities)} entities from {len(self._all_entities_cache)} total (keywords: {keywords})")
        if scored_entities:
            top5 = scored_entities[:5]
            logger.info(f"  Top 5 scored entities: {[(e['name'], s) for e, s in top5]}")
        
        # P0 FIX: Format entities with law grouping — group by source law for clearer LLM selection
        # Extract law name from source_ids for each entity
        def _get_primary_law(entity):
            """Extract primary law name from entity source_ids"""
            for sid in entity.get('source_ids', []):
                if ' - ' in sid:
                    return sid.rsplit(' - ', 1)[1].strip()
            return 'Khác'
        
        # Group entities by law and format
        from collections import defaultdict
        law_groups = defaultdict(list)
        for e in filtered_entities:
            law = _get_primary_law(e)
            law_groups[law].append(e)
        
        # Build formatted string with law grouping headers
        entity_list_parts = []
        for law_name_group, entities_in_law in law_groups.items():
            entity_list_parts.append(f"\n### Từ văn bản: {law_name_group}")
            for e in entities_in_law:
                refs_str = ', '.join(e['source_ids'][:2]) if e['source_ids'] else 'N/A'
                entity_list_parts.append(f"- {e['name']} (type: {e['entity_type']}) [refs: {refs_str}]")
        entity_list_str = "\n".join(entity_list_parts)
        
        # Create prompt
        prompt = f"""Bạn là một chuyên gia phân tích pháp luật Việt Nam. 

Dưới đây là danh sách các thực thể (entities) từ hệ thống tri thức pháp luật.
Mỗi entity có [refs: ...] là các điều luật mà entity đó được đề cập:

{entity_list_str}

Câu hỏi của người dùng: "{query_text}"

Nhiệm vụ: Hãy chọn ra TỐI THIỂU 5 và TỐI ĐA 15 thực thể LIÊN QUAN NHẤT đến câu hỏi trên.

Yêu cầu:
- Chỉ chọn các thực thể có liên quan trực tiếp hoặc gián tiếp đến câu hỏi
- Ưu tiên các thực thể có references (refs) liên quan đến chủ đề câu hỏi
- Ưu tiên các thực thể CỤ THỂ hơn các thực thể chung chung. Ví dụ: ưu tiên "Cơ Sở Giáo Dục Đại Học Công Lập" hơn "Cơ sở giáo dục đại học" nếu refs cụ thể hơn
- CHÚ Ý: Cùng tên entity nhưng từ VĂN BẢN KHÁC NHAU thì khác nhau. Hãy chọn entity có refs ĐÚNG chủ đề câu hỏi
- Trả về ĐÚNG TÊN thực thể như trong danh sách (giữ nguyên chữ hoa/thường, dấu)

Trả về kết quả dưới dạng JSON:
{{
  "selected_entities": [
    "Tên Thực Thể 1",
    "Tên Thực Thể 2",
    ...
  ]
}}

CHỈ TRẢ VỀ JSON, KHÔNG GIẢI THÍCH."""
        
        try:
            # Call LLM — use provider if available, otherwise fall back to direct API
            if self.entity_selector_provider:
                response_text = self.entity_selector_provider.generate(
                    prompt=prompt,
                    temperature=0.1,
                    max_tokens=4096,
                )
            elif _use_new_api:
                # New google.genai API for gemini-2.5+/3+
                safety = [
                    _genai_types.SafetySetting(category="HARM_CATEGORY_DANGEROUS_CONTENT", threshold="OFF"),
                    _genai_types.SafetySetting(category="HARM_CATEGORY_HARASSMENT", threshold="OFF"),
                    _genai_types.SafetySetting(category="HARM_CATEGORY_HATE_SPEECH", threshold="OFF"),
                    _genai_types.SafetySetting(category="HARM_CATEGORY_SEXUALLY_EXPLICIT", threshold="OFF"),
                ]
                response = _client.models.generate_content(
                    model=self.entity_selector_model,
                    contents=prompt,
                    config=_genai_types.GenerateContentConfig(
                        temperature=0.1,
                        max_output_tokens=4096,
                        safety_settings=safety,
                    )
                )
                response_text = response.text.strip()
            else:
                # Legacy google.generativeai API
                safety_settings = [
                    {"category": "HARM_CATEGORY_DANGEROUS_CONTENT", "threshold": "BLOCK_NONE"},
                    {"category": "HARM_CATEGORY_HARASSMENT", "threshold": "BLOCK_NONE"},
                    {"category": "HARM_CATEGORY_HATE_SPEECH", "threshold": "BLOCK_NONE"},
                    {"category": "HARM_CATEGORY_SEXUALLY_EXPLICIT", "threshold": "BLOCK_NONE"},
                ]
                response = _legacy_model.generate_content(prompt, safety_settings=safety_settings)
                response_text = response.text.strip()
            
            # Extract JSON from response
            if "```json" in response_text:
                response_text = response_text.split("```json")[1].split("```")[0].strip()
            elif "```" in response_text:
                response_text = response_text.split("```")[1].split("```")[0].strip()
            
            # Parse JSON
            result = json.loads(response_text)
            selected_names = result.get("selected_entities", [])
            
            logger.info(f"✓ LLM selected {len(selected_names)} entities from {len(filtered_entities)} candidates")
            
            # Map selected names back to entities
            name_to_entity = {e['name']: e for e in self._all_entities_cache}
            selected_entities = []
            
            for name in selected_names:
                if name in name_to_entity:
                    entity = name_to_entity[name]
                    selected_entities.append(RetrievedEntity(
                        id=entity['id'],
                        name=entity['name'],
                        entity_type=entity['entity_type'],
                        description=entity['description'],
                        source_ids=entity['source_ids'],
                        similarity=1.0  # All LLM-selected entities have equal weight
                    ))
                else:
                    logger.warning(f"LLM selected entity not found in cache: {name}")
            
            return selected_entities
            
        except Exception as e:
            logger.error(f"LLM entity extraction FAILED (no fallback in dev mode): {e}", exc_info=True)
            raise RuntimeError(f"LLM entity extraction failed: {e}") from e
    
    # ==================== Neo4j Search Methods (Legacy - kept for reference) ====================
    
    def _neo4j_keyword_search_entities(self, keywords: List[str]) -> List[RetrievedEntity]:
        """
        Search entities in Neo4j by keyword matching (Option A).
        
        This replaces ChromaDB vector search with direct keyword matching,
        which is more accurate for Vietnamese legal text.
        
        Args:
            keywords: List of keywords to search for
            
        Returns:
            List of RetrievedEntity with matching entities
        """
        try:
            entities = []
            seen_ids = set()
            
            with self.neo4j.driver.session() as session:
                # Search entities whose name contains any keyword
                query = """
                MATCH (n:Entity_legal_vn)
                WHERE any(k IN $keywords WHERE toLower(n.name) CONTAINS toLower(k))
                RETURN n.id as id, n.name as name, n.entity_type as entity_type,
                       coalesce(n.description, '') as description,
                       coalesce(n.source_ids, []) as source_ids,
                       size([k IN $keywords WHERE toLower(n.name) CONTAINS toLower(k)]) as match_count
                ORDER BY match_count DESC, n.name
                LIMIT $limit
                """
                result = session.run(query, keywords=keywords, limit=self.top_k)
                
                for record in result:
                    if record['id'] not in seen_ids:
                        seen_ids.add(record['id'])
                        entities.append(RetrievedEntity(
                            id=record['id'],
                            name=record['name'],
                            entity_type=record['entity_type'] or 'UNKNOWN',
                            description=record['description'],
                            source_ids=record['source_ids'],
                            similarity=record['match_count'] / len(keywords) if keywords else 0
                        ))
            
            logger.info(f"✓ Neo4j keyword search found {len(entities)} entities (keywords: {keywords})")
            return entities
            
        except Exception as e:
            logger.warning(f"Neo4j keyword search entities failed: {e}")
            return []
    
    def _neo4j_keyword_search_relationships(self, keywords: List[str]) -> List[RetrievedRelationship]:
        """
        Search relationships in Neo4j by keyword matching (Option A).
        
        This replaces ChromaDB vector search with direct keyword matching.
        
        Args:
            keywords: List of keywords to search for
            
        Returns:
            List of RetrievedRelationship with matching relationships
        """
        try:
            relationships = []
            seen = set()
            
            with self.neo4j.driver.session() as session:
                # Search relationships where source/target entity names or relationship type contains keyword
                query = """
                MATCH (s:Entity_legal_vn)-[r]->(t:Entity_legal_vn)
                WHERE any(k IN $keywords WHERE 
                    toLower(s.name) CONTAINS toLower(k)
                    OR toLower(t.name) CONTAINS toLower(k)
                    OR toLower(type(r)) CONTAINS toLower(k)
                )
                RETURN s.name as source, type(r) as rel_type, t.name as target,
                       coalesce(r.description, '') as description,
                       coalesce(r.source_ids, []) as source_ids,
                       size([k IN $keywords WHERE 
                           toLower(s.name) CONTAINS toLower(k) OR 
                           toLower(t.name) CONTAINS toLower(k)
                       ]) as match_count
                ORDER BY match_count DESC
                LIMIT $limit
                """
                result = session.run(query, keywords=keywords, limit=self.top_k)
                
                for record in result:
                    key = f"{record['source']}-{record['rel_type']}-{record['target']}"
                    if key not in seen:
                        seen.add(key)
                        relationships.append(RetrievedRelationship(
                            source_entity=record['source'],
                            target_entity=record['target'],
                            relation_type=record['rel_type'],
                            description=record['description'],
                            source_ids=record['source_ids'],
                            similarity=record['match_count'] / len(keywords) if keywords else 0
                        ))
            
            logger.info(f"✓ Neo4j keyword search found {len(relationships)} relationships (keywords: {keywords})")
            return relationships
            
        except Exception as e:
            logger.warning(f"Neo4j keyword search relationships failed: {e}")
            return []
    
    def _neo4j_text_search_entities(self, keywords: List[str]) -> List[str]:
        """Search entities in Neo4j by name/description (legacy method)"""
        try:
            entity_ids = []
            
            with self.neo4j.driver.session() as session:
                for keyword in keywords[:5]:  # Limit keywords
                    query = """
                    MATCH (n:Entity_legal_vn)
                    WHERE toLower(n.name) CONTAINS toLower($keyword)
                       OR toLower(n.description) CONTAINS toLower($keyword)
                    RETURN n.id as id
                    LIMIT $limit
                    """
                    result = session.run(query, keyword=keyword, limit=self.top_k)
                    for record in result:
                        if record['id'] not in entity_ids:
                            entity_ids.append(record['id'])
            
            return entity_ids[:self.top_k]
            
        except Exception as e:
            logger.warning(f"Neo4j text search failed: {e}")
            return []
    
    def _neo4j_search_relationships(self, keywords: List[str]) -> List[RetrievedRelationship]:
        """Search relationships in Neo4j by type or description"""
        try:
            relationships = []
            
            with self.neo4j.driver.session() as session:
                # Search by relationship type or connected entity names
                query = """
                MATCH (s:Entity_legal_vn)-[r]->(t:Entity_legal_vn)
                WHERE any(k IN $keywords WHERE 
                    toLower(type(r)) CONTAINS toLower(k)
                    OR toLower(s.name) CONTAINS toLower(k)
                    OR toLower(t.name) CONTAINS toLower(k)
                    OR toLower(coalesce(r.description, '')) CONTAINS toLower(k)
                )
                RETURN s.name as source, type(r) as rel_type, t.name as target,
                       coalesce(r.description, '') as description,
                       coalesce(r.source_ids, []) as source_ids
                LIMIT $limit
                """
                result = session.run(query, keywords=keywords, limit=self.top_k)
                
                for record in result:
                    relationships.append(RetrievedRelationship(
                        source_entity=record['source'],
                        target_entity=record['target'],
                        relation_type=record['rel_type'],
                        description=record['description'],
                        source_ids=record['source_ids']
                    ))
            
            return relationships
            
        except Exception as e:
            logger.warning(f"Neo4j relationship search failed: {e}")
            return []
    
    def _get_entities_by_ids(self, entity_ids: List[str]) -> List[RetrievedEntity]:
        """Get entities from Neo4j by IDs"""
        try:
            entities = []
            
            with self.neo4j.driver.session() as session:
                query = """
                MATCH (n:Entity_legal_vn)
                WHERE n.id IN $ids
                RETURN n.id as id, n.name as name, n.entity_type as entity_type,
                       coalesce(n.description, '') as description,
                       coalesce(n.source_ids, []) as source_ids
                """
                result = session.run(query, ids=entity_ids)
                
                for record in result:
                    entities.append(RetrievedEntity(
                        id=record['id'],
                        name=record['name'],
                        entity_type=record['entity_type'] or 'UNKNOWN',
                        description=record['description'],
                        source_ids=record['source_ids']
                    ))
            
            return entities
            
        except Exception as e:
            logger.warning(f"Get entities by IDs failed: {e}")
            return []
    
    def _get_entities_by_names(self, names: List[str]) -> List[RetrievedEntity]:
        """Get entities from Neo4j by names"""
        try:
            entities = []
            
            with self.neo4j.driver.session() as session:
                query = """
                MATCH (n:Entity_legal_vn)
                WHERE n.name IN $names
                RETURN n.id as id, n.name as name, n.entity_type as entity_type,
                       coalesce(n.description, '') as description,
                       coalesce(n.source_ids, []) as source_ids
                """
                result = session.run(query, names=names)
                
                for record in result:
                    entities.append(RetrievedEntity(
                        id=record['id'],
                        name=record['name'],
                        entity_type=record['entity_type'] or 'UNKNOWN',
                        description=record['description'],
                        source_ids=record['source_ids']
                    ))
            
            return entities
            
        except Exception as e:
            logger.warning(f"Get entities by names failed: {e}")
            return []
    
    def _get_relationships_for_entities(self, entity_names: List[str]) -> List[RetrievedRelationship]:
        """Get relationships connected to given entities (1-hop)"""
        try:
            relationships = []
            seen = set()  # Deduplicate
            
            with self.neo4j.driver.session() as session:
                query = """
                MATCH (s:Entity_legal_vn)-[r]->(t:Entity_legal_vn)
                WHERE s.name IN $names OR t.name IN $names
                RETURN s.name as source, type(r) as rel_type, t.name as target,
                       coalesce(r.description, '') as description,
                       coalesce(r.source_ids, []) as source_ids
                LIMIT $limit
                """
                result = session.run(query, names=entity_names, limit=self.top_k * 2)
                
                for record in result:
                    key = f"{record['source']}-{record['rel_type']}-{record['target']}"
                    if key not in seen:
                        seen.add(key)
                        relationships.append(RetrievedRelationship(
                            source_entity=record['source'],
                            target_entity=record['target'],
                            relation_type=record['rel_type'],
                            description=record['description'],
                            source_ids=record['source_ids']
                        ))
            
            return relationships
            
        except Exception as e:
            logger.warning(f"Get relationships for entities failed: {e}")
            return []
    
    # ==================== Article Retrieval Methods ====================
    
    def _detect_target_laws_from_keywords(self, keywords: List[str]) -> List[str]:
        """
        Detect which laws the user is asking about from keywords.
        
        Args:
            keywords: Keywords from query
            
        Returns:
            List of law names that match the keywords
        """
        # Mapping of keyword patterns to law names
        law_patterns = {
            'Bộ luật Dân sự': ['dân sự', 'giao dịch', 'hợp đồng', 'tài sản', 'thừa kế', 'quyền sở hữu'],
            'Bộ luật Lao động': ['lao động', 'người lao động', 'người sử dụng lao động', 'hợp đồng lao động', 'tiền lương', 'nghỉ việc'],
            'Bộ luật Hình sự': ['hình sự', 'tội phạm', 'hình phạt', 'tù'],
            'Bộ luật Tố tụng dân sự': ['tố tụng', 'khởi kiện', 'tòa án', 'xét xử'],
        }
        
        keywords_lower = ' '.join(keywords).lower()
        matched_laws = []
        
        for law_name, patterns in law_patterns.items():
            for pattern in patterns:
                if pattern in keywords_lower:
                    if law_name not in matched_laws:
                        matched_laws.append(law_name)
                    break
        
        return matched_laws
    
    def _extract_law_from_source_id(self, source_id: str) -> str:
        """
        Extract law name hint from entity source_id.
        
        source_id can be like:
        - "Điều 117. Điều kiện có hiệu lực của giao dịch dân sự"
        - "Điều 133. Bảo vệ quyền lợi của người thứ ba ngay tình khi giao dịch dân sự vô hiệu"
        
        Returns the article title which can hint at the law.
        """
        import re
        # Extract the title part after "Điều X."
        match = re.match(r'Điều \d+\.\s*(.+)', source_id)
        if match:
            return match.group(1)
        return source_id
    
    def _load_article_content_from_json(self, article_num: str, law_name_hint: str = None, article_title_hint: str = None) -> dict:
        """
        Load full article content from JSON files in data/inputs and data/inputs-append.
        
        IMPROVED: Now filters by law_name, law_number and article_title to avoid wrong matches.
        Also includes table data in content if present.
        
        Args:
            article_num: Article number (e.g., "Điều 125")
            law_name_hint: Optional law name to filter (e.g., "Bộ luật Dân sự 2015" or "Nghị định 74/2024/NĐ-CP")
            article_title_hint: Optional article title to match (from source_id)
            
        Returns:
            Dict with article info or None if not found
        """
        import os
        import json
        import re
        
        def tables_to_text(tables: list) -> str:
            """Convert tables array to readable text format"""
            if not tables:
                return ""
            
            result = []
            for table in tables:
                headers = table.get('headers', [])
                rows = table.get('rows', [])
                
                if headers and rows:
                    # Format as readable text table
                    result.append("\n[BẢNG DỮ LIỆU]")
                    result.append(" | ".join(headers))
                    result.append("-" * 60)
                    for row in rows:
                        result.append(" | ".join(str(cell) for cell in row))
                    result.append("")
            
            return "\n".join(result)
        
        # Path to JSON files - search in BOTH inputs and inputs-append
        base_dir = os.path.dirname(os.path.dirname(__file__))
        inputs_dirs = [
            os.path.join(base_dir, 'data', 'inputs'),
            os.path.join(base_dir, 'data', 'inputs-append')
        ]
        
        # Filter to existing directories
        inputs_dirs = [d for d in inputs_dirs if os.path.exists(d)]
        if not inputs_dirs:
            return None
        
        # Extract just the number from "Điều X"
        num_match = re.search(r'\d+', article_num)
        if not num_match:
            return None
        article_number = num_match.group()
        
        # Collect all matches, then pick best one
        all_matches = []
        
        # Helper function to check law name/number match (handles Vietnamese diacritics)
        def check_law_match(hint, law_name, law_number=None, file_stem=None):
            if not hint:
                return 0
            hint_l = hint.lower()
            law_l = (law_name or '').lower()
            
            score = 0
            
            # PRIORITY 1: Match by law_number in hint (e.g., "74/2024/NĐ-CP" or "74-2024-NĐ-CP")
            if law_number:
                # Normalize both for comparison
                num_normalized = law_number.replace('-', '/').replace('NĐ', 'ND').lower()
                hint_normalized = hint_l.replace('-', '/').replace('nđ', 'nd')
                
                # Extract number pattern from hint (e.g., "74/2024")
                num_pattern = re.search(r'(\d+)[/-](\d+)', hint_normalized)
                if num_pattern:
                    pattern = f"{num_pattern.group(1)}/{num_pattern.group(2)}"
                    if pattern in num_normalized:
                        score += 200  # High priority for law_number match
            
            # PRIORITY 2: Match by file_stem (e.g., "Nghị-định-74-2024-NĐ-CP")
            if file_stem:
                stem_l = file_stem.lower()
                # Extract number pattern from hint
                num_pattern = re.search(r'(\d+)[/-](\d+)', hint_l)
                if num_pattern:
                    if num_pattern.group(1) in stem_l and num_pattern.group(2) in stem_l:
                        score += 150
            
            # PRIORITY 3: Direct law_name match
            if hint_l in law_l or law_l in hint_l:
                score += 100
            
            # PRIORITY 3b: Match after removing law_number from law_name
            # e.g., hint="Luật Giá" should match law_l="luật 16/2023/qh15 giá"
            # Clean law_l by removing law_number patterns like "16/2023/qh15", "45-2019-qh14"
            law_l_clean = re.sub(r'\d+[/-]\d+[/-]?\w*', '', law_l).strip()  # Remove law numbers
            law_l_clean = ' '.join(law_l_clean.split())  # Normalize whitespace
            hint_l_clean = re.sub(r'\d+[/-]\d+[/-]?\w*', '', hint_l).strip()
            hint_l_clean = ' '.join(hint_l_clean.split())
            
            if law_l_clean and hint_l_clean:
                # Check if cleaned versions match
                if hint_l_clean in law_l_clean or law_l_clean in hint_l_clean:
                    score += 100
                # Also check individual important words
                hint_words = set(w for w in hint_l_clean.split() if len(w) > 2 and w not in ('luật', 'bộ', 'nghị', 'định', 'thông', 'tư', 'quyết'))
                law_words = set(w for w in law_l_clean.split() if len(w) > 2 and w not in ('luật', 'bộ', 'nghị', 'định', 'thông', 'tư', 'quyết'))
                if hint_words and law_words:
                    common = hint_words & law_words
                    if common:
                        score += 50 * len(common)
            
            # PRIORITY 4: Key terms match (bidirectional)
            # Only award bonus when BOTH sides share the term.
            # Penalise when candidate has a distinguishing term the hint lacks.
            key_terms = [
                'lao động', 'dân sự', 'hình sự', 'doanh nghiệp', 'lương tối thiểu',
                'giáo dục', 'đại học', 'nghề nghiệp', 'công nghệ số', 'dân số',
                'giám định', 'đất đai', 'đầu tư', 'chứng khoán', 'hôn nhân',
                'thương mại', 'thuế', 'bảo hiểm', 'xây dựng', 'môi trường',
            ]
            for term in key_terms:
                hint_has = term in hint_l
                law_has = term in law_l
                if hint_has and law_has:
                    score += 80          # Both have it → bonus
                elif law_has and not hint_has:
                    score -= 120         # Candidate has extra distinguishing term → strong penalty
            
            return score
        
        # Collect all JSON files from all input directories
        # NEW APPROACH: Use exact law name mapping instead of scanning all files
        
        # Step 1: If law_name_hint given, look up DIRECTLY in the pre-built map
        target_files = []  # List of filepaths to search
        
        if law_name_hint:
            hint_key = ' '.join(law_name_hint.split()).strip().lower()
            
            # Direct lookup: try exact match first
            if hint_key in self._law_name_to_json_paths:
                target_files = self._law_name_to_json_paths[hint_key]
                logger.info(f"🎯 Direct lookup for '{law_name_hint}' -> {len(target_files)} file(s)")
            else:
                # Try stripping law type prefix from hint (e.g., "Luật Giáo dục đại học" -> "giáo dục đại học")
                hint_core = re.sub(
                    r'^(Luật|Bộ luật|Nghị quyết|Nghị định|Thông tư|Quyết định)\s+',
                    '', law_name_hint, count=1, flags=re.IGNORECASE
                ).strip().lower()
                hint_core = ' '.join(hint_core.split())
                
                if hint_core != hint_key and hint_core in self._law_name_to_json_paths:
                    target_files = self._law_name_to_json_paths[hint_core]
                    logger.info(f"🎯 Core lookup for '{hint_core}' (from '{law_name_hint}') -> {len(target_files)} file(s)")
                else:
                    # FIX: Strip year (2023, 2019...) and parenthetical notes from hint_core
                    # e.g. "giá 2023" -> "giá", "giáo dục đại học 2012 (sửa đổi...)" -> "giáo dục đại học"
                    hint_clean = re.sub(r'\s*\(.*?\)', '', hint_core)         # Remove (...)
                    hint_clean = re.sub(r'\s+\d{4}\b', '', hint_clean)        # Remove years
                    hint_clean = re.sub(r'\s+số\s+\S+', '', hint_clean)       # Remove "số 81/2021/NĐ-CP"
                    hint_clean = re.sub(r'\d+[/-]\d+[/-]?\w*', '', hint_clean)  # Remove law numbers like 81/2021/NĐ-CP
                    hint_clean = ' '.join(hint_clean.split()).strip()
                    
                    if hint_clean and hint_clean != hint_core and hint_clean in self._law_name_to_json_paths:
                        target_files = self._law_name_to_json_paths[hint_clean]
                        logger.info(f"🎯 Cleaned lookup for '{hint_clean}' (from '{law_name_hint}') -> {len(target_files)} file(s)")
                    else:
                        # FIX: Try lookup by law_number extracted from hint
                        # e.g. "81/2021/NĐ-CP quy định về..." -> lookup "81/2021/nđ-cp"
                        num_match = re.search(r'(\d+[/-]\d+[/-][A-Za-zÀ-ỹĐđ0-9\-]+)', hint_core)
                        if num_match and hasattr(self, '_law_number_to_json_paths'):
                            num_key = num_match.group(1).replace('-', '/').lower()
                            if num_key in self._law_number_to_json_paths:
                                target_files = self._law_number_to_json_paths[num_key]
                                logger.info(f"🎯 Law number lookup for '{num_key}' (from '{law_name_hint}') -> {len(target_files)} file(s)")
                        
                        # FIX: Substring match — if any map key is a substring of hint_clean
                        # e.g. map key "giá" is in hint "giá 2023"
                        if not target_files and hint_clean:
                            for map_key, paths in self._law_name_to_json_paths.items():
                                if len(map_key) >= 3 and map_key in hint_clean:
                                    target_files = paths
                                    logger.info(f"🎯 Substring lookup: map key '{map_key}' found in '{hint_clean}' -> {len(target_files)} file(s)")
                                    break
                        
                        if not target_files:
                            logger.info(f"⚠️ No direct match for '{law_name_hint}' (key='{hint_key}', core='{hint_core}', clean='{hint_clean}')")
                            # Also try law_number from hint_key (full hint may have number)
                            num_match2 = re.search(r'(\d+[/-]\d+[/-][A-Za-zÀ-ỹĐđ0-9\-]+)', hint_key)
                            if num_match2 and hasattr(self, '_law_number_to_json_paths'):
                                num_key2 = num_match2.group(1).replace('-', '/').lower()
                                if num_key2 in self._law_number_to_json_paths:
                                    target_files = self._law_number_to_json_paths[num_key2]
                                    logger.info(f"🎯 Law number lookup (from hint_key) for '{num_key2}' -> {len(target_files)} file(s)")
        
        # Step 2: If no targeted files found, fall back to valid DB files only
        # IMPORTANT: Never scan non-graph files — only use _valid_json_paths whitelist
        if not target_files:
            if self._valid_json_paths is not None and self._valid_json_paths:
                target_files = list(self._valid_json_paths)
                logger.info(f"📂 Searching {len(target_files)} valid DB-matched JSON files")
            elif self._valid_json_paths is None:
                # _valid_json_paths is None = no VAN_BAN_GOC in DB (fallback: scan all files)
                for inputs_dir in inputs_dirs:
                    for f in os.listdir(inputs_dir):
                        if f.endswith('.json') and not f.startswith('_') and f != 'test_5_dieu.json':
                            target_files.append(os.path.join(inputs_dir, f))
                logger.warning(f"📂 Fallback: scanning ALL {len(target_files)} JSON files (no VAN_BAN_GOC in DB)")
            else:
                logger.warning(f"📂 No valid graph-matched JSON files available, cannot load article")
                return None
        
        # Search through targeted JSON files only
        for filepath in target_files:
            filename = os.path.basename(filepath)
            try:
                with open(filepath, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                
                metadata = data.get('law_metadata', {})
                raw_law_name = metadata.get('law_name', filename.replace('.json', ''))
                file_law_number = metadata.get('law_number', '')
                file_law_type = metadata.get('law_type', '')
                file_stem = metadata.get('file_stem', filename.replace('.json', ''))
                
                # Construct full law_name with type + number + title
                # e.g., "Nghị định 74/2024/NĐ-CP quy định mức lương tối thiểu..."
                if file_law_type and file_law_number:
                    # Format law_number: "74-2024-NĐ-CP" -> "74/2024/NĐ-CP"
                    formatted_number = file_law_number.replace('-', '/')
                    file_law_name = f"{file_law_type} {formatted_number} {raw_law_name.lower()}"
                elif file_law_type:
                    file_law_name = f"{file_law_type} {raw_law_name}"
                else:
                    file_law_name = raw_law_name
                
                logger.debug(f"📄 Searching {filename} -> {file_law_name}")
                
                # Search in chapters > articles (old structure)
                for chapter in data.get('chapters', []):
                    chapter_num = chapter.get('chapter_number', '')
                    for article in chapter.get('articles', []):
                        art_num = str(article.get('article_number', ''))
                        # Match various formats: "Điều 14", "14", "Điều14"
                        if (art_num == f"Điều {article_number}" 
                            or art_num == article_num 
                            or art_num == article_number
                            or art_num.replace('Điều ', '').replace('Điều', '') == article_number):
                            # Score by law_name/law_number/file_stem match
                            match_score = check_law_match(law_name_hint, file_law_name, file_law_number, file_stem)
                            
                            # Score by article_title match
                            art_title = article.get('article_title', '')
                            if article_title_hint and article_title_hint.lower() in art_title.lower():
                                match_score += 50
                            
                            # Build full content including tables
                            content = article.get('full_content', '')
                            tables = article.get('tables', [])
                            if tables:
                                content += tables_to_text(tables)
                            
                            # Normalize article_number to always include "Điều" prefix
                            normalized_art_num = art_num if art_num.startswith('Điều') else f"Điều {art_num}"
                            
                            all_matches.append({
                                'article_number': normalized_art_num,
                                'article_title': art_title,
                                'full_content': content,
                                'law_name': file_law_name,
                                'chapter_number': chapter_num,
                                'score': match_score
                            })
                
                # Search in parts > chapters > articles (new structure for BLDS)
                for part in data.get('parts', []):
                    for chapter in part.get('chapters', []):
                        chapter_num = chapter.get('chapter_number', '')
                        for article in chapter.get('articles', []):
                            art_num = str(article.get('article_number', ''))
                            # Match various formats: "Điều 14", "14", "Điều14"
                            if (art_num == f"Điều {article_number}" 
                                or art_num == article_num 
                                or art_num == article_number
                                or art_num.replace('Điều ', '').replace('Điều', '') == article_number):
                                # Score by law_name/law_number/file_stem match
                                match_score = check_law_match(law_name_hint, file_law_name, file_law_number, file_stem)
                                
                                art_title = article.get('article_title', '')
                                if article_title_hint and article_title_hint.lower() in art_title.lower():
                                    match_score += 50
                                
                                # Build full content including tables
                                content = article.get('full_content', '')
                                tables = article.get('tables', [])
                                if tables:
                                    content += tables_to_text(tables)
                                
                                # Normalize article_number to always include "Điều" prefix
                                normalized_art_num = art_num if art_num.startswith('Điều') else f"Điều {art_num}"
                                
                                all_matches.append({
                                    'article_number': normalized_art_num,
                                    'article_title': art_title,
                                    'full_content': content,
                                    'law_name': file_law_name,
                                    'chapter_number': chapter_num,
                                    'score': match_score
                                })
                                
            except Exception as e:
                logger.debug(f"Error reading {filename}: {e}")
                continue
        
        # Return best match (with minimum score threshold)
        MIN_MATCH_SCORE = 80  # Reject weak/misleading matches
        if all_matches:
            all_matches.sort(key=lambda x: x['score'], reverse=True)
            best = all_matches[0]
            if len(all_matches) > 1:
                logger.debug(f"Multiple matches for {article_num}: {[(m['law_name'], m['score']) for m in all_matches[:3]]}, selected: {best['law_name']} (score={best['score']})")
            
            if best['score'] < MIN_MATCH_SCORE:
                logger.info(f"⚠️ Best match for '{article_num}' (hint='{law_name_hint}') scored only {best['score']} < {MIN_MATCH_SCORE}, rejecting: {best['law_name']}")
                return None
            
            # Return as expected dict structure
            return {
                'article_number': best['article_number'],
                'article_title': best['article_title'],
                'content': best['full_content'],  # Note: key is 'content' not 'full_content'
                'law_name': best['law_name'],
                'chapter_number': best['chapter_number']
            }
        
        return None
    
    def _get_top_articles_from_entities(self, entities: List[RetrievedEntity], top_n: int = None) -> List[RetrievedArticle]:
        """
        Get top N relevant articles with FULL CONTENT from JSON files.
        
        Strategy:
        1. Collect article references from entities' source_ids
        2. Score by frequency (how many entities reference each article)
        3. Load full content from JSON files in data/inputs
        
        Args:
            entities: List of retrieved entities
            top_n: Number of top articles to return (defaults to self.top_k_articles)
            
        Returns:
            List of RetrievedArticle with full content
        """
        import re
        
        # Use instance default if not specified
        if top_n is None:
            top_n = self.top_k_articles
            
        try:
            # Collect all source_ids from entities (these are article references)
            article_refs = {}  # article_ref -> count (for scoring)
            for entity in entities:
                for source_id in entity.source_ids:
                    if source_id:
                        # Extract article number from source_id
                        article_refs[source_id] = article_refs.get(source_id, 0) + 1
            
            if not article_refs:
                return []
            
            # Sort by frequency (relevance score)
            sorted_refs = sorted(article_refs.items(), key=lambda x: x[1], reverse=True)
            
            logger.debug(f"Article references collected (top 10): {sorted_refs[:10]}")
            
            # Get unique article numbers
            seen_articles = set()
            articles = []
            
            for ref, score in sorted_refs:
                # Extract article number from ref
                # New format: "Điều X. Title - Law Name" OR old format: "Điều X. Title"
                match = re.match(r'(Điều \d+)', ref)
                if not match:
                    continue
                
                article_num = match.group(1)
                
                # P0 FIX: Extract law_name directly if present in new format
                # Format: "Điều X. Title - Law Name"
                law_name_hint = None
                if ' - ' in ref:
                    parts = ref.rsplit(' - ', 1)
                    if len(parts) == 2:
                        law_name_hint = parts[1].strip()
                
                # Extract article title hint from source_id (for matching correct law)
                article_title_hint = self._extract_law_from_source_id(ref)
                
                # Fallback: Detect law_name hint from title keywords if not explicitly provided
                if not law_name_hint:
                    ref_lower = ref.lower()
                    if 'giao dịch dân sự' in ref_lower or 'hợp đồng' in ref_lower or 'quyền sở hữu' in ref_lower:
                        law_name_hint = 'Bộ luật Dân sự'
                    elif 'lao động' in ref_lower or 'người lao động' in ref_lower:
                        law_name_hint = 'Bộ luật Lao động'
                    elif 'hình sự' in ref_lower or 'tội' in ref_lower:
                        law_name_hint = 'Bộ luật Hình sự'
                
                # Create unique key including law hint to allow same Điều from different laws
                article_key = f"{article_num}_{law_name_hint or 'unknown'}"
                
                # Skip if already processed (same article from same law)
                if article_key in seen_articles:
                    continue
                seen_articles.add(article_key)
                
                # Try to load full content from JSON files with hints
                article_data = self._load_article_content_from_json(
                    article_num, 
                    law_name_hint=law_name_hint,
                    article_title_hint=article_title_hint
                )
                
                # FIX: Check 'content' key (not 'full_content') - returned by _load_article_content_from_json
                if article_data and article_data.get('content'):
                    articles.append(RetrievedArticle(
                        id=f"JSON_{article_num.replace(' ', '_')}_{article_data.get('law_name', '').replace(' ', '_')}",
                        article_number=article_data['article_number'],
                        article_title=article_data['article_title'],
                        content=article_data['content'],  # FULL content from JSON
                        law_name=article_data['law_name'],
                        chapter_number=article_data['chapter_number'],
                        relevance_score=score,
                        issued_date=self._lookup_issued_date(article_data['law_name'])
                    ))
                    logger.debug(f"Loaded full content for {article_num} from {article_data['law_name']} ({len(article_data['content'])} chars)")
                else:
                    # Fallback: try Neo4j DIEU_KHOAN node (also fetch VAN_BAN_GOC for law_name)
                    with self.neo4j.driver.session(database=self.neo4j.config.database) as session:
                        query = """
                        MATCH (d:DIEU_KHOAN)
                        WHERE d.name CONTAINS $article_num
                        OPTIONAL MATCH (v:VAN_BAN_GOC)-[:CHUA_CHUONG]->(:CHUONG)-[:CHUA_DIEU]->(d)
                        RETURN d.id as id, d.name as name, d.description as description,
                               v.name as vbg_name
                        LIMIT 1
                        """
                        result = session.run(query, article_num=article_num)
                        record = result.single()
                        
                        if record:
                            name = record['name'] or ''
                            name_match = re.match(r'(Điều \d+)\.\s*(.*)', name)
                            if name_match:
                                art_number = name_match.group(1)
                                art_title = name_match.group(2)
                            else:
                                art_number = article_num
                                art_title = ''
                            
                            # Use VAN_BAN_GOC name as law_name (for correct PDF lookup)
                            fallback_law_name = record.get('vbg_name') or ''
                            
                            articles.append(RetrievedArticle(
                                id=record['id'] or '',
                                article_number=art_number,
                                article_title=art_title,
                                content=record['description'] or '',  # Only description from Neo4j
                                law_name=fallback_law_name,
                                chapter_number='',
                                relevance_score=score,
                                issued_date=self._lookup_issued_date(fallback_law_name)
                            ))
                
                if len(articles) >= top_n:
                    break
            
            # === AMENDMENT-AWARE RETRIEVAL ===
            # For each loaded article's law, check if amendment laws exist
            # and auto-fetch their umbrella articles (Điều 1) to ensure
            # newer amendments are included in context
            import json as _json_amend
            amendment_articles = []
            seen_amendment_keys = set()
            laws_in_articles = set()
            for a in articles:
                if a.law_name:
                    laws_in_articles.add(a.law_name)
            
            # Collect article numbers from original articles to help trim amendment content
            original_article_nums = set()
            for a in articles:
                match = re.match(r'Điều (\d+)', a.article_number)
                if match:
                    original_article_nums.add(match.group(1))
            
            for law_name in laws_in_articles:
                amending_laws = self._get_amendment_laws(law_name)
                if not amending_laws:
                    continue
                    
                logger.info(f"🔗 Found {len(amending_laws)} amendment law(s) for [{law_name}]")
                
                for amend_info in amending_laws:
                    amend_name = amend_info.get('amending_law_name', '')
                    amend_core_key = amend_info.get('amending_core_key', '')
                    amend_paths = amend_info.get('json_paths', [])
                    
                    if not amend_paths:
                        logger.debug(f"  ⚠️ No JSON paths for amendment law: {amend_name}")
                        continue
                    
                    # Load Điều 1 (umbrella article) from the amendment law
                    # Also try loading ALL articles from the amendment law since
                    # amendment laws may restructure article numbering
                    for json_path in amend_paths:
                        try:
                            with open(json_path, 'r', encoding='utf-8') as f:
                                amend_data = _json_amend.load(f)
                            
                            amend_meta = amend_data.get('law_metadata', {})
                            amend_law_name_full = amend_meta.get('law_name', amend_name)
                            amend_issued_date = self._lookup_issued_date(amend_law_name_full)
                            
                            # Iterate all articles in the amendment law
                            all_articles_sources = []
                            for chapter in amend_data.get('chapters', []):
                                for art in chapter.get('articles', []):
                                    all_articles_sources.append((art, chapter.get('chapter_number', '')))
                            for part in amend_data.get('parts', []):
                                for chapter in part.get('chapters', []):
                                    for art in chapter.get('articles', []):
                                        all_articles_sources.append((art, chapter.get('chapter_number', '')))
                            
                            for art, chap_num in all_articles_sources:
                                art_num = str(art.get('article_number', ''))
                                art_title = art.get('article_title', '')
                                content = art.get('full_content', '')
                                tables = art.get('tables', [])
                                if tables:
                                    # Inline table-to-text conversion
                                    for tbl in tables:
                                        if isinstance(tbl, dict):
                                            headers = tbl.get('headers', [])
                                            rows = tbl.get('rows', [])
                                            if headers:
                                                content += '\n| ' + ' | '.join(str(h) for h in headers) + ' |'
                                            for row in rows:
                                                if isinstance(row, list):
                                                    content += '\n| ' + ' | '.join(str(c) for c in row) + ' |'
                                
                                if not content or len(content) < 50:
                                    continue
                                
                                # For very large umbrella articles (Điều 1), extract only
                                # sections that relate to original articles found
                                MAX_AMENDMENT_CHARS = 12000
                                if len(content) > MAX_AMENDMENT_CHARS and original_article_nums:
                                    trimmed = self._extract_relevant_amendment_sections(
                                        content, original_article_nums
                                    )
                                    if not trimmed:
                                        # Trimming found this article doesn't modify our target articles — skip
                                        logger.debug(f"  ⏭️ Skipping Điều {art_num} from [{amend_law_name_full}] — no relevant sections for Điều {', '.join(original_article_nums)}")
                                        continue
                                    if len(trimmed) > 200:
                                        content = trimmed
                                        logger.info(f"  ✂️ Trimmed Điều {art_num} from {len(art.get('full_content', ''))} → {len(content)} chars (focused on Điều {', '.join(original_article_nums)})")
                                
                                normalized_art_num = art_num if art_num.startswith('Điều') else f"Điều {art_num}"
                                amend_key = f"{normalized_art_num}_{amend_law_name_full}"
                                
                                if amend_key in seen_amendment_keys:
                                    continue
                                seen_amendment_keys.add(amend_key)
                                
                                # Also skip if this exact article+law is already in articles
                                dup = False
                                for existing in articles:
                                    if existing.article_number == normalized_art_num and existing.law_name == amend_law_name_full:
                                        dup = True
                                        break
                                if dup:
                                    continue
                                
                                # Give amendment articles a good base score
                                # (they're relevant because the original law was retrieved)
                                amend_score = 0.85
                                
                                amendment_articles.append(RetrievedArticle(
                                    id=f"AMEND_{normalized_art_num.replace(' ', '_')}_{amend_law_name_full.replace(' ', '_')[:50]}",
                                    article_number=normalized_art_num,
                                    article_title=art_title,
                                    content=content,
                                    law_name=amend_law_name_full,
                                    chapter_number=chap_num,
                                    relevance_score=amend_score,
                                    issued_date=amend_issued_date,
                                    is_amendment=True
                                ))
                                logger.info(f"  📎 Added amendment article: {normalized_art_num} from [{amend_law_name_full}] ({len(content)} chars)")
                                
                        except Exception as e:
                            logger.debug(f"Error loading amendment law JSON {json_path}: {e}")
            
            if amendment_articles:
                # NOTE: Add amendment articles AFTER normalization to preserve their scores.
                # Amendment articles already have pre-set scores (0.85) that are in 0-1 range.
                # Adding them before normalization would shrink them relative to high raw scores.
                pass  # Will be inserted after normalization below
            
            # Normalize relevance scores to 0-1 range (for non-amendment articles only)
            non_amendment = [a for a in articles if not a.is_amendment]
            if non_amendment:
                max_score = max(a.relevance_score for a in non_amendment)
                if max_score > 1:
                    for a in non_amendment:
                        a.relevance_score = round(a.relevance_score / max_score, 2)
            
            # Date-boosted scoring: boost articles from newer documents
            # Parse year from issued_date and add recency bonus
            import re as _re_date
            for a in articles:
                if a.issued_date:
                    year_match = _re_date.match(r'(\d{4})', a.issued_date)
                    if year_match:
                        year = int(year_match.group(1))
                        # Recency bonus: newer documents get higher boost
                        # Scale: 2024 → +0.24, 2019 → +0.19, 2012 → +0.12
                        recency_bonus = (year - 2000) * 0.01
                        a.relevance_score = round(a.relevance_score + recency_bonus, 3)
                        logger.debug(f"  📅 Date boost: {a.article_number} ({a.law_name}) issued={a.issued_date} → bonus +{recency_bonus:.2f}")
            
            # Now add amendment articles (after normalization so their scores are preserved)
            if amendment_articles:
                # Apply date boost to amendments too
                for a in amendment_articles:
                    if a.issued_date:
                        year_match = _re_date.match(r'(\d{4})', a.issued_date)
                        if year_match:
                            year = int(year_match.group(1))
                            recency_bonus = (year - 2000) * 0.01
                            a.relevance_score = round(a.relevance_score + recency_bonus, 3)
                articles.extend(amendment_articles)
                logger.info(f"🔗 Added {len(amendment_articles)} articles from amendment laws")
            
            # Sort by relevance score (now includes recency boost)
            articles.sort(key=lambda x: x.relevance_score, reverse=True)
            
            # Ensure amendment articles always survive the top_n cap.
            # Amendment articles provide critical updated legal text and should
            # never be dropped just because there are many high-scoring regular articles.
            amendment_in_list = [a for a in articles if a.is_amendment]
            non_amendment = [a for a in articles if not a.is_amendment]
            result = non_amendment[:top_n] + [a for a in amendment_in_list if a not in non_amendment[:top_n]]
            
            logger.info(f"Retrieved {len(result)} top articles (with full content from JSON, date-boosted)")
            return result
            
        except Exception as e:
            logger.warning(f"Get top articles failed: {e}")
            return []
    
    # ==================== Merge Methods ====================
    
    def _deduplicate_entities_by_name(self, entities: List[RetrievedEntity]) -> List[RetrievedEntity]:
        """
        P2 FIX: Deduplicate entities with same name but different entity_types.
        
        Strategy:
        1. Group by entity name (case-insensitive)
        2. Vote on most common entity_type
        3. Merge source_ids from all variants
        4. Keep highest similarity score
        
        Returns:
            Deduplicated list of entities
        """
        from collections import Counter
        
        # Group by name (case-insensitive, but preserve original casing)
        name_groups = {}  # name_lower -> list of entities
        for entity in entities:
            name_lower = entity.name.lower()
            if name_lower not in name_groups:
                name_groups[name_lower] = []
            name_groups[name_lower].append(entity)
        
        # Process each group
        deduplicated = []
        for name_lower, group in name_groups.items():
            if len(group) == 1:
                deduplicated.append(group[0])
                continue
            
            # Vote on entity_type
            type_counts = Counter([e.entity_type for e in group])
            best_type = type_counts.most_common(1)[0][0]
            
            # Merge source_ids (unique, max 10)
            all_source_ids = []
            seen_sources = set()
            for e in group:
                for sid in (e.source_ids or []):
                    if sid and sid not in seen_sources:
                        all_source_ids.append(sid)
                        seen_sources.add(sid)
                        if len(all_source_ids) >= 10:
                            break
                if len(all_source_ids) >= 10:
                    break
            
            # Keep best description (longest)
            best_desc = max((e.description or "" for e in group), key=len, default="")
            
            # Keep highest similarity
            best_similarity = max((e.similarity for e in group), default=0.0)
            
            # Use first entity's id and name (preserve casing)
            merged = RetrievedEntity(
                id=group[0].id,
                name=group[0].name,  # Preserve original casing
                entity_type=best_type,
                description=best_desc,
                source_ids=all_source_ids,
                similarity=best_similarity
            )
            deduplicated.append(merged)
            
            if len(group) > 1:
                logger.debug(f"P2: Merged {len(group)} variants of '{group[0].name}' -> type={best_type}")
        
        return deduplicated
    
    def _merge_contexts(self, ctx1: RetrievedContext, ctx2: RetrievedContext) -> RetrievedContext:
        """Merge two contexts with deduplication"""
        merged = RetrievedContext()
        
        # Merge entities (deduplicate by id first)
        seen_entities = set()
        all_entities = []
        for entity in ctx1.entities + ctx2.entities:
            if entity.id not in seen_entities:
                seen_entities.add(entity.id)
                all_entities.append(entity)
        
        # P2 FIX: Then deduplicate by name (merge different types)
        merged.entities = self._deduplicate_entities_by_name(all_entities)
        
        # Merge relationships (deduplicate by source-type-target)
        seen_rels = set()
        for rel in ctx1.relationships + ctx2.relationships:
            key = f"{rel.source_entity}-{rel.relation_type}-{rel.target_entity}"
            if key not in seen_rels:
                seen_rels.add(key)
                merged.relationships.append(rel)
        
        # Merge chunks (deduplicate by content hash)
        seen_chunks = set()
        for chunk in ctx1.chunks + ctx2.chunks:
            content = chunk.get('content', '')
            chunk_hash = hash(content[:100])
            if chunk_hash not in seen_chunks:
                seen_chunks.add(chunk_hash)
                merged.chunks.append(chunk)
        
        # Merge articles (deduplicate by article_number + law_name, keep highest score)
        article_map = {}  # (article_number, law_name) -> RetrievedArticle
        for article in ctx1.articles + ctx2.articles:
            # P0 FIX: Use article_number + law_name as key to allow same Điều from different laws
            key = (article.article_number, article.law_name)
            if key not in article_map or article.relevance_score > article_map[key].relevance_score:
                article_map[key] = article
        
        # Sort by relevance score, but ensure amendment articles always survive the cap
        all_articles = sorted(
            article_map.values(),
            key=lambda x: x.relevance_score,
            reverse=True
        )
        amendments = [a for a in all_articles if getattr(a, 'is_amendment', False)]
        non_amendments = [a for a in all_articles if not getattr(a, 'is_amendment', False)]
        merged.articles = non_amendments[:self.top_k_articles] + [
            a for a in amendments if a not in non_amendments[:self.top_k_articles]
        ]
        
        return merged
