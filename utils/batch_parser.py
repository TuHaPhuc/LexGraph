"""
Batch Output Parser for Legal Knowledge Graph
=============================================
Parse Vertex AI batch output JSONL files and extract entities/relationships.

This module handles:
1. Download batch results from GCS
2. Parse JSONL output format
3. Extract entities and relationships using same logic as entity_extractor
4. Transform to Neo4j-compatible format

Usage:
    from utils.batch_parser import BatchOutputParser
    
    parser = BatchOutputParser()
    results = parser.parse_batch_output("data/batch_outputs/job_output.jsonl")
"""

import json
import logging
import hashlib
from pathlib import Path
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime

# Allow running as standalone script
import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

from prompts.legal_extraction_prompts import (
    TUPLE_DELIMITER,
    COMPLETION_DELIMITER,
)
from config.entity_types import (
    is_valid_entity_type,
    register_entity_type,
    EntityType,
    LEGAL_ENTITY_TYPES,
)

logger = logging.getLogger(__name__)


@dataclass
class ParsedEntity:
    """Parsed entity from batch output"""
    id: str
    name: str
    entity_type: str
    description: str
    source_article: str
    source_law: str
    source_ids: List[str] = field(default_factory=list)
    
    @classmethod
    def from_extraction(
        cls,
        name: str,
        entity_type: str,
        description: str,
        article_number: str,
        law_name: str
    ) -> 'ParsedEntity':
        """Create from extraction result"""
        # Generate unique ID
        entity_id = hashlib.md5(
            f"{name}_{entity_type}".encode()
        ).hexdigest()[:12]
        
        # Create source_id in standard format
        source_id = f"{article_number} - {law_name}"
        
        return cls(
            id=entity_id,
            name=name,
            entity_type=entity_type,
            description=description,
            source_article=article_number,
            source_law=law_name,
            source_ids=[source_id]
        )
    
    def to_neo4j_format(self) -> Dict[str, Any]:
        """Convert to Neo4j storage format"""
        return {
            "id": self.id,
            "name": self.name,
            "entity_type": self.entity_type,
            "description": self.description,
            "source_ids": self.source_ids,
        }


@dataclass
class ParsedRelationship:
    """Parsed relationship from batch output"""
    id: str
    source_entity: str
    source_entity_id: str
    target_entity: str
    target_entity_id: str
    relation_type: str
    keywords: str
    description: str
    source_article: str
    source_law: str
    source_ids: List[str] = field(default_factory=list)
    weight: float = 1.0
    
    @classmethod
    def from_extraction(
        cls,
        source_entity: str,
        target_entity: str,
        keywords: str,
        description: str,
        article_number: str,
        law_name: str,
        entity_lookup: Dict[str, str]  # name -> id mapping
    ) -> Optional['ParsedRelationship']:
        """Create from extraction result"""
        # Get entity IDs
        source_id = entity_lookup.get(source_entity)
        target_id = entity_lookup.get(target_entity)
        
        if not source_id or not target_id:
            logger.warning(
                f"Relationship references unknown entities: "
                f"'{source_entity}' -> '{target_entity}'"
            )
            return None
        
        # Generate relationship ID (sorted for consistency)
        sorted_entities = sorted([source_entity, target_entity])
        rel_id = hashlib.md5(
            f"{sorted_entities[0]}_{sorted_entities[1]}_{keywords}".encode()
        ).hexdigest()[:12]
        
        # Normalize keywords to relationship type
        relation_type = cls._normalize_relation_type(keywords)
        
        # Create source_id
        source_id_str = f"{article_number} - {law_name}"
        
        return cls(
            id=rel_id,
            source_entity=source_entity,
            source_entity_id=source_id,
            target_entity=target_entity,
            target_entity_id=target_id,
            relation_type=relation_type,
            keywords=keywords,
            description=description,
            source_article=article_number,
            source_law=law_name,
            source_ids=[source_id_str],
        )
    
    @staticmethod
    def _normalize_relation_type(keywords: str) -> str:
        """Normalize keywords to valid Neo4j relationship type"""
        # Convert to uppercase, replace spaces and special chars
        rel_type = keywords.upper()
        rel_type = rel_type.replace(' ', '_').replace(',', '_')
        rel_type = ''.join(c if c.isalnum() or c == '_' else '_' for c in rel_type)
        # Remove consecutive underscores
        while '__' in rel_type:
            rel_type = rel_type.replace('__', '_')
        rel_type = rel_type.strip('_')
        
        return rel_type or "LIEN_QUAN"
    
    def to_neo4j_format(self) -> Dict[str, Any]:
        """Convert to Neo4j storage format"""
        return {
            "source_id": self.source_entity_id,
            "target_id": self.target_entity_id,
            "relation_type": self.relation_type,
            "keywords": self.keywords,
            "description": self.description,
            "source_ids": self.source_ids,
            "weight": self.weight,
        }


