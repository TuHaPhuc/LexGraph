"""
Legal Query Engine
==================
Main orchestrator for querying the Legal Knowledge Graph.
Combines keyword extraction, context retrieval, and response generation.

Supports 3 query modes:
- LOCAL: Entity-focused, searches specific terms
- GLOBAL: Relationship-focused, searches concepts and patterns
- HYBRID: Combined approach for best results
"""

import logging
import sys
from pathlib import Path
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional, List, Dict, Any

# Add parent for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from storage.neo4j_storage import Neo4jStorage, Neo4jConfig

from .keyword_extractor import KeywordExtractor, ExtractedKeywords
from .context_retriever import ContextRetriever, RetrievedContext
from .response_generator import ResponseGenerator
from .result_logger import save_query_result
from .prompts import KEYWORD_EXTRACTION_PROMPT, RAG_RESPONSE_PROMPT

logger = logging.getLogger(__name__)


class QueryMode(Enum):
    """Query modes based on LightRAG architecture"""
    LOCAL = "local"     # Entity-focused (low-level keywords)
    GLOBAL = "global"   # Relationship-focused (high-level keywords)
    HYBRID = "hybrid"   # Combined approach


@dataclass
class QueryResult:
    """Complete result from a query operation"""
    query: str
    mode: QueryMode
    answer: str
    keywords: ExtractedKeywords
    context: RetrievedContext
    references: List[Dict[str, Any]] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> dict:
        """Convert to dictionary for serialization"""
        return {
            'query': self.query,
            'mode': self.mode.value,
            'answer': self.answer,
            'keywords': {
                'high_level': self.keywords.high_level,
                'low_level': self.keywords.low_level
            },
            'context_summary': {
                'num_entities': len(self.context.entities),
                'num_relationships': len(self.context.relationships),
                'num_chunks': len(self.context.chunks)
            },
            'references': self.references,
            'metadata': self.metadata
        }


