"""
Test Neo4j Queries
==================
Kiểm tra và test các queries trên Neo4j Aura database
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from storage.neo4j_storage import Neo4jConfig, Neo4jStorage

def test_basic_queries():
    """Test basic Neo4j queries"""
    
    print("\n" + "="*70)
    print("NEO4J QUERY TESTS")
    print("="*70)
    
    # Initialize Neo4j storage
    config = Neo4jConfig.from_env()
    config.workspace = "legal"
    
    with Neo4jStorage(config) as neo4j:
        if not neo4j.enabled:
            print("❌ Neo4j not enabled. Check credentials in .env")
            return
        
        print(f"\n✓ Connected to: {config.uri}")
        print(f"  Workspace: {config.workspace}")
        
        # Test 1: Count all nodes
        print("\n" + "="*70)
        print("TEST 1: Count All Nodes")
        print("="*70)
        
        result = neo4j.query("MATCH (n) RETURN count(n) as total")
        print(f"Total Nodes: {result[0]['total']}")
        
        # Test 2: Count by entity type
        print("\n" + "="*70)
        print("TEST 2: Count Nodes by Type")
        print("="*70)
        
        result = neo4j.query("""
            MATCH (n:Entity) 
            RETURN n.type as entity_type, count(n) as count 
            ORDER BY count DESC 
            LIMIT 10
        """)
        
        print(f"{'Entity Type':<30} {'Count':>10}")
        print("-"*42)
        for row in result:
            entity_type = row['entity_type'] or 'NULL'
            count = row['count']
            print(f"{entity_type:<30} {count:>10}")
        
        # Test 3: Count relationships
        print("\n" + "="*70)
        print("TEST 3: Count All Relationships")
        print("="*70)
        
        result = neo4j.query("MATCH ()-[r]->() RETURN count(r) as total")
        print(f"Total Relationships: {result[0]['total']}")
        
        # Test 4: Count relationships by type
        print("\n" + "="*70)
        print("TEST 4: Count Relationships by Type")
        print("="*70)
        
        result = neo4j.query("""
            MATCH ()-[r]->() 
            RETURN type(r) as rel_type, count(r) as count 
            ORDER BY count DESC 
            LIMIT 10
        """)
        
        print(f"{'Relationship Type':<30} {'Count':>10}")
        print("-"*42)
        for row in result:
            rel_type = row['rel_type']
            count = row['count']
            print(f"{rel_type:<30} {count:>10}")
        
        # Test 5: Sample nodes with details
        print("\n" + "="*70)
        print("TEST 5: Sample Nodes (5 random)")
        print("="*70)
        
        result = neo4j.query("""
            MATCH (n:Entity) 
            RETURN n.id as id, n.name as name, n.type as type 
            LIMIT 5
        """)
        
        for i, row in enumerate(result, 1):
            print(f"\n{i}. {row['name']}")
            print(f"   Type: {row['type']}")
            print(f"   ID: {row['id']}")
        
        # Test 6: Sample relationships with source and target
        print("\n" + "="*70)
        print("TEST 6: Sample Relationships (5 random)")
        print("="*70)
        
        result = neo4j.query("""
            MATCH (a:Entity)-[r]->(b:Entity)
            RETURN a.name as source_name, 
                   type(r) as rel_type, 
                   b.name as target_name,
                   r.weight as weight
            LIMIT 5
        """)
        
        for i, row in enumerate(result, 1):
            source = row['source_name'] or 'Unknown'
            rel = row['rel_type']
            target = row['target_name'] or 'Unknown'
            weight = row['weight'] or 1.0
            print(f"\n{i}. {source[:40]}")
            print(f"   --[{rel}]-> (weight: {weight})")
            print(f"   {target[:40]}")
        
        # Test 7: Find most connected nodes
        print("\n" + "="*70)
        print("TEST 7: Most Connected Nodes (Top 10)")
        print("="*70)
        
        result = neo4j.query("""
            MATCH (n:Entity)-[r]-()
            RETURN n.name as name, 
                   n.type as type, 
                   count(r) as connections
            ORDER BY connections DESC
            LIMIT 10
        """)
        
        print(f"{'Entity Name':<40} {'Type':<20} {'Connections':>12}")
        print("-"*72)
        for row in result:
            name = (row['name'] or 'Unknown')[:38]
            entity_type = (row['type'] or 'Unknown')[:18]
            connections = row['connections']
            print(f"{name:<40} {entity_type:<20} {connections:>12}")
        
        # Test 8: Check for nodes with specific type
        print("\n" + "="*70)
        print("TEST 8: Sample Legal Document Nodes")
        print("="*70)
        
        result = neo4j.query("""
            MATCH (n:Entity)
            WHERE n.type = 'VAN_BAN_QUY_PHAM'
            RETURN n.name as name, n.id as id
            LIMIT 5
        """)
        
        if result:
            for i, row in enumerate(result, 1):
                print(f"{i}. {row['name']} (ID: {row['id']})")
        else:
            print("No legal documents found")
        
        # Test 9: Sample query for specific relationship
        print("\n" + "="*70)
        print("TEST 9: Sample 'LIEN_QUAN' Relationships")
        print("="*70)
        
        result = neo4j.query("""
            MATCH (a:Entity)-[r:LIEN_QUAN]->(b:Entity)
            RETURN a.name as source, b.name as target
            LIMIT 5
        """)
        
        for i, row in enumerate(result, 1):
            source = (row['source'] or 'Unknown')[:40]
            target = (row['target'] or 'Unknown')[:40]
            print(f"{i}. {source} --[LIEN_QUAN]--> {target}")
        
        # Test 10: Check for labels
        print("\n" + "="*70)
        print("TEST 10: All Node Labels in Database")
        print("="*70)
        
        result = neo4j.query("""
            CALL db.labels()
            YIELD label
            RETURN label
            ORDER BY label
        """)
        
        labels = [row['label'] for row in result]
        print(f"Found {len(labels)} labels:")
        for i, label in enumerate(labels, 1):
            print(f"  {i}. {label}")
        
        print("\n" + "="*70)
        print("✓ ALL TESTS COMPLETED")
        print("="*70)


def test_safe_query_patterns():
    """Test safe query patterns to avoid 'hidden relationship' error"""
    
    print("\n" + "="*70)
    print("SAFE QUERY PATTERNS")
    print("="*70)
    
    config = Neo4jConfig.from_env()
    config.workspace = "legal"
    
    with Neo4jStorage(config) as neo4j:
        if not neo4j.enabled:
            return
        
        print("\n✅ CORRECT: Specify relationship type")
        print("Query: MATCH (a)-[r:LIEN_QUAN]->(b) RETURN count(r)")
        result = neo4j.query("MATCH (a)-[r:LIEN_QUAN]->(b) RETURN count(r) as count")
        print(f"Result: {result[0]['count']} relationships")
        
        print("\n✅ CORRECT: Use relationship variable with type()")
        print("Query: MATCH (a)-[r]->(b) RETURN type(r), count(r)")
        result = neo4j.query("""
            MATCH (a)-[r]->(b) 
            RETURN type(r) as rel_type, count(r) as count 
            LIMIT 3
        """)
        for row in result:
            print(f"  {row['rel_type']}: {row['count']}")
        
        print("\n❌ AVOID: Generic pattern without variable")
        print("Query: MATCH (a)--(b) RETURN count(*)")
        print("This may cause 'hidden relationship' warnings")
        
        print("\n✅ BETTER: Always use directed relationships with variable")
        print("Query: MATCH (a)-[r]->(b) WHERE type(r) IN ['LIEN_QUAN', 'THUC_HIEN']")
        result = neo4j.query("""
            MATCH (a)-[r]->(b) 
            WHERE type(r) IN ['LIEN_QUAN', 'THUC_HIEN']
            RETURN count(r) as count
        """)
        print(f"Result: {result[0]['count']} relationships")


def print_useful_queries():
    """Print useful queries for Neo4j Browser"""
    
    print("\n" + "="*70)
    print("USEFUL QUERIES FOR NEO4J BROWSER")
    print("="*70)
    
    queries = [
        ("View all nodes (limit 100)", "MATCH (n:Entity) RETURN n LIMIT 100"),
        
        ("View graph structure", "MATCH (n)-[r]->(m) RETURN n, r, m LIMIT 300"),
        
        ("Find most connected entities", """MATCH (n:Entity)-[r]-()