@dataclass
class ArticleExtractionResult:
    """Extraction result for a single article"""
    article_id: str
    article_number: str
    article_title: str
    law_name: str
    entities: List[ParsedEntity] = field(default_factory=list)
    relationships: List[ParsedRelationship] = field(default_factory=list)
    raw_response: str = ""
    success: bool = True
    error: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "article_id": self.article_id,
            "article_number": self.article_number,
            "article_title": self.article_title,
            "law_name": self.law_name,
            "entities": [e.to_neo4j_format() for e in self.entities],
            "relationships": [r.to_neo4j_format() for r in self.relationships],
            "entity_count": len(self.entities),
            "relationship_count": len(self.relationships),
            "success": self.success,
            "error": self.error,
        }


@dataclass
class BatchParseResult:
    """Result of parsing entire batch output"""
    job_name: str
    total_requests: int
    successful: int
    failed: int
    total_entities: int
    total_relationships: int
    articles: List[ArticleExtractionResult] = field(default_factory=list)
    errors: List[Dict[str, Any]] = field(default_factory=list)
    parsed_at: str = field(default_factory=lambda: datetime.now().isoformat())
    
    # Alias for backwards compatibility
    @property
    def total_responses(self) -> int:
        """Alias for total_requests (backwards compatibility)"""
        return self.total_requests
    
    @property
    def successful_parses(self) -> int:
        """Alias for successful (backwards compatibility)"""
        return self.successful
    
    @property
    def failed_parses(self) -> int:
        """Alias for failed (backwards compatibility)"""
        return self.failed
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "job_name": self.job_name,
            "total_requests": self.total_requests,
            "successful": self.successful,
            "failed": self.failed,
            "total_entities": self.total_entities,
            "total_relationships": self.total_relationships,
            "articles": [a.to_dict() for a in self.articles],
            "errors": self.errors,
            "parsed_at": self.parsed_at,
        }
    
    def to_neo4j_format(self) -> Dict[str, Any]:
        """
        Convert all parsed results to Neo4j-compatible format.
        
        Returns:
            Dict with 'entities' and 'relationships' lists ready for batch insert
        """
        all_entities = []
        all_relationships = []
        
        for article in self.articles:
            for entity in article.entities:
                all_entities.append(entity.to_neo4j_format())
            for rel in article.relationships:
                all_relationships.append(rel.to_neo4j_format())
        
        return {
            "entities": all_entities,
            "relationships": all_relationships,
        }