class LegalQueryEngine:
    """
    Main query engine for Legal Knowledge Graph.
    
    Architecture (inspired by LightRAG):
    1. Keyword Extraction → Extract high/low level keywords from query
    2. Context Retrieval → Fetch relevant entities, relationships, chunks
    3. Response Generation → Synthesize context into natural language answer
    
    Usage:
        engine = LegalQueryEngine(gemini_api_key=API_KEY, ...)
        result = engine.query("Điều kiện thành lập doanh nghiệp?", mode=QueryMode.HYBRID)
        print(result.answer)
    """
    
    def __init__(
        self,
        # API Keys (required)
        gemini_api_key: str,
        
        # Neo4j Config (required)
        neo4j_uri: str,
        neo4j_user: str,
        neo4j_password: str,
        
        # ChromaDB Config (required)
        chromadb_api_key: str,
        chromadb_tenant: str,
        chromadb_database: str,
        
        # Optional configs with defaults
        neo4j_workspace: str = "legal_vn",
        chromadb_host: str = "api.trychroma.com",
        llm_model: str = "gemini-2.5-flash",
        embedding_model: str = "text-embedding-004",
        temperature: float = 0.3,
        top_k: int = 10,
        top_k_articles: int = 5
    ):
        """
        Initialize query engine with all dependencies.
        
        Args:
            gemini_api_key: API key for Gemini LLM and embeddings
            neo4j_uri: Neo4j connection URI
            neo4j_user: Neo4j username
            neo4j_password: Neo4j password
            neo4j_workspace: Neo4j workspace/database name
            chromadb_api_key: ChromaDB Cloud API key
            chromadb_tenant: ChromaDB tenant ID
            chromadb_database: ChromaDB database name
            chromadb_host: ChromaDB host URL
            llm_model: Gemini model for generation
            embedding_model: Model for embeddings
            temperature: LLM temperature
            top_k: Default number of results to retrieve
            top_k_articles: Number of articles (DIEU_KHOAN) to retrieve
        """
        logger.info("Initializing LegalQueryEngine...")
        
        # Store config for cleanup
        self._neo4j_storage = None
        
        # Initialize keyword extractor
        self.keyword_extractor = KeywordExtractor(
            api_key=gemini_api_key,
            model_name=llm_model
        )
        
        # Initialize Neo4j storage
        neo4j_config = Neo4jConfig(
            uri=neo4j_uri,
            user=neo4j_user,
            password=neo4j_password,
            database="neo4j",
            workspace=neo4j_workspace
        )
        self._neo4j_storage = Neo4jStorage(neo4j_config)
        
        # ==========================================================
        # EMBEDDING/VECTOR SEARCH DISABLED (NOT USED IN CURRENT FLOW)
        # The graph is built and queried using Neo4j directly.
        # Vector search via ChromaDB is not used for graph construction/query.
        # ==========================================================
        # # Initialize ChromaDB storage for vector search
        # try:
        #     from storage.chroma_storage import ChromaDBStorage
        #     from utils.gemini_wrapper import GeminiEmbeddingFunc
        #     
        #     logger.info("Initializing ChromaDB vector search...")
        #     
        #     # Create embedding function (same as pipeline_storage.py)
        #     embedder = GeminiEmbeddingFunc(
        #         api_key=gemini_api_key,
        #         model=embedding_model,
        #         embedding_dim=768  # text-embedding-004 dimension
        #     )
        #     
        #     # Initialize entity VDB (namespace must match INSERT pipeline)
        #     entity_vdb = ChromaDBStorage(
        #         namespace=f"{neo4j_workspace}_entities",  # e.g., "legal_vn_entities"
        #         global_config={
        #             "chroma_api_key": chromadb_api_key,
        #             "chroma_tenant": chromadb_tenant,
        #             "chroma_database": chromadb_database,
        #             "similarity_metric": "cosine"
        #         },
        #         embedding_func=embedder,  # Pass callable directly (has __call__ method)
        #         meta_fields=None
        #     )
        #     
        #     # Initialize relationship VDB (namespace must match INSERT pipeline)
        #     relationship_vdb = ChromaDBStorage(
        #         namespace=f"{neo4j_workspace}_relationships",  # e.g., "legal_vn_relationships"
        #         global_config={
        #             "chroma_api_key": chromadb_api_key,
        #             "chroma_tenant": chromadb_tenant,
        #             "chroma_database": chromadb_database,
        #             "similarity_metric": "cosine"
        #         },
        #         embedding_func=embedder,  # Pass callable directly (has __call__ method)
        #         meta_fields=None
        #     )
        #     
        #     logger.info(f"✓ ChromaDB vector search initialized (namespace: {neo4j_workspace}_entities/relationships)")
        #     
        # except ImportError:
        #     logger.warning("ChromaDB not available, falling back to Neo4j text search only")
        #     entity_vdb = None
        #     relationship_vdb = None
        # except Exception as e:
        #     logger.warning(f"ChromaDB initialization failed: {e}, using Neo4j text search fallback")
        #     entity_vdb = None
        #     relationship_vdb = None
        
        # Vector search disabled - use Neo4j only
        entity_vdb = None
        relationship_vdb = None
        
        # Initialize context retriever with both Neo4j and ChromaDB
        self.context_retriever = ContextRetriever(
            neo4j_storage=self._neo4j_storage,
            entity_vdb=entity_vdb,  # ChromaDB for semantic search
            relationship_vdb=relationship_vdb,  # ChromaDB for semantic search
            top_k=top_k,
            top_k_articles=top_k_articles
        )
        
        # Initialize response generator
        self.response_generator = ResponseGenerator(
            api_key=gemini_api_key,
            model_name=llm_model,
            temperature=temperature
        )
        
        self.default_top_k = top_k
        self.default_top_k_articles = top_k_articles
        logger.info("LegalQueryEngine initialized successfully")
    
    def query(
        self,
        question: str,
        mode: QueryMode = QueryMode.HYBRID,
        top_k: Optional[int] = None
    ) -> QueryResult:
        """
        Execute a query against the Legal Knowledge Graph.
        
        This is the main entry point for querying. The process:
        1. Extract keywords from question (mode-specific)
        2. Retrieve context from Neo4j and ChromaDB
        3. Generate natural language answer
        
        Args:
            question: User's question in natural language
            mode: Query mode (LOCAL, GLOBAL, or HYBRID)
            top_k: Number of results to retrieve (overrides default)
            
        Returns:
            QueryResult with answer, context, and metadata
        """
        top_k = top_k or self.default_top_k
        logger.info(f"Executing query in {mode.value} mode: {question[:50]}...")
        
        # Step 1: Extract keywords
        keywords = self.keyword_extractor.extract(question)
        logger.info(f"Extracted keywords - high: {keywords.high_level}, low: {keywords.low_level}")
        
        # Step 2: Retrieve context based on mode
        context = self._retrieve_context(
            keywords=keywords,
            mode=mode,
            top_k=top_k
        )
        logger.info(
            f"Retrieved context: {len(context.entities)} entities, "
            f"{len(context.relationships)} relationships, "
            f"{len(context.chunks)} chunks, "
            f"{len(context.articles)} articles"
        )
        
        # Step 3: Generate response
        result_with_refs = self.response_generator.generate_with_references(
            query=question,
            context=context
        )
        
        # Get formatted context for logging
        formatted_context = self.response_generator._format_context(context)
        
        # Build result
        result = QueryResult(
            query=question,
            mode=mode,
            answer=result_with_refs['answer'],
            keywords=keywords,
            context=context,
            references=result_with_refs['references'],
            metadata={
                'top_k': top_k,
                'mode': mode.value
            }
        )
        
        # Save query result to file
        try:
            saved_path = save_query_result(
                query=question,
                mode=mode.value,
                keywords={
                    "high_level": keywords.high_level,
                    "low_level": keywords.low_level
                },
                prompts={
                    "keyword_extraction": KEYWORD_EXTRACTION_PROMPT.format(query=question),
                    "response_generation": RAG_RESPONSE_PROMPT.format(
                        context=formatted_context,
                        query=question
                    ),
                    "formatted_context": formatted_context
                },
                context={
                    "entities": [e.to_dict() for e in context.entities],
                    "relationships": [r.to_dict() for r in context.relationships],
                    "chunks": context.chunks,
                    "articles": [a.to_dict() for a in context.articles]  # NEW: Include articles
                },
                response=result_with_refs['answer'],
                references=result_with_refs['references'],
                metadata=result.metadata
            )
            logger.info(f"Query result saved to: {saved_path}")
        except Exception as e:
            logger.warning(f"Failed to save query result: {e}")
        
        logger.info(f"Query completed, answer length: {len(result.answer)} chars")
        return result
    
    def _retrieve_context(
        self,
        keywords: ExtractedKeywords,
        mode: QueryMode,
        top_k: int
    ) -> RetrievedContext:
        """
        Retrieve context based on query mode.
        
        - LOCAL: Focus on low-level keywords, entity search
        - GLOBAL: Focus on high-level keywords, relationship search
        - HYBRID: Combine both approaches
        """
        if mode == QueryMode.LOCAL:
            return self.context_retriever.retrieve_local(keywords.low_level)
        
        elif mode == QueryMode.GLOBAL:
            return self.context_retriever.retrieve_global(keywords.high_level)
        
        elif mode == QueryMode.HYBRID:
            return self.context_retriever.retrieve_hybrid(
                high_keywords=keywords.high_level,
                low_keywords=keywords.low_level
            )
        
        else:
            raise ValueError(f"Unknown query mode: {mode}")
    
    def query_local(self, question: str, top_k: Optional[int] = None) -> QueryResult:
        """Convenience method for LOCAL mode query"""
        return self.query(question, mode=QueryMode.LOCAL, top_k=top_k)
    
    def query_global(self, question: str, top_k: Optional[int] = None) -> QueryResult:
        """Convenience method for GLOBAL mode query"""
        return self.query(question, mode=QueryMode.GLOBAL, top_k=top_k)
    
    def query_hybrid(self, question: str, top_k: Optional[int] = None) -> QueryResult:
        """Convenience method for HYBRID mode query"""
        return self.query(question, mode=QueryMode.HYBRID, top_k=top_k)
    
    def close(self):
        """Clean up connections"""
        logger.info("Closing LegalQueryEngine connections...")
        if self._neo4j_storage:
            self._neo4j_storage.close()
        logger.info("LegalQueryEngine closed")
    
    def __enter__(self):
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()


