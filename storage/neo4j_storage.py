"""
Neo4j Storage Backend
=====================
Manage knowledge graph storage in Neo4j AuraDB
Inspired by LightRAG architecture but customized for Vietnamese legal domain
"""

import os
import re
import json
from pathlib import Path
from datetime import datetime as dt
from typing import Dict, List, Optional, Any, Set
from dataclasses import dataclass, field
from neo4j import GraphDatabase
from dotenv import load_dotenv
import logging

load_dotenv()
logger = logging.getLogger(__name__)


@dataclass
class Neo4jConfig:
    """Neo4j connection configuration"""
    uri: str
    user: str
    password: str
    database: str = "neo4j"
    workspace: str = "legal"  # Workspace isolation for multi-tenant
    
    @classmethod
    def from_env(cls) -> 'Neo4jConfig':
        """Load config from environment variables"""
        return cls(
            uri=os.getenv("NEO4J_URI", ""),
            user=os.getenv("NEO4J_USER", "neo4j"),
            password=os.getenv("NEO4J_PASSWORD", ""),
            database=os.getenv("NEO4J_DATABASE", "neo4j"),
            workspace=os.getenv("NEO4J_WORKSPACE", "legal")
        )
    
    def is_configured(self) -> bool:
        """Check if Neo4j is properly configured"""
        return bool(self.uri and self.user and self.password)


