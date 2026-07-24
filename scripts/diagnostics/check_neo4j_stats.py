"""
Check Neo4j stats
"""
import sys
sys.path.insert(0, '.')
from storage.neo4j_storage import Neo4jStorage, Neo4jConfig

config = Neo4jConfig.from_env()
config.workspace = 'legal_vn'
neo4j = Neo4jStorage(config)

# Get stats
stats = neo4j.get_statistics()
print('Current Neo4j Stats:')
print(f'  Total nodes: {stats.get("nodes", 0)}')
print(f'  Entity nodes: {stats.get("entity_nodes", 0)}')
print(f'  Structural nodes: {stats.get("structural_nodes", {})}')
print(f'  Relationships: {stats.get("relationships", 0)}')

neo4j.close()
