"""
Response Generator for Legal Knowledge Graph
============================================
Generates answers from retrieved context using Vertex AI / Gemini LLM
"""

import logging
from typing import Optional

# Legacy Gemini API (fallback)
import google.generativeai as genai

# Vertex AI client (preferred)
try:
    from utils.vertex_client import VertexAIClient, VertexAIConfig
    VERTEX_AVAILABLE = True
except ImportError:
    VERTEX_AVAILABLE = False

from .context_retriever import RetrievedContext
from .prompts import (
    RAG_RESPONSE_PROMPT,
    ENTITY_CONTEXT_TEMPLATE,
    RELATIONSHIP_CONTEXT_TEMPLATE,
    NO_CONTEXT_RESPONSE
)

logger = logging.getLogger(__name__)


class ResponseGenerator:
    """
    Generates natural language responses from retrieved context.
    
    Uses Vertex AI (preferred) or Gemini LLM (fallback) to synthesize 
    information from entities, relationships, and document chunks into a coherent answer.
    """
    
    def __init__(
        self,
        api_key: Optional[str] = None,
        model_name: str = "gemini-2.5-flash",
        temperature: float = 0.3,
        max_output_tokens: int = 8192,
        max_context_tokens: int = 8000,
        use_vertex: bool = True,
    ):
        """
        Initialize response generator.
        
        Args:
            api_key: Gemini API key (only needed if use_vertex=False)
            model_name: Model to use
            temperature: Higher for more creative responses
            max_output_tokens: Maximum response length
            max_context_tokens: Maximum context to include
            use_vertex: Whether to use Vertex AI (default: True)
        """
        self.use_vertex = use_vertex and VERTEX_AVAILABLE
        self.max_context_tokens = max_context_tokens
        self.temperature = temperature
        self.max_output_tokens = max_output_tokens
        
        if self.use_vertex:
            # Use Vertex AI
            config = VertexAIConfig(
                model_name=model_name,
                temperature=temperature,
                max_output_tokens=max_output_tokens,
            )
            self.vertex_client = VertexAIClient.get_instance(config)
            logger.info(f"ResponseGenerator initialized with Vertex AI ({model_name})")
        else:
            # Use legacy Gemini API
            if api_key:
                genai.configure(api_key=api_key)
            
            self.model = genai.GenerativeModel(
                model_name=model_name,
                generation_config=genai.GenerationConfig(
                    temperature=temperature,
                    max_output_tokens=max_output_tokens
                )
            )
            logger.info(f"ResponseGenerator initialized with Gemini API ({model_name})")
    
    def generate(self, query: str, context: RetrievedContext) -> str:
        """
        Generate answer from query and context.
        
        Args:
            query: User's question
            context: Retrieved context (entities, relationships, chunks)
            
        Returns:
            Generated answer string
        """
        # Check if context is empty
        if context.is_empty():
            logger.warning("Empty context, returning no-context response")
            return NO_CONTEXT_RESPONSE
        
        # Format context into string
        context_str = self._format_context(context)
        
        # Build prompt
        prompt = RAG_RESPONSE_PROMPT.format(
            context=context_str,
            query=query
        )
        
        # Store prompt for debugging (can be accessed via self.last_prompt)
        self.last_prompt = prompt
        
        # Generate response
        try:
            if self.use_vertex:
                # Use Vertex AI
                answer = self.vertex_client.generate(
                    prompt=prompt,
                    temperature=self.temperature,
                    max_output_tokens=self.max_output_tokens,
                )
            else:
                # Use legacy Gemini API
                response = self.model.generate_content(prompt)
                answer = response.text.strip()
            
            logger.info(f"Generated response ({len(answer)} chars)")
            return answer
            
        except Exception as e:
            logger.error(f"Response generation failed: {e}")
            return f"Xin lỗi, đã có lỗi khi tạo câu trả lời: {str(e)}"
    
    def _format_context(self, context: RetrievedContext) -> str:
        """
        Format retrieved context into structured string for LLM.
        
        Organizes into sections:
        1. Entities (with types and descriptions)
        2. Relationships (with source → target)
        3. Document chunks (raw text from laws)
        """
        sections = []
        
        # Section 1: Entities
        if context.entities:
            entity_section = "## Thực thể liên quan\n\n"
            for entity in context.entities[:15]:  # Limit entities
                # Build entity context - skip description if empty
                entity_lines = [
                    f"### Thực thể: {entity.name}",
                    f"- Loại: {entity.entity_type}",
                ]
                if entity.description and entity.description.strip():
                    entity_lines.append(f"- Mô tả: {entity.description}")
                entity_lines.append(
                    f"- Nguồn: {', '.join(entity.source_ids[:3]) if entity.source_ids else '(không rõ nguồn)'}"
                )
                entity_section += "\n".join(entity_lines) + "\n\n"
            sections.append(entity_section)
        
        # Section 2: Relationships
        if context.relationships:
            rel_section = "## Quan hệ trong Knowledge Graph\n\n"
            for rel in context.relationships[:20]:  # Limit relationships
                # Build relationship context - skip description if empty
                rel_lines = [
                    f"### Quan hệ: {rel.source_entity} → [{rel.relation_type}] → {rel.target_entity}",
                ]
                if rel.description and rel.description.strip():
                    rel_lines.append(f"- Mô tả: {rel.description}")
                rel_lines.append(
                    f"- Nguồn: {', '.join(rel.source_ids[:3]) if rel.source_ids else '(không rõ nguồn)'}"
                )
                rel_section += "\n".join(rel_lines) + "\n\n"
            sections.append(rel_section)
        
        # Section 3: Document chunks
        if context.chunks:
            chunk_section = "## Nội dung văn bản pháp luật\n\n"
            for chunk in context.chunks[:5]:  # Limit chunks
                chunk_section += f"### {chunk.get('title', 'Đoạn văn bản')}\n"
                chunk_section += f"{chunk.get('content', '')}\n"
                chunk_section += f"- Nguồn: {chunk.get('source', 'không rõ')}\n\n"
            sections.append(chunk_section)
        
        # Section 4: Top relevant articles (DIEU_KHOAN with full content)
        if context.articles:
            article_section = "## Điều khoản pháp luật liên quan\n\n"
            for article in context.articles[:5]:  # Top 5 articles (configurable)
                article_section += f"### {article.article_number}. {article.article_title}\n"
                article_section += f"**Luật:** {article.law_name}\n"
                if article.chapter_number:
                    article_section += f"**Chương:** {article.chapter_number}\n"
                article_section += f"**Điểm liên quan:** {article.relevance_score}\n\n"
                article_section += f"{article.content}\n"
                article_section += f"---\n\n"
            sections.append(article_section)
        
        # Combine sections
        full_context = "\n".join(sections)
        
        # Truncate if too long (simple character-based)
        max_chars = self.max_context_tokens * 4  # Rough estimate
        if len(full_context) > max_chars:
            full_context = full_context[:max_chars] + "\n\n... (truncated)"
            logger.warning(f"Context truncated to {max_chars} chars")
        
        return full_context
    
    def generate_with_references(self, query: str, context: RetrievedContext) -> dict:
        """
        Generate answer with structured references.
        
        Returns:
            dict with 'answer' and 'references' keys
        """
        answer = self.generate(query, context)
        
        # Extract references from context
        references = []
        
        # Add entity sources
        for entity in context.entities:
            for source_id in entity.source_ids[:2]:
                if source_id not in [r['id'] for r in references]:
                    references.append({
                        'id': source_id,
                        'type': 'entity',
                        'name': entity.name
                    })
        
        # Add relationship sources
        for rel in context.relationships:
            for source_id in rel.source_ids[:2]:
                if source_id not in [r['id'] for r in references]:
                    references.append({
                        'id': source_id,
                        'type': 'relationship',
                        'name': f"{rel.source_entity} → {rel.target_entity}"
                    })
        
        return {
            'answer': answer,
            'references': references[:10]  # Limit references
        }