class Neo4jStorage:
    """
    Neo4j Storage for Legal Knowledge Graph
    
    Features:
    - Workspace isolation (multiple projects in one database)
    - Batch operations for performance
    - Automatic index creation
    - Entity and relationship management
    """
    
    def __init__(self, config: Optional[Neo4jConfig] = None):
        self.config = config or Neo4jConfig.from_env()
        
        if not self.config.is_configured():
            logger.warning("Neo4j not configured. Storage will be disabled.")
            self.driver = None
            self.enabled = False
        else:
            try:
                self.driver = GraphDatabase.driver(
                    self.config.uri,
                    auth=(self.config.user, self.config.password)
                )
                # Test connection
                with self.driver.session(database=self.config.database) as session:
                    session.run("RETURN 1")
                self.enabled = True
                logger.info(f"✓ Connected to Neo4j: {self.config.uri}")
                logger.info(f"  Workspace: {self.config.workspace}")
            except Exception as e:
                logger.error(f"Failed to connect to Neo4j: {e}")
                self.driver = None
                self.enabled = False
    
    def close(self):
        """Close Neo4j connection"""
        if self.driver:
            self.driver.close()
            logger.info("Neo4j connection closed")
    
    def __enter__(self):
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
    
    def _log_failures(self, op_type: str, label: str, items: list, error: str):
        """
        Log failed batch operations to a JSON file for later retry/analysis.
        
        File: logs/neo4j_failures_{date}.jsonl  (one JSON object per line)
        """
        log_dir = Path(__file__).resolve().parent.parent / "logs"
        log_dir.mkdir(exist_ok=True)
        log_file = log_dir / f"neo4j_failures_{dt.now().strftime('%Y%m%d')}.jsonl"
        
        entry = {
            "timestamp": dt.now().isoformat(),
            "operation": op_type,
            "label": label,
            "count": len(items),
            "error": error,
            "items": items,
        }
        try:
            with open(log_file, 'a', encoding='utf-8') as f:
                f.write(json.dumps(entry, ensure_ascii=False, default=str) + '\n')
            logger.info(f"  → Failure logged to {log_file.name} ({len(items)} {op_type}s)")
        except Exception as e2:
            logger.error(f"Failed to write failure log: {e2}")
    
    def _get_node_label(self, entity_type: Optional[str] = None) -> str:
        """Get node label with workspace and optional entity type"""
        base_label = f"Entity_{self.config.workspace}"
        if entity_type:
            # Sanitize entity type for Neo4j label (no special chars)
            safe_type = entity_type.replace(' ', '_').replace('-', '_')
            return f"{base_label}:{safe_type}"
        return base_label
    
    def _get_base_label(self) -> str:
        """Get base node label for queries"""
        return f"Entity_{self.config.workspace}"
    
    def _get_relation_label(self) -> str:
        """Get relationship label prefix (empty = no prefix)"""
        # Return empty string to not add workspace prefix to relationships
        # Relationships like "BAN_HÀNH", "ÁP_DỤNG_ĐỐI_VỚI" are cleaner without prefix
        return ""
    
    @staticmethod
    def sanitize_relationship_type(rel_type: str) -> str:
        """
        Clean relationship type name for Neo4j.
        Remove invalid characters: comma, space, special chars
        
        Examples:
            "KIẾN_NGHỊ,_PHẢN_ÁNH" → "KIẾN_NGHỊ_PHẢN_ÁNH"
            "MUA,_BÁN" → "MUA_BÁN"
            "CO, LIEN, QUAN" → "CO_LIEN_QUAN"
        """
        # Replace comma and space with underscore
        cleaned = rel_type.replace(',', '').replace(' ', '_')
        
        # Remove other special chars except underscore
        cleaned = re.sub(r'[^\w]', '_', cleaned)
        
        # Remove consecutive underscores
        cleaned = re.sub(r'_+', '_', cleaned)
        
        # Remove leading/trailing underscores
        cleaned = cleaned.strip('_')
        
        return cleaned.upper()
    
    def ensure_indexes(self):
        """Create indexes for better performance"""
        if not self.enabled:
            return
        
        label = self._get_base_label()
        with self.driver.session(database=self.config.database) as session:
            # Create indexes for base label
            session.run(f"CREATE INDEX IF NOT EXISTS FOR (n:{label}) ON (n.id)")
            session.run(f"CREATE INDEX IF NOT EXISTS FOR (n:{label}) ON (n.name)")
            session.run(f"CREATE INDEX IF NOT EXISTS FOR (n:{label}) ON (n.entity_type)")
            
            # Create indexes for structural nodes
            session.run("CREATE INDEX IF NOT EXISTS FOR (n:VAN_BAN_GOC) ON (n.id)")  # Main documents
            session.run("CREATE INDEX IF NOT EXISTS FOR (n:VAN_BAN_QUY_PHAM) ON (n.id)")  # Referenced documents
            session.run("CREATE INDEX IF NOT EXISTS FOR (n:CHUONG) ON (n.id)")
            session.run("CREATE INDEX IF NOT EXISTS FOR (n:DIEU_KHOAN) ON (n.id)")
            logger.info(f"✓ Indexes created for {label} and structural nodes")
    
    def clear_workspace(self):
        """Clear all data in current workspace (entities + structural nodes)"""
        if not self.enabled:
            logger.warning("Neo4j not enabled. Skipping clear.")
            return
        
        label = self._get_base_label()
        with self.driver.session(database=self.config.database) as session:
            # Clear entity nodes
            result = session.run(f"MATCH (n:{label}) DETACH DELETE n RETURN count(n) as deleted")
            deleted_entities = result.single()['deleted']
            
            # Clear structural nodes (VAN_BAN_GOC, VAN_BAN_QUY_PHAM, CHUONG, DIEU)
            result = session.run("MATCH (n:VAN_BAN_GOC) DETACH DELETE n RETURN count(n) as deleted")
            deleted_vb_goc = result.single()['deleted']
            result = session.run("MATCH (n:VAN_BAN_QUY_PHAM) DETACH DELETE n RETURN count(n) as deleted")
            deleted_vb = result.single()['deleted'] + deleted_vb_goc
            result = session.run("MATCH (n:CHUONG) DETACH DELETE n RETURN count(n) as deleted")
            deleted_chuong = result.single()['deleted']
            result = session.run("MATCH (n:DIEU_KHOAN) DETACH DELETE n RETURN count(n) as deleted")
            deleted_dieu = result.single()['deleted']
            
            total_deleted = deleted_entities + deleted_vb + deleted_chuong + deleted_dieu
            logger.info(f"✓ Cleared {total_deleted} nodes from workspace '{self.config.workspace}'")
            logger.info(f"  Entities: {deleted_entities}, VAN_BAN: {deleted_vb}, CHUONG: {deleted_chuong}, DIEU: {deleted_dieu}")
    
    def add_entities_batch(self, entities: List[Dict[str, Any]]):
        """
        Add multiple entities in batch using UNWIND for performance.
        Groups entities by type and uses batch Cypher queries.
        
        Args:
            entities: List of entity dicts with keys: id, name, entity_type, properties
        """
        if not self.enabled or not entities:
            return
        
        base_label = self._get_base_label()
        
        # Group entities by type for batch labeling
        from collections import defaultdict
        groups = defaultdict(list)
        for entity in entities:
            entity_type = entity.get('entity_type', 'UNKNOWN')
            safe_type = entity_type.replace(' ', '_').replace('-', '_').replace('/', '_')
            groups[safe_type].append({
                'id': entity['id'],
                'name': entity['name'],
                'entity_type': entity_type,
                'description': entity.get('description', ''),
                'source_ids': entity.get('source_ids', []),
                'source_law': entity.get('source_law', ''),
                'source_chapter': entity.get('source_chapter', ''),
                'source_article': entity.get('source_article', ''),
                'source_article_title': entity.get('source_article_title', ''),
            })
        
        with self.driver.session(database=self.config.database) as session:
            for safe_type, type_entities in groups.items():
                query = f"""
                UNWIND $entities AS e
                MERGE (n:{base_label}:{safe_type} {{id: e.id}})
                SET n.name = e.name,
                    n.entity_type = e.entity_type,
                    n.description = CASE 
                        WHEN n.description IS NULL OR n.description = '' THEN e.description
                        WHEN e.description = '' THEN n.description  
                        ELSE n.description + ' | ' + e.description
                    END,
                    n.source_ids = CASE 
                        WHEN n.source_ids IS NULL THEN e.source_ids
                        ELSE REDUCE(acc = [], x IN (n.source_ids + e.source_ids) | CASE WHEN x IN acc OR x = '' THEN acc ELSE acc + x END)
                    END,
                    n.source_law = CASE WHEN e.source_law <> '' THEN e.source_law ELSE coalesce(n.source_law, '') END,
                    n.source_chapter = CASE WHEN e.source_chapter <> '' THEN e.source_chapter ELSE coalesce(n.source_chapter, '') END,
                    n.source_article = CASE WHEN e.source_article <> '' THEN e.source_article ELSE coalesce(n.source_article, '') END,
                    n.source_article_title = CASE WHEN e.source_article_title <> '' THEN e.source_article_title ELSE coalesce(n.source_article_title, '') END,
                    n.created_at = coalesce(n.created_at, datetime()),
                    n.updated_at = datetime()
                """
                try:
                    session.run(query, entities=type_entities)
                except Exception as e:
                    logger.warning(f"Failed to batch-add {len(type_entities)} entities of type {safe_type}: {e}")
                    self._log_failures('entity', safe_type, type_entities, str(e))
            
            logger.info(f"✓ Added {len(entities)} entities to Neo4j ({len(groups)} types)")
    
    def add_relationships_batch(self, relationships: List[Dict[str, Any]]):
        """
        Add multiple relationships in batch using grouped UNWIND.
        
        Args:
            relationships: List of relationship dicts with keys: 
                          source_id, target_id, relation_type, properties
        """
        if not self.enabled or not relationships:
            return
        
        label = self._get_base_label()
        
        # Group by sanitized relation type
        from collections import defaultdict
        groups = defaultdict(list)
        for rel in relationships:
            rel_type = self.sanitize_relationship_type(rel['relation_type'])
            rel_type = f"{self._get_relation_label()}{rel_type}"
            groups[rel_type].append({
                'source_id': rel['source_id'],
                'target_id': rel['target_id'],
                'description': rel.get('description', ''),
                'keywords': rel.get('keywords', []),
                'source_ids': rel.get('source_ids', []),
                'weight': rel.get('weight', 1.0),
            })
        
        with self.driver.session(database=self.config.database) as session:
            for rel_type, type_rels in groups.items():
                query = f"""
                UNWIND $rels AS r
                MATCH (a:{label} {{id: r.source_id}})
                MATCH (b:{label} {{id: r.target_id}})
                MERGE (a)-[rel:`{rel_type}`]->(b)
                SET rel.description = r.description,
                    rel.keywords = r.keywords,
                    rel.source_ids = CASE
                        WHEN rel.source_ids IS NULL THEN r.source_ids
                        ELSE REDUCE(acc = [], x IN (rel.source_ids + r.source_ids) | CASE WHEN x IN acc OR x = '' THEN acc ELSE acc + x END)
                    END,
                    rel.weight = r.weight,
                    rel.created_at = coalesce(rel.created_at, datetime()),
                    rel.updated_at = datetime()
                """
                try:
                    session.run(query, rels=type_rels)
                except Exception as e:
                    logger.warning(f"Failed to batch-add {len(type_rels)} relationships of type {rel_type}: {e}")
                    self._log_failures('relationship', rel_type, type_rels, str(e))
            
            logger.info(f"✓ Added {len(relationships)} relationships to Neo4j ({len(groups)} types)")
    
    def get_statistics(self) -> Dict[str, Any]:
        """Get database statistics"""
        if not self.enabled:
            return {"enabled": False}
        
        label = self._get_base_label()
        
        with self.driver.session(database=self.config.database) as session:
            # Count entity nodes
            result = session.run(f"MATCH (n:{label}) RETURN count(n) as count")
            entity_count = result.single()['count']
            
            # Count structural nodes
            result = session.run("MATCH (n:VAN_BAN_GOC) RETURN count(n) as count")
            vb_goc_count = result.single()['count']
            result = session.run("MATCH (n:VAN_BAN_QUY_PHAM) RETURN count(n) as count")
            vb_tham_chieu_count = result.single()['count']
            result = session.run("MATCH (n:CHUONG) RETURN count(n) as count")
            chuong_count = result.single()['count']
            result = session.run("MATCH (n:DIEU_KHOAN) RETURN count(n) as count")
            dieu_count = result.single()['count']
            
            total_nodes = entity_count + vb_goc_count + vb_tham_chieu_count + chuong_count + dieu_count
            
            # Count relationships
            result = session.run("MATCH ()-[r]->() RETURN count(r) as count")
            rel_count = result.single()['count']
            
            # Top entity types (by label)
            result = session.run(f"""
                MATCH (n:{label})
                RETURN n.entity_type as type, count(n) as count
                ORDER BY count DESC
                LIMIT 10
            """)
            top_types = [(r['type'], r['count']) for r in result]
            
            # Top relationship types
            result = session.run("""
                MATCH ()-[r]->()
                RETURN type(r) as rel_type, count(r) as count
                ORDER BY count DESC
                LIMIT 10
            """)
            top_rels = [(r['rel_type'], r['count']) for r in result]
            
            return {
                "enabled": True,
                "workspace": self.config.workspace,
                "nodes": total_nodes,
                "entity_nodes": entity_count,
                "structural_nodes": {
                    "VAN_BAN_GOC": vb_goc_count,
                    "VAN_BAN_QUY_PHAM": vb_tham_chieu_count,
                    "CHUONG": chuong_count,
                    "DIEU_KHOAN": dieu_count
                },
                "relationships": rel_count,
                "top_entity_types": top_types,
                "top_relationship_types": top_rels
            }
    
    def query(self, cypher: str, params: Optional[Dict] = None) -> List[Dict]:
        """Execute custom Cypher query"""
        if not self.enabled:
            return []
        
        with self.driver.session(database=self.config.database) as session:
            result = session.run(cypher, params or {})
            return [dict(record) for record in result]
    
    def get_existing_van_ban_goc(self) -> Set[str]:
        """
        Get set of existing VAN_BAN_GOC law_names in the database.
        Used to skip re-processing existing documents.
        
        Returns:
            Set of law_name strings
        """
        if not self.enabled:
            return set()
        
        with self.driver.session(database=self.config.database) as session:
            result = session.run("""
                MATCH (vb:VAN_BAN_GOC)
                RETURN vb.name as name
            """)
            # Extract law_name from "Luật LAW_NAME" format
            names = set()
            for r in result:
                name = r['name'] or ''
                # Remove law_type prefix like "Luật ", "Nghị định ", etc.
                for prefix in ['Luật ', 'Nghị định ', 'Nghị quyết ', 'Quyết định ', 'Thông tư ']:
                    if name.startswith(prefix):
                        name = name[len(prefix):]
                        break
                names.add(name)
            return names

    def get_existing_van_ban_goc_by_law_number(self) -> Dict[str, str]:
        """
        Get existing VAN_BAN_GOC indexed by normalized law_number.
        Primary key for reliable document matching (avoids law_name inconsistency).
        
        Returns:
            Dict[normalized_law_number → vb.name]
        """
        import re
        if not self.enabled:
            return {}
        
        with self.driver.session(database=self.config.database) as session:
            result = session.run("""
                MATCH (vb:VAN_BAN_GOC)
                WHERE vb.law_number IS NOT NULL AND vb.law_number <> ''
                RETURN vb.law_number as law_number, vb.name as name
            """)
            index = {}
            for r in result:
                raw = r['law_number'] or ''
                normalized = raw.strip().replace('-', '/').replace(' ', '')
                if normalized:
                    index[normalized] = r['name'] or ''
            return index
    
    def add_legal_document_structure(self, doc: Dict[str, Any]) -> None:
        """
        Add hierarchical structure: VAN_BAN_GOC -> CHUONG -> DIEU_KHOAN
        
        VAN_BAN_GOC: Main source documents (extracted from DOCX)
        VAN_BAN_QUY_PHAM: Referenced documents (mentioned in law text)
        
        Args:
            doc: Parsed legal document with law_metadata, chapters, articles
        """
        if not self.enabled:
            return
        
        metadata = doc.get("law_metadata", {})
        law_name = metadata.get("law_name", "Unknown")
        law_number = metadata.get("law_number", "")
        law_type = metadata.get("law_type", "")
        
        # Create full name with law_type prefix (e.g., "Nghị định Sửa đổi...")
        full_law_name = f"{law_type} {law_name}".strip() if law_type else law_name
        
        # Generate IDs
        import hashlib
        def gen_id(text: str, prefix: str) -> str:
            hash_val = hashlib.md5(text.encode()).hexdigest()[:12]
            return f"{prefix}_{hash_val}"
        
        law_id = gen_id(law_name, "VB")
        
        with self.driver.session(database=self.config.database) as session:
            # 1. Create VAN_BAN_GOC node (main source document)
            session.run("""
                MERGE (vb:VAN_BAN_GOC {id: $id})
                SET vb.name = $name,
                    vb.law_number = $law_number,
                    vb.law_type = $law_type,
                    vb.issued_date = $issued_date,
                    vb.effective_date = $effective_date,
                    vb.issuer = $issuer,
                    vb.is_main_document = true,
                    vb.created_at = datetime()
            """, 
                id=law_id,
                name=full_law_name,
                law_number=law_number,
                law_type=law_type,
                issued_date=metadata.get("issued_date", ""),
                effective_date=metadata.get("effective_date", ""),
                issuer=metadata.get("issuer", "")
            )
            
            chapters = doc.get("chapters", [])
            article_count = 0
            
            for chapter in chapters:
                chapter_number = chapter.get("chapter_number", "")
                chapter_name = chapter.get("chapter_name", "")
                chapter_id = gen_id(f"{law_name}_{chapter_number}", "CH")
                
                # 2. Create CHUONG node
                session.run("""
                    MERGE (ch:CHUONG {id: $id})
                    SET ch.name = $name,
                        ch.chapter_number = $chapter_number,
                        ch.chapter_name = $chapter_name,
                        ch.law_name = $law_name,
                        ch.created_at = datetime()
                """,
                    id=chapter_id,
                    name=f"{chapter_number}: {chapter_name}" if chapter_name and chapter_name != "." else chapter_number,
                    chapter_number=chapter_number,
                    chapter_name=chapter_name if chapter_name != "." else "",
                    law_name=law_name
                )
                
                # 3. Link VAN_BAN_GOC -> CHUONG
                session.run("""
                    MATCH (vb:VAN_BAN_GOC {id: $vb_id})
                    MATCH (ch:CHUONG {id: $ch_id})
                    MERGE (vb)-[r:CHUA_CHUONG]->(ch)
                """,
                    vb_id=law_id,
                    ch_id=chapter_id
                )
                
                # 4. Create DIEU_KHOAN nodes and link to CHUONG
                articles = chapter.get("articles", [])
                for article in articles:
                    article_number_raw = article.get("article_number", "")
                    article_title = article.get("article_title", "")
                    article_content = article.get("full_content", "")[:2000]  # Store up to 2000 chars
                    
                    # Normalize article_number: strip "Điều " prefix for consistent ID matching
                    # "Điều 1" → "1", "1" → "1"
                    article_number = re.sub(r'^Điều\s+', '', article_number_raw).strip()
                    article_id = gen_id(f"{law_name}_{article_number}", "D")
                    
                    # Create DIEU_KHOAN node
                    session.run("""
                        MERGE (d:DIEU_KHOAN {id: $id})
                        SET d.name = $name,
                            d.article_number = $article_number,
                            d.article_title = $article_title,
                            d.content = $content,
                            d.law_name = $law_name,
                            d.chapter_number = $chapter_number,
                            d.created_at = datetime()
                    """,
                        id=article_id,
                        name=f"Điều {article_number}: {article_title}" if article_title else f"Điều {article_number}",
                        article_number=article_number,
                        article_title=article_title,
                        content=article_content,
                        law_name=law_name,
                        chapter_number=chapter_number
                    )
                    
                    # Link CHUONG -> DIEU_KHOAN
                    session.run("""
                        MATCH (ch:CHUONG {id: $ch_id})
                        MATCH (d:DIEU_KHOAN {id: $d_id})
                        MERGE (ch)-[r:CHUA_DIEU]->(d)
                    """,
                        ch_id=chapter_id,
                        d_id=article_id
                    )
                    
                    article_count += 1
            
            logger.info(f"✓ Created document structure: {law_name}")
            logger.info(f"  VAN_BAN: 1, CHUONG: {len(chapters)}, DIEU: {article_count}")
    
    def link_entity_to_article(self, entity_id: str, article_number: str, law_name: str) -> None:
        """Link an entity to its source article (DIEU_KHOAN)"""
        if not self.enabled:
            return
        
        import hashlib
        def gen_id(text: str, prefix: str) -> str:
            hash_val = hashlib.md5(text.encode()).hexdigest()[:12]
            return f"{prefix}_{hash_val}"
        
        article_id = gen_id(f"{law_name}_{article_number}", "D")
        base_label = self._get_base_label()
        
        with self.driver.session(database=self.config.database) as session:
            session.run(f"""
                MATCH (e:{base_label} {{id: $entity_id}})
                MATCH (d:DIEU_KHOAN {{id: $article_id}})
                MERGE (e)-[r:TRICH_TU]->(d)
            """,
                entity_id=entity_id,
                article_id=article_id
            )

    def link_entities_to_article_batch(
        self, 
        entity_ids: List[str], 
        article_number: str, 
        law_name: str
    ) -> int:
        """
        Create EXTRACTED_FROM relationships between entities and their source article.
        Uses UNWIND for batch performance.
        
        Args:
            entity_ids: List of entity IDs to link
            article_number: Article number (can be "Điều 55", "55. Title", "55", etc.)
            law_name: Name of the law document
            
        Returns:
            Number of relationships created
        """
        if not self.enabled or not entity_ids:
            return 0
        
        import hashlib
        import re
        
        def gen_id(text: str, prefix: str) -> str:
            hash_val = hashlib.md5(text.encode()).hexdigest()[:12]
            return f"{prefix}_{hash_val}"
        
        def extract_article_num_only(source_str: str) -> str:
            """
            Extract just the article NUMBER from various formats:
            - "Điều 55. Điều kiện..." → "55"
            - "36. Chương trình..." → "36"
            - "Điều 3" → "3"
            - "55" → "55"
            """
            # Try "Điều X" format first
            match = re.match(r'^Điều\s+(\d+[a-zA-Z]?(?:\.\d+)?(?:\s?bis|\s?ter)?)', source_str)
            if match:
                return match.group(1)
            
            # Try "X. Title" or just "X" format
            match = re.match(r'^(\d+[a-zA-Z]?(?:\.\d+)?(?:\s?bis|\s?ter)?)', source_str)
            if match:
                return match.group(1)
            
            # Fallback: return as-is
            return source_str.strip()
        
        clean_article_number = extract_article_num_only(article_number)
        article_id = gen_id(f"{law_name}_{clean_article_number}", "D")
        base_label = self._get_base_label()
        
        created_count = 0
        
        with self.driver.session(database=self.config.database) as session:
            try:
                # Use UNWIND for batch performance
                result = session.run(f"""
                    UNWIND $entity_ids AS eid
                    MATCH (e:{base_label} {{id: eid}})
                    MATCH (d:DIEU_KHOAN {{id: $article_id}})
                    MERGE (e)-[r:EXTRACTED_FROM]->(d)
                    SET r.created_at = coalesce(r.created_at, datetime())
                    RETURN count(r) as count
                """,
                    entity_ids=entity_ids,
                    article_id=article_id
                )
                record = result.single()
                if record:
                    created_count = record['count']
            except Exception as e:
                logger.warning(f"Failed to link {len(entity_ids)} entities to {clean_article_number}: {e}")
        
        return created_count


# Singleton instance
_neo4j_storage = None


def get_neo4j_storage() -> Neo4jStorage:
    """Get singleton Neo4j storage instance"""
    global _neo4j_storage
    if _neo4j_storage is None:
        _neo4j_storage = Neo4jStorage()
    return _neo4j_storage
