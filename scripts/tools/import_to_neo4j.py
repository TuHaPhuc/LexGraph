"""
Import GraphML/JSON vào Neo4j
==============================
Script để import graph data vào Neo4j database từ JSON hoặc GraphML files.
"""

import json
import sys
from pathlib import Path
from neo4j import GraphDatabase
import os
from dotenv import load_dotenv
import networkx as nx

# Load environment
load_dotenv()

# Neo4j credentials
NEO4J_URI = os.getenv("NEO4J_URI", "neo4j://localhost:7687")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "")

if not NEO4J_PASSWORD:
    print("❌ NEO4J_PASSWORD not found in .env file")
    print("Please add Neo4j credentials to .env:")
    print("  NEO4J_URI=neo4j+s://your-instance.databases.neo4j.io")
    print("  NEO4J_USER=neo4j")
    print("  NEO4J_PASSWORD=your_password")
    sys.exit(1)

print("="*60)
print("IMPORT TO NEO4J")
print("="*60)
print(f"URI: {NEO4J_URI}")
print(f"User: {NEO4J_USER}")


class Neo4jImporter:
    def __init__(self, uri, user, password):
        self.driver = GraphDatabase.driver(uri, auth=(user, password))
    
    def close(self):
        self.driver.close()
    
    def clear_database(self):
        """Xóa toàn bộ database (cẩn thận!)"""
        with self.driver.session() as session:
            session.run("MATCH (n) DETACH DELETE n")
            print("✓ Cleared existing data")
    
    def import_from_graphml(self, graphml_file: Path):
        """Import từ GraphML file"""
        print(f"\nImporting from GraphML: {graphml_file}")
        
        # Load NetworkX graph
        graph = nx.read_graphml(graphml_file)
        
        nodes_count = graph.number_of_nodes()
        edges_count = graph.number_of_edges()
        
        print(f"  Nodes: {nodes_count}")
        print(f"  Edges: {edges_count}")
        
        with self.driver.session() as session:
            # Create nodes from GraphML
            print("\n  Creating nodes...")
            for i, (node_id, data) in enumerate(graph.nodes(data=True), 1):
                if i % 100 == 0:
                    print(f"    Progress: {i}/{nodes_count}")
                
                # Extract node properties
                node_type = data.get('node_type', 'ENTITY')
                name = data.get('name', node_id)
                
                # Remove node_type and name from properties to avoid duplication
                properties = {k: v for k, v in data.items() if k not in ['node_id', 'name', 'node_type']}
                
                # Create Cypher query with proper labels
                # Add specific type as additional label ONLY if different from generic "Entity"
                node_type_safe = node_type.replace(' ', '_').replace('-', '_').upper()
                
                # Build labels - avoid duplicate :Entity:ENTITY
                if node_type_safe == 'ENTITY':
                    labels = 'Entity'  # Only generic label
                else:
                    labels = f'Entity:{node_type_safe}'  # Generic + specific
                
                query = f"""
                CREATE (n:{labels} {{
                    id: $node_id,
                    name: $name,
                    type: $node_type
                }})
                SET n += $properties
                """
                
                session.run(query, 
                    node_id=node_id,
                    name=name,
                    node_type=node_type,
                    properties=properties
                )
            
            print(f"  ✓ Created {nodes_count} nodes")
            
            # Create relationships from GraphML
            print("\n  Creating relationships...")
            for i, (source, target, data) in enumerate(graph.edges(data=True), 1):
                if i % 100 == 0:
                    print(f"    Progress: {i}/{edges_count}")
                
                # Extract relationship properties
                edge_type = data.get('edge_type', 'RELATED_TO')
                
                # Remove edge_type from properties
                properties = {k: v for k, v in data.items() if k not in ['edge_type', 'source_id', 'target_id']}
                
                # Sanitize relationship type (Neo4j doesn't allow spaces)
                rel_type = edge_type.replace(' ', '_').replace('-', '_').upper()
                
                query = f"""
                MATCH (a:Entity {{id: $source}})
                MATCH (b:Entity {{id: $target}})
                CREATE (a)-[r:{rel_type}]->(b)
                SET r += $properties
                """
                
                try:
                    session.run(query,
                        source=source,
                        target=target,
                        properties=properties
                    )
                except Exception as e:
                    print(f"    Warning: Failed to create edge {source}->{target}: {e}")
            
            print(f"  ✓ Created {edges_count} relationships")
    
    def import_from_json(self, json_file: Path):
        """Import từ JSON file"""
        print(f"\nImporting from JSON: {json_file}")
        
        with open(json_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        nodes = data.get('nodes', [])
        edges = data.get('edges', [])
        
        print(f"  Nodes: {len(nodes)}")
        print(f"  Edges: {len(edges)}")
        
        with self.driver.session() as session:
            # Create nodes
            print("\n  Creating nodes...")
            for i, node in enumerate(nodes, 1):
                if i % 100 == 0:
                    print(f"    Progress: {i}/{len(nodes)}")
                
                node_id = node.get('id')
                name = node.get('name', '')
                node_type = node.get('type', 'ENTITY')
                properties = node.get('properties', {})
                
                # Create Cypher query
                query = """
                CREATE (n:Entity {
                    id: $node_id,
                    name: $name,
                    type: $node_type
                })
                SET n += $properties
                """
                
                session.run(query, 
                    node_id=node_id,
                    name=name,
                    node_type=node_type,
                    properties=properties
                )
            
            print(f"  ✓ Created {len(nodes)} nodes")
            
            # Create relationships
            print("\n  Creating relationships...")
            for i, edge in enumerate(edges, 1):
                if i % 100 == 0:
                    print(f"    Progress: {i}/{len(edges)}")
                
                source = edge.get('source')
                target = edge.get('target')
                rel_type = edge.get('type', 'RELATED_TO')
                properties = edge.get('properties', {})
                
                # Sanitize relationship type (Neo4j doesn't allow spaces)
                rel_type = rel_type.replace(' ', '_').replace('-', '_').upper()
                
                query = f"""
                MATCH (a:Entity {{id: $source}})
                MATCH (b:Entity {{id: $target}})
                CREATE (a)-[r:{rel_type}]->(b)
                SET r += $properties
                """
                
                try:
                    session.run(query,
                        source=source,
                        target=target,
                        properties=properties
                    )
                except Exception as e:
                    print(f"    Warning: Failed to create edge {source}->{target}: {e}")
            
            print(f"  ✓ Created {len(edges)} relationships")
    
    def create_indexes(self):
        """Tạo indexes để tăng performance"""
        print("\n  Creating indexes...")
        with self.driver.session() as session:
            session.run("CREATE INDEX entity_id IF NOT EXISTS FOR (n:Entity) ON (n.id)")
            session.run("CREATE INDEX entity_name IF NOT EXISTS FOR (n:Entity) ON (n.name)")
            session.run("CREATE INDEX entity_type IF NOT EXISTS FOR (n:Entity) ON (n.type)")
        print("  ✓ Indexes created")
    
    def get_statistics(self):
        """Lấy statistics từ Neo4j"""
        print("\n" + "="*60)
        print("NEO4J STATISTICS")
        print("="*60)
        
        with self.driver.session() as session:
            # Count nodes
            result = session.run("MATCH (n:Entity) RETURN count(n) as count")
            node_count = result.single()['count']
            print(f"Total Nodes: {node_count}")
            
            # Count relationships
            result = session.run("MATCH ()-[r]->() RETURN count(r) as count")
            rel_count = result.single()['count']
            print(f"Total Relationships: {rel_count}")
            
            # Count by type
            result = session.run("""
                MATCH (n:Entity) 
                RETURN n.type as type, count(n) as count 
                ORDER BY count DESC 
                LIMIT 10
            """)
            print("\nTop Entity Types:")
            for record in result:
                print(f"  {record['type']}: {record['count']}")
            
            # Count by relationship type
            result = session.run("""
                MATCH ()-[r]->() 
                RETURN type(r) as rel_type, count(r) as count 
                ORDER BY count DESC 
                LIMIT 10
            """)
            print("\nTop Relationship Types:")
            for record in result:
                print(f"  {record['rel_type']}: {record['count']}")


def main():
    # Find latest GraphML file (preferred) or JSON file
    outputs_dir = Path('outputs')
    graphml_files = sorted(outputs_dir.glob('legal_kg_*.graphml'), reverse=True)
    json_files = sorted(outputs_dir.glob('legal_kg_*.json'), reverse=True)
    
    if graphml_files:
        latest_file = graphml_files[0]
        file_type = 'graphml'
        print(f"✓ Found GraphML file: {latest_file.name}")
    elif json_files:
        latest_file = json_files[0]
        file_type = 'json'
        print(f"✓ Found JSON file: {latest_file.name}")
    else:
        print("❌ No GraphML or JSON files found in outputs/")
        sys.exit(1)
    
    response = input("\nDo you want to:\n  1. Import to NEW database (clear existing data)\n  2. APPEND to existing database\n  3. Cancel\nChoice (1/2/3): ")
    
    if response == '3':
        print("Cancelled")
        sys.exit(0)
    
    # Connect to Neo4j
    importer = Neo4jImporter(NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD)
    
    try:
        # Clear if requested
        if response == '1':
            confirm = input("⚠️  This will DELETE all existing data. Confirm? (yes/no): ")
            if confirm.lower() == 'yes':
                importer.clear_database()
            else:
                print("Cancelled")
                sys.exit(0)
        
        # Import based on file type
        if file_type == 'graphml':
            importer.import_from_graphml(latest_file)
        else:
            importer.import_from_json(latest_file)
        
        # Create indexes
        importer.create_indexes()
        
        # Show statistics
        importer.get_statistics()
        
        print("\n" + "="*60)
        print("✓ IMPORT COMPLETED SUCCESSFULLY")
        print("="*60)
        print("\nNext steps:")
        print("1. Open Neo4j Browser:")
        print(f"   {NEO4J_URI.replace('neo4j', 'http').replace('7687', '7474')}")
        print("\n2. Run sample queries:")
        print("   // View all nodes")
        print("   MATCH (n:Entity) RETURN n LIMIT 100")
        print("\n   // View graph structure")
        print("   MATCH (n)-[r]->(m) RETURN n, r, m LIMIT 300")
        print("\n   // Find most connected entities")
        print("   MATCH (n:Entity)-[r]-() RETURN n.name, count(r) as connections ORDER BY connections DESC LIMIT 10")
        
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
    
    finally:
        importer.close()


if __name__ == '__main__':
    main()