class BatchOutputParser:
    """
    Parser for Vertex AI batch output JSONL files.
    
    Batch output format (each line):
    {
        "status": "",  // empty = success
        "processed_time": "2024-...",
        "request": {
            "contents": [{"role": "user", "parts": [{"text": "..."}]}],
            "generationConfig": {...}
        },
        "response": {
            "candidates": [{"content": {"parts": [{"text": "...extracted entities..."}]}}],
            "usageMetadata": {"promptTokenCount": N, "candidatesTokenCount": M}
        }
    }
    """
    
    def __init__(self):
        self.stats = {
            "total_processed": 0,
            "successful": 0,
            "failed": 0,
            "total_entities": 0,
            "total_relationships": 0,
        }
    
    def parse_batch_output(
        self,
        output_path: str,
        job_name: Optional[str] = None
    ) -> BatchParseResult:
        """
        Parse batch output JSONL file.
        
        Args:
            output_path: Path to JSONL file or directory containing JSONL files
            job_name: Optional job name (defaults to filename)
            
        Returns:
            BatchParseResult with all extracted entities and relationships
        """
        output_path = Path(output_path)
        
        if not output_path.exists():
            raise FileNotFoundError(f"Output path not found: {output_path}")
        
        # Handle directory or single file
        if output_path.is_dir():
            jsonl_files = list(output_path.glob("*.jsonl"))
            if not jsonl_files:
                raise FileNotFoundError(f"No JSONL files found in: {output_path}")
            logger.info(f"Found {len(jsonl_files)} JSONL files in {output_path}")
        else:
            jsonl_files = [output_path]
        
        job_name = job_name or output_path.stem
        
        # Parse all files
        all_articles = []
        all_errors = []
        
        for jsonl_file in jsonl_files:
            logger.info(f"Parsing: {jsonl_file.name}")
            articles, errors = self._parse_jsonl_file(jsonl_file)
            all_articles.extend(articles)
            all_errors.extend(errors)
        
        # Aggregate statistics
        total_entities = sum(len(a.entities) for a in all_articles)
        total_relationships = sum(len(a.relationships) for a in all_articles)
        
        result = BatchParseResult(
            job_name=job_name,
            total_requests=len(all_articles) + len(all_errors),
            successful=len(all_articles),
            failed=len(all_errors),
            total_entities=total_entities,
            total_relationships=total_relationships,
            articles=all_articles,
            errors=all_errors,
        )
        
        logger.info(
            f"✓ Parsed batch output: {result.successful} successful, "
            f"{result.failed} failed, {total_entities} entities, "
            f"{total_relationships} relationships"
        )
        
        return result
    
    def _parse_jsonl_file(
        self,
        jsonl_path: Path
    ) -> Tuple[List[ArticleExtractionResult], List[Dict[str, Any]]]:
        """Parse a single JSONL file"""
        articles = []
        errors = []
        
        with open(jsonl_path, 'r', encoding='utf-8') as f:
            for line_num, line in enumerate(f, 1):
                line = line.strip()
                if not line:
                    continue
                
                try:
                    record = json.loads(line)
                    
                    # Check for error status
                    status = record.get('status', '')
                    if status:
                        errors.append({
                            "line": line_num,
                            "status": status,
                            "request": record.get('request', {}),
                        })
                        continue
                    
                    # Parse successful response
                    article = self._parse_response_record(record, line_num)
                    if article:
                        articles.append(article)
                        
                except json.JSONDecodeError as e:
                    errors.append({
                        "line": line_num,
                        "error": f"JSON decode error: {e}",
                    })
                except Exception as e:
                    errors.append({
                        "line": line_num,
                        "error": str(e),
                    })
        
        return articles, errors
    
    def _parse_response_record(
        self,
        record: Dict[str, Any],
        line_num: int
    ) -> Optional[ArticleExtractionResult]:
        """Parse a single response record"""
        try:
            # Extract response text
            response = record.get('response', {})
            candidates = response.get('candidates', [])
            
            if not candidates:
                logger.warning(f"Line {line_num}: No candidates in response")
                return None
            
            content = candidates[0].get('content', {})
            parts = content.get('parts', [])
            
            if not parts:
                logger.warning(f"Line {line_num}: No parts in content")
                return None
            
            response_text = parts[0].get('text', '')
            
            # Extract article metadata from request
            request = record.get('request', {})
            metadata = self._extract_article_metadata(request)
            
            # Parse entities and relationships
            entities, relationships = self._parse_extraction_result(
                response_text,
                metadata['article_number'],
                metadata['law_name']
            )
            
            return ArticleExtractionResult(
                article_id=metadata['article_id'],
                article_number=metadata['article_number'],
                article_title=metadata['article_title'],
                law_name=metadata['law_name'],
                entities=entities,
                relationships=relationships,
                raw_response=response_text,
                success=True,
            )
            
        except Exception as e:
            logger.error(f"Line {line_num}: Error parsing response: {e}")
            return None
    
    def _extract_article_metadata(self, request: Dict[str, Any]) -> Dict[str, str]:
        """Extract article metadata from request prompt"""
        # Try to extract from request contents
        contents = request.get('contents', [])
        prompt_text = ""
        
        for content in contents:
            if content.get('role') == 'user':
                parts = content.get('parts', [])
                for part in parts:
                    if 'text' in part:
                        prompt_text = part['text']
                        break
        
        # Parse metadata from prompt
        # Format: "Văn bản: {law_name}\nChương: {chapter}\n\n{article_number}. {article_title}\n..."
        metadata = {
            'article_id': '',
            'article_number': '',
            'article_title': '',
            'law_name': '',
        }
        
        lines = prompt_text.split('\n')
        for line in lines:
            line = line.strip()
            if line.startswith('Văn bản:'):
                metadata['law_name'] = line.replace('Văn bản:', '').strip()
            elif line.startswith('Điều '):
                # Parse "Điều X. Title"
                parts = line.split('.', 1)
                metadata['article_number'] = parts[0].strip()
                if len(parts) > 1:
                    metadata['article_title'] = parts[1].strip()
                # Generate article_id
                metadata['article_id'] = hashlib.md5(
                    f"{metadata['article_number']}_{metadata['law_name']}".encode()
                ).hexdigest()[:12]
                break
        
        return metadata
    
    def _parse_extraction_result(
        self,
        raw_response: str,
        article_number: str,
        law_name: str
    ) -> Tuple[List[ParsedEntity], List[ParsedRelationship]]:
        """
        Parse LLM response to extract entities and relationships.
        Same logic as EntityExtractor._parse_extraction_result
        """
        entities = []
        relationships = []
        entity_lookup = {}  # name -> id mapping
        
        # Remove completion delimiter
        content = raw_response.replace(COMPLETION_DELIMITER, "").strip()
        
        # Split by lines
        lines = content.split("\n")
        
        # First pass: extract entities
        for line in lines:
            line = line.strip()
            if not line:
                continue
            
            if line.lower().startswith("entity"):
                entity = self._parse_entity_line(line, article_number, law_name)
                if entity:
                    entities.append(entity)
                    entity_lookup[entity.name] = entity.id
        
        # Second pass: extract relationships (need entity lookup)
        for line in lines:
            line = line.strip()
            if not line:
                continue
            
            if line.lower().startswith("relationship"):
                rel = self._parse_relationship_line(
                    line, article_number, law_name, entity_lookup
                )
                if rel:
                    relationships.append(rel)
        
        return entities, relationships
    
    def _parse_entity_line(
        self,
        line: str,
        article_number: str,
        law_name: str
    ) -> Optional[ParsedEntity]:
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
                
                # Validate entity type
                if not is_valid_entity_type(entity_type):
                    # Auto-register or infer type
                    if not register_entity_type(entity_type):
                        entity_type = self._infer_entity_type(name, description)
                
                return ParsedEntity.from_extraction(
                    name=name,
                    entity_type=entity_type,
                    description=description,
                    article_number=article_number,
                    law_name=law_name,
                )
        except Exception as e:
            logger.warning(f"Failed to parse entity line: {line}. Error: {e}")
        
        return None
    
    def _parse_relationship_line(
        self,
        line: str,
        article_number: str,
        law_name: str,
        entity_lookup: Dict[str, str]
    ) -> Optional[ParsedRelationship]:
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
                
                return ParsedRelationship.from_extraction(
                    source_entity=parts[1].strip(),
                    target_entity=parts[2].strip(),
                    keywords=parts[3].strip(),
                    description=description,
                    article_number=article_number,
                    law_name=law_name,
                    entity_lookup=entity_lookup,
                )
        except Exception as e:
            logger.warning(f"Failed to parse relationship line: {line}. Error: {e}")
        
        return None
    
    def _infer_entity_type(self, name: str, description: str) -> str:
        """Infer entity type from name and description"""
        text = f"{name} {description}".lower()
        
        for entity_type, info in LEGAL_ENTITY_TYPES.items():
            for keyword in info.keywords:
                if keyword.lower() in text:
                    return entity_type.value
        
        return EntityType.CA_NHAN.value


def save_parse_result(result: BatchParseResult, output_path: str):
    """Save parse result to JSON file"""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(result.to_dict(), f, ensure_ascii=False, indent=2)
    
    logger.info(f"✓ Saved parse result to: {output_path}")


if __name__ == "__main__":
    # Test parsing
    import argparse
    
    logging.basicConfig(level=logging.INFO)
    
    parser_arg = argparse.ArgumentParser(description="Parse batch output JSONL")
    parser_arg.add_argument("input", help="Input JSONL file or directory")
    parser_arg.add_argument("-o", "--output", help="Output JSON file (optional)")
    
    args = parser_arg.parse_args()
    
    parser = BatchOutputParser()
    result = parser.parse_batch_output(args.input)
    
    print(f"\n{'='*60}")
    print(f"Parse Result Summary")
    print(f"{'='*60}")
    print(f"  Total requests: {result.total_requests}")
    print(f"  Successful: {result.successful}")
    print(f"  Failed: {result.failed}")
    print(f"  Total entities: {result.total_entities}")
    print(f"  Total relationships: {result.total_relationships}")
    print(f"{'='*60}")
    
    if args.output:
        save_parse_result(result, args.output)