# Factory function for easy initialization from config
def create_query_engine_from_config(config_path: str = "config/settings.yaml") -> LegalQueryEngine:
    """
    Create LegalQueryEngine from configuration file.
    
    Args:
        config_path: Path to YAML config file
        
    Returns:
        Configured LegalQueryEngine instance
    """
    import yaml
    
    with open(config_path, 'r', encoding='utf-8') as f:
        config = yaml.safe_load(f)
    
    return LegalQueryEngine(
        gemini_api_key=config['gemini']['api_key'],
        neo4j_uri=config['neo4j']['uri'],
        neo4j_user=config['neo4j']['user'],
        neo4j_password=config['neo4j']['password'],
        neo4j_workspace=config.get('neo4j', {}).get('workspace', 'legal_vn'),
        chromadb_api_key=config['chromadb']['api_key'],
        chromadb_tenant=config['chromadb']['tenant'],
        chromadb_database=config['chromadb']['database'],
        chromadb_host=config.get('chromadb', {}).get('host', 'api.trychroma.com'),
        llm_model=config.get('gemini', {}).get('model', 'gemini-2.5-flash'),
        embedding_model=config.get('gemini', {}).get('embedding_model', 'text-embedding-004'),
        temperature=config.get('gemini', {}).get('temperature', 0.3),
        top_k=config.get('retrieval', {}).get('top_k', 10)
    )
