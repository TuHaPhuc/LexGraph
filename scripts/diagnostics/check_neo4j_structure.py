"""
Check Neo4j structure and update main documents with proper label
"""
import sys
sys.path.insert(0, '.')
from storage.neo4j_storage import Neo4jStorage, Neo4jConfig

config = Neo4jConfig.from_env()
config.workspace = 'legal_vn'
neo4j = Neo4jStorage(config)

print("=" * 70)
print("Checking document structure in Neo4j")
print("=" * 70)

# Check structure - find nodes with CHUONG children (main documents)
result = neo4j.query('''
    MATCH (v:VAN_BAN_QUY_PHAM)-[:CO_CHUONG]->(c:CHUONG)
    RETURN DISTINCT v.name as van_ban, v.law_number as so_hieu, v.entity_id as id, count(c) as so_chuong
    ORDER BY so_chuong DESC
''')

print("\nMain documents (with chapters):")
main_doc_ids = []
for r in result:
    print(f"  - {r['van_ban']} ({r['so_hieu']}) - {r['so_chuong']} chapters")
    main_doc_ids.append(r['id'])

print(f"\nTotal main documents: {len(main_doc_ids)}")

# Check documents WITHOUT chapters (referenced docs)
print("\n" + "=" * 70)
print("Referenced documents (without chapters) - first 15:")
print("=" * 70)

result2 = neo4j.query('''
    MATCH (v:VAN_BAN_QUY_PHAM)
    WHERE NOT (v)-[:CO_CHUONG]->()
    RETURN v.name as van_ban, v.law_number as so_hieu
    LIMIT 15
''')
for r in result2:
    print(f"  - {r['van_ban']} ({r['so_hieu']})")

neo4j.close()
