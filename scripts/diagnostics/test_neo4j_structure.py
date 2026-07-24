"""
Test Neo4j Database Structure
==============================
Verify labels, relationships, and query patterns after import
"""

import os
from neo4j import GraphDatabase
from dotenv import load_dotenv

load_dotenv()

NEO4J_URI = os.getenv("NEO4J_URI")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD")

driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))

print("=" * 80)
print("NEO4J DATABASE STRUCTURE TEST")
print("=" * 80)

with driver.session() as session:
    # Test 1: Check all node labels
    print("\n1. ALL NODE LABELS:")
    result = session.run("""
        CALL db.labels() YIELD label
        CALL {
            WITH label
            MATCH (n)
            WHERE label IN labels(n)
            RETURN count(n) as count
        }
        RETURN label, count
        ORDER BY label
    """)
    
    labels_dict = {}
    for record in result:
        label = record['label']
        count = record['count']
        labels_dict[label] = count
        print(f"   :{label} - {count} nodes")
    
    # Check for duplicate Entity/ENTITY
    if 'Entity' in labels_dict and 'ENTITY' in labels_dict:
        print(f"\n   ⚠️  WARNING: Duplicate labels detected!")
        print(f"      :Entity = {labels_dict['Entity']} nodes")
        print(f"      :ENTITY = {labels_dict['ENTITY']} nodes")
    else:
        print(f"\n   ✓ No duplicate Entity/ENTITY labels")
    
    # Test 2: Sample node structure
    print("\n2. SAMPLE NODE PROPERTIES (first 3 nodes):")
    result = session.run("MATCH (n) RETURN n LIMIT 3")
    
    for i, record in enumerate(result, 1):
        node = record['n']
        print(f"\n   Node {i}:")
        print(f"     Labels: {list(node.labels)}")
        props = dict(node)
        # Truncate long properties
        if 'description' in props and len(str(props['description'])) > 50:
            props['description'] = str(props['description'])[:50] + "..."
        print(f"     Properties: {props}")
    
    # Test 3: All relationship types
    print("\n3. ALL RELATIONSHIP TYPES:")
    result = session.run("""
        CALL db.relationshipTypes() YIELD relationshipType
        CALL {
            WITH relationshipType
            MATCH ()-[r]->()
            WHERE type(r) = relationshipType
            RETURN count(r) as count
        }
        RETURN relationshipType, count
        ORDER BY count DESC
    """)
    
    for record in result:
        rel_type = record['relationshipType']
        count = record['count']
        print(f"   :{rel_type} - {count} relationships")
    
    # Test 4: Check for potential issues
    print("\n4. POTENTIAL ISSUES:")
    
    # Check for nodes with only :Entity label (should have specific type too)
    result = session.run("""
        MATCH (n)
        WHERE 'Entity' IN labels(n) AND size(labels(n)) = 1
        RETURN count(n) as count
    """)
    only_entity = result.single()['count']
    if only_entity > 0:
        print(f"   ⚠️  {only_entity} nodes have ONLY :Entity label (missing specific type)")
    else:
        print(f"   ✓ All nodes have specific type labels")
    
    # Check for nodes with ENTITY type property
    result = session.run("""
        MATCH (n)
        WHERE n.type = 'ENTITY'
        RETURN count(n) as count
    """)
    entity_type = result.single()['count']
    if entity_type > 0:
        print(f"   ⚠️  {entity_type} nodes have type='ENTITY' (generic)")
    else:
        print(f"   ✓ No generic ENTITY type nodes")
    
    # Check CHUONG nodes
    result = session.run("MATCH (n) WHERE 'CHUONG' IN labels(n) RETURN count(n) as count")
    chuong_count = result.single()['count']
    print(f"   CHUONG nodes: {chuong_count}")
    
    # Check DIEU_KHOAN nodes
    result = session.run("MATCH (n) WHERE 'DIEU_KHOAN' IN labels(n) RETURN count(n) as count")
    dieu_count = result.single()['count']
    print(f"   DIEU_KHOAN nodes: {dieu_count}")
    
    # Test 5: Sample graph structure
    print("\n5. SAMPLE STRUCTURE (Chương -> Điều):")
    result = session.run("""
        MATCH (c)-[r:CHUA_DIEU]->(d)
        WHERE 'CHUONG' IN labels(c) AND 'DIEU_KHOAN' IN labels(d)
        RETURN c.name as chuong, d.name as dieu
        LIMIT 5
    """)
    
    has_structure = False
    for record in result:
        has_structure = True
        print(f"   {record['chuong']} -> {record['dieu']}")
    
    if not has_structure:
        print("   (No Chương -> Điều structure found)")
    
    # Test 6: Sample relationships
    print("\n6. SAMPLE RELATIONSHIPS:")
    result = session.run("""
        MATCH (a)-[r]->(b)
        RETURN a.name as source, type(r) as rel_type, b.name as target
        LIMIT 5
    """)
    
    for record in result:
        src = record['source'][:30] if record['source'] else 'N/A'
        tgt = record['target'][:30] if record['target'] else 'N/A'
        print(f"   {src} --[:{record['rel_type']}]-> {tgt}")
    
    # Test 7: Check property 'type' distribution
    print("\n7. PROPERTY 'type' VALUES (top 10):")
    result = session.run("""
        MATCH (n)
        WHERE n.type IS NOT NULL
        RETURN n.type as type, count(n) as count
        ORDER BY count DESC
        LIMIT 10
    """)
    
    for record in result:
        print(f"   {record['type']}: {record['count']}")
    
    # Test 8: Test common query patterns
    print("\n8. TESTING QUERY PATTERNS:")
    
    # Pattern 1: Find nodes by specific label
    result = session.run("""
        MATCH (n)
        WHERE 'LINH_VUC' IN labels(n)
        RETURN count(n) as count
    """)
    print(f"   ✓ Query by specific label (LINH_VUC): {result.single()['count']} nodes")
    
    # Pattern 2: Find specific relationships
    result = session.run("""
        MATCH (n)-[r:LIEN_QUAN]->(m)
        RETURN count(r) as count
    """)
    print(f"   ✓ Query specific relationship (LIEN_QUAN): {result.single()['count']} rels")
    
    # Pattern 3: Find connected DIEU_KHOAN nodes
    result = session.run("""
        MATCH (n)-[r]-(m)
        WHERE 'DIEU_KHOAN' IN labels(n)
        RETURN count(DISTINCT n) as nodes, count(r) as rels
    """)
    rec = result.single()
    print(f"   ✓ Find connected DIEU_KHOAN: {rec['nodes']} nodes, {rec['rels']} relationships")
    
    # Test 9: Most connected entities
    print("\n9. MOST CONNECTED ENTITIES (top 5):")
    result = session.run("""
        MATCH (n)-[r]-()
        RETURN n.name as name, labels(n) as labels, count(r) as connections
        ORDER BY connections DESC
        LIMIT 5
    """)
    
    for record in result:
        name = record['name'][:40] if record['name'] else 'N/A'
        labels = [l for l in record['labels'] if l != 'Entity']
        print(f"   {name} ({', '.join(labels)}) - {record['connections']} connections")

driver.close()

print("\n" + "=" * 80)
print("✓ TEST COMPLETE")
print("=" * 80)

print("\nRECOMMENDATIONS:")
print("1. Use specific labels: MATCH (n) WHERE 'LINH_VUC' IN labels(n)")
print("2. Query with relationships: MATCH (n)-[r]-(m) RETURN n,r,m LIMIT 25")
print("3. Filter by type property: MATCH (n {type: 'HANH_VI_HOP_PHAP'})")
