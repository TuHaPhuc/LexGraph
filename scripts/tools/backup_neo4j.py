"""
Neo4j Backup Script
===================
Export toàn bộ nodes và relationships từ Neo4j AuraDB về file JSON.

Usage:
    cd /home/anhcuong/legal-graph
    source legal-graph/bin/activate
    python scripts/backup_neo4j.py
    
Output:
    backups/neo4j_backup_YYYYMMDD_HHMMSS/
    ├── nodes.json          # Tất cả nodes
    ├── relationships.json  # Tất cả relationships
    ├── summary.json        # Thống kê backup
    └── cypher_restore.txt  # Câu lệnh Cypher để restore (tham khảo)
"""

import os
import sys
import json
import logging
from pathlib import Path
from datetime import datetime
from collections import defaultdict

# Add project root
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from dotenv import load_dotenv
load_dotenv(PROJECT_ROOT / ".env", override=True)

from neo4j import GraphDatabase

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

BATCH_SIZE = 500  # Số records mỗi lần fetch


def connect_neo4j():
    """Kết nối Neo4j từ .env"""
    uri = os.getenv("NEO4J_URI", "")
    user = os.getenv("NEO4J_USER", "neo4j")
    password = os.getenv("NEO4J_PASSWORD", "")
    database = os.getenv("NEO4J_DATABASE", "neo4j")
    
    if not uri or not password:
        logger.error("❌ NEO4J_URI hoặc NEO4J_PASSWORD chưa được cấu hình trong .env")
        sys.exit(1)
    
    logger.info(f"🔌 Đang kết nối: {uri}")
    driver = GraphDatabase.driver(uri, auth=(user, password))
    
    # Test connection
    with driver.session(database=database) as session:
        session.run("RETURN 1")
    logger.info("✅ Kết nối Neo4j thành công")
    
    return driver, database


def export_nodes(session) -> list:
    """Export tất cả nodes"""
    logger.info("📦 Đang export nodes...")
    
    result = session.run("""
        MATCH (n)
        RETURN 
            elementId(n) AS elementId,
            labels(n) AS labels,
            properties(n) AS properties
    """)
    
    nodes = []
    for record in result:
        node = {
            "elementId": record["elementId"],
            "labels": record["labels"],
            "properties": dict(record["properties"])
        }
        nodes.append(node)
    
    logger.info(f"  ✅ Đã export {len(nodes)} nodes")
    return nodes


def export_relationships(session) -> list:
    """Export tất cả relationships"""
    logger.info("🔗 Đang export relationships...")
    
    result = session.run("""
        MATCH (a)-[r]->(b)
        RETURN 
            elementId(r) AS elementId,
            type(r) AS type,
            properties(r) AS properties,
            elementId(a) AS startNodeElementId,
            labels(a) AS startLabels,
            a.id AS startId,
            a.name AS startName,
            elementId(b) AS endNodeElementId,
            labels(b) AS endLabels,
            b.id AS endId,
            b.name AS endName
    """)
    
    relationships = []
    for record in result:
        rel = {
            "elementId": record["elementId"],
            "type": record["type"],
            "properties": dict(record["properties"]),
            "startNode": {
                "elementId": record["startNodeElementId"],
                "labels": record["startLabels"],
                "id": record["startId"],
                "name": record["startName"]
            },
            "endNode": {
                "elementId": record["endNodeElementId"],
                "labels": record["endLabels"],
                "id": record["endId"],
                "name": record["endName"]
            }
        }
        relationships.append(rel)
    
    logger.info(f"  ✅ Đã export {len(relationships)} relationships")
    return relationships


def generate_summary(nodes: list, relationships: list) -> dict:
    """Tạo thống kê backup"""
    # Thống kê labels
    label_counts = defaultdict(int)
    for node in nodes:
        for label in node["labels"]:
            label_counts[label] += 1
    
    # Thống kê relationship types
    rel_type_counts = defaultdict(int)
    for rel in relationships:
        rel_type_counts[rel["type"]] += 1
    
    summary = {
        "backup_time": datetime.now().isoformat(),
        "neo4j_uri": os.getenv("NEO4J_URI", ""),
        "total_nodes": len(nodes),
        "total_relationships": len(relationships),
        "node_labels": dict(sorted(label_counts.items(), key=lambda x: -x[1])),
        "relationship_types": dict(sorted(rel_type_counts.items(), key=lambda x: -x[1]))
    }
    return summary


def main():
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_dir = PROJECT_ROOT / "backups" / f"neo4j_backup_{timestamp}"
    backup_dir.mkdir(parents=True, exist_ok=True)
    
    logger.info(f"📁 Backup directory: {backup_dir}")
    
    driver, database = connect_neo4j()
    
    try:
        with driver.session(database=database) as session:
            # Export nodes
            nodes = export_nodes(session)
            
            # Export relationships
            relationships = export_relationships(session)
            
            # Generate summary
            summary = generate_summary(nodes, relationships)
        
        # Save files
        nodes_file = backup_dir / "nodes.json"
        with open(nodes_file, "w", encoding="utf-8") as f:
            json.dump(nodes, f, ensure_ascii=False, indent=2, default=str)
        logger.info(f"  💾 Saved: {nodes_file}")
        
        rels_file = backup_dir / "relationships.json"
        with open(rels_file, "w", encoding="utf-8") as f:
            json.dump(relationships, f, ensure_ascii=False, indent=2, default=str)
        logger.info(f"  💾 Saved: {rels_file}")
        
        summary_file = backup_dir / "summary.json"
        with open(summary_file, "w", encoding="utf-8") as f:
            json.dump(summary, f, ensure_ascii=False, indent=2)
        logger.info(f"  💾 Saved: {summary_file}")
        
        # Print summary
        print("\n" + "=" * 60)
        print(f"  ✅ BACKUP HOÀN TẤT")
        print(f"=" * 60)
        print(f"  📁 Thư mục: {backup_dir}")
        print(f"  📊 Nodes:         {summary['total_nodes']:,}")
        print(f"  🔗 Relationships: {summary['total_relationships']:,}")
        print(f"\n  📋 Node labels:")
        for label, count in summary['node_labels'].items():
            print(f"     - {label}: {count:,}")
        print(f"\n  📋 Relationship types:")
        for rtype, count in summary['relationship_types'].items():
            print(f"     - {rtype}: {count:,}")
        print(f"=" * 60)
        
        # Tính dung lượng
        total_size = sum(f.stat().st_size for f in backup_dir.iterdir())
        if total_size > 1024 * 1024:
            print(f"  💿 Dung lượng: {total_size / (1024*1024):.1f} MB")
        else:
            print(f"  💿 Dung lượng: {total_size / 1024:.1f} KB")
        print()
        
    finally:
        driver.close()
        logger.info("🔌 Đã đóng kết nối Neo4j")


if __name__ == "__main__":
    main()