RETURN n.name, n.type, count(r) as connections
ORDER BY connections DESC
LIMIT 10"""),
        
        ("Count nodes by type", """MATCH (n:Entity)
RETURN n.type as type, count(n) as count
ORDER BY count DESC"""),
        
        ("Count relationships by type", """MATCH ()-[r]->()
RETURN type(r) as rel_type, count(r) as count
ORDER BY count DESC"""),
        
        ("Find path between two entities", """MATCH path = (a:Entity)-[*1..3]->(b:Entity)
WHERE a.name CONTAINS 'Quốc hội' 
  AND b.name CONTAINS 'Việc làm'
RETURN path LIMIT 5"""),
        
        ("Search entity by name", """MATCH (n:Entity)
WHERE n.name CONTAINS 'Người lao động'
RETURN n.name, n.type, n.id
LIMIT 10"""),
        
        ("Find all relationships of a node", """MATCH (n:Entity)-[r]-(m:Entity)
WHERE n.name CONTAINS 'Bảo hiểm thất nghiệp'
RETURN n.name as entity, type(r) as relationship, m.name as connected_to
LIMIT 20"""),
        
        ("Get document structure", """MATCH (doc:VAN_BAN_QUY_PHAM)-[r1:CHUA_CHUONG]->(ch)-[r2:CHUA_DIEU]->(art)
RETURN doc.name as document, ch.name as chapter, art.name as article
LIMIT 10"""),
        
        ("Find entities with specific type", """MATCH (n:Entity)
WHERE n.type = 'CO_QUAN_NHA_NUOC'
RETURN n.name, n.id
ORDER BY n.name
LIMIT 20"""),
    ]
    
    for i, (description, query) in enumerate(queries, 1):
        print(f"\n{i}. {description}")
        print("-" * 70)
        print(query)
        print()


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser()
    parser.add_argument("--queries-only", action="store_true", help="Only print useful queries")
    parser.add_argument("--safe-patterns", action="store_true", help="Test safe query patterns")
    args = parser.parse_args()
    
    if args.queries_only:
        print_useful_queries()
    elif args.safe_patterns:
        test_safe_query_patterns()
    else:
        test_basic_queries()
        test_safe_query_patterns()
        print_useful_queries()
