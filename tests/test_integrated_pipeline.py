"""
Test Integrated Storage Pipeline
=================================
Test Neo4j + NetworkX + ChromaDB integration

Usage:
    python tests/test_integrated_pipeline.py
"""

import sys
import logging
from pathlib import Path

# Add parent to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from storage.pipeline_storage import IntegratedStoragePipeline, StoragePipelineConfig
from extractors.entity_extractor import ExtractedEntity, ExtractedRelationship, ExtractionResult

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


def test_storage_pipeline():
    """Test integrated storage pipeline"""
    
    print("\n" + "=" * 70)
    print("TEST: INTEGRATED STORAGE PIPELINE")
    print("=" * 70)
    
    # Create config
    config = StoragePipelineConfig(
        use_networkx=True,
        use_neo4j=True,  # Will check credentials automatically
        neo4j_auto_sync=True,
        workspace="test_legal"
    )
    
    # Initialize pipeline
    print("\n1. Initializing storage pipeline...")
    with IntegratedStoragePipeline(config) as pipeline:
        
        # Test 1: Add document structure
        print("\n2. Testing document structure...")
        test_doc = {
            "law_metadata": {
                "law_name": "Luật Test 2026",
                "law_number": "01/2026/QH15",
                "law_type": "Luật",
                "effective_date": "2026-01-17",
                "issuer": "Quốc hội"
            },
            "chapters": [
                {
                    "chapter_name": "Chương I: Quy định chung",
                    "chapter_number": "1",
                    "articles": [
                        {
                            "article_number": "Điều 1",
                            "article_title": "Phạm vi điều chỉnh",
                            "full_content": "Luật này quy định về phạm vi điều chỉnh..."
                        }
                    ]
                }
            ]
        }
        
        pipeline.add_document_structure(test_doc)
        print("   ✓ Added document structure")
        
        # Test 2: Add extraction results
        print("\n3. Testing extraction results...")
        test_results = [
            ExtractionResult(
                article_number="Điều 1",
                entities=[
                    ExtractedEntity(
                        entity_id="entity-001",
                        entity_name="Quốc hội",
                        entity_type="CO_QUAN_NHA_NUOC",
                        description="Cơ quan lập pháp cao nhất"
                    ),
                    ExtractedEntity(
                        entity_id="entity-002",
                        entity_name="Luật Test",
                        entity_type="VAN_BAN_QUY_PHAM",
                        description="Văn bản pháp luật test"
                    )
                ],
                relationships=[
                    ExtractedRelationship(
                        source_entity_id="entity-001",
                        target_entity_id="entity-002",
                        relation_type="BAN_HANH",
                        description="Quốc hội ban hành Luật Test",
                        keywords=["ban hành", "luật"],
                        weight=1.0
                    )
                ],
                error=None
            )
        ]
        
        pipeline.add_extraction_results(
            test_results,
            law_name="Luật Test 2026",
            sync_to_neo4j=True
        )
        print("   ✓ Added extraction results")
        
        # Test 3: Export NetworkX graph
        print("\n4. Testing NetworkX export...")
        output_path = "outputs/test_pipeline_graph"
        pipeline.export_networkx_graph(output_path)
        print(f"   ✓ Exported to: {output_path}.json")
        
        # Test 4: Get statistics
        print("\n5. Getting statistics...")
        pipeline.print_statistics()
        
        # Test 5: Neo4j query (if enabled)
        if pipeline.neo4j and pipeline.neo4j.enabled:
            print("\n6. Testing Neo4j query...")
            result = pipeline.neo4j.query(
                f"MATCH (n:Entity_{config.workspace}) RETURN count(n) as count"
            )
            print(f"   ✓ Neo4j query successful: {result}")
        else:
            print("\n6. Neo4j not enabled (credentials not configured)")
    
    print("\n" + "=" * 70)
    print("✓ ALL TESTS PASSED")
    print("=" * 70)


def test_neo4j_connection():
    """Test Neo4j connection only"""
    print("\n" + "=" * 70)
    print("TEST: NEO4J CONNECTION")
    print("=" * 70)
    
    from storage.neo4j_storage import Neo4jConfig, Neo4jStorage
    
    config = Neo4jConfig.from_env()
    print(f"\nNeo4j Config:")
    print(f"  URI: {config.uri}")
    print(f"  User: {config.user}")
    print(f"  Database: {config.database}")
    print(f"  Workspace: {config.workspace}")
    print(f"  Configured: {config.is_configured()}")
    
    if config.is_configured():
        print("\n  Attempting connection...")
        with Neo4jStorage(config) as neo4j:
            if neo4j.enabled:
                print("  ✓ Connection successful!")
                
                # Test query
                stats = neo4j.get_statistics()
                print(f"\n  Database Statistics:")
                print(f"    Nodes: {stats.get('nodes', 0)}")
                print(f"    Relationships: {stats.get('relationships', 0)}")
            else:
                print("  ✗ Connection failed")
    else:
        print("\n  ⚠ Neo4j not configured in .env file")
        print("    Add these variables:")
        print("      NEO4J_URI=neo4j+s://your-instance.databases.neo4j.io")
        print("      NEO4J_USER=neo4j")
        print("      NEO4J_PASSWORD=your_password")
    
    print("=" * 70)


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser()
    parser.add_argument("--neo4j-only", action="store_true", help="Test Neo4j connection only")
    args = parser.parse_args()
    
    if args.neo4j_only:
        test_neo4j_connection()
    else:
        try:
            test_storage_pipeline()
        except Exception as e:
            logger.error(f"Test failed: {e}", exc_info=True)
            sys.exit(1)
