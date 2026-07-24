"""
Load Existing GraphML and Upload to ChromaDB
==============================================
Script to load existing graph from GraphML file and upload embeddings to ChromaDB Cloud.
Uses gemini-embedding-001 for embeddings.
"""

import asyncio
import sys
import os
import json
import logging
from pathlib import Path
from typing import List, Dict, Any
from tqdm import tqdm

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

import networkx as nx
import google.generativeai as genai
from dotenv import load_dotenv

from storage.chroma_storage import EntityVectorStorage, RelationshipVectorStorage

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


# ChromaDB Cloud Credentials (from .env)
CHROMA_API_KEY = os.getenv("CHROMA_API_KEY")
CHROMA_TENANT = os.getenv("CHROMA_TENANT")
CHROMA_DATABASE = os.getenv("CHROMA_DATABASE", "Dev")

# Gemini Configuration
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
EMBEDDING_MODEL = "models/embedding-001"


class GeminiEmbedder:
    """Gemini embedding function wrapper"""
    
    def __init__(self, api_key: str):
        genai.configure(api_key=api_key)
        self.model_name = EMBEDDING_MODEL
        logger.info(f"Initialized Gemini embedder with model: {self.model_name}")
    
    async def __call__(self, texts: List[str]) -> List[List[float]]:
        """Generate embeddings for batch of texts"""
        embeddings = []
        
        for text in texts:
            try:
                # Gemini embedding API
                result = genai.embed_content(
                    model=self.model_name,
                    content=text,
                    task_type="retrieval_document"
                )
                embeddings.append(result['embedding'])
            except Exception as e:
                logger.error(f"Error generating embedding: {e}")
                # Fallback to zero vector
                embeddings.append([0.0] * 768)
        
        return embeddings


def load_graphml(graphml_path: Path) -> nx.Graph:
    """Load graph from GraphML file"""
    logger.info(f"Loading graph from: {graphml_path}")
    
    if not graphml_path.exists():
        raise FileNotFoundError(f"GraphML file not found: {graphml_path}")
    
    graph = nx.read_graphml(str(graphml_path))
    logger.info(f"Loaded graph with {graph.number_of_nodes()} nodes and {graph.number_of_edges()} edges")
    
    return graph


def extract_entities_from_graph(graph: nx.Graph) -> List[Dict[str, Any]]:
    """Extract entity nodes from graph"""
    entities = []
    
    # Entity types (not structural nodes)
    entity_types = {
        "CA_NHAN", "TO_CHUC", "CO_QUAN_NHA_NUOC", "HO_GIA_DINH",
        "VAN_BAN_QUY_PHAM", "GIAY_TO_PHAP_LY", "DIEU_KHOAN",
        "HANH_VI_HOP_PHAP", "HANH_VI_VI_PHAM", "QUYEN", "NGHIA_VU",
        "HINH_PHAT", "BIEN_PHAP_XU_LY",
        "DIEU_KIEN", "TIEU_CHUAN", "THOI_HAN",
        "TAI_SAN", "LINH_VUC"
    }
    
    for node_id, node_data in graph.nodes(data=True):
        node_type = node_data.get('node_type', '')
        
        # Skip structural nodes
        if node_type not in entity_types:
            continue
        
        entity = {
            'id': node_id,
            'name': node_data.get('name', node_id),
            'type': node_type,
            'description': node_data.get('description', ''),
            'source_article': node_data.get('source_article', ''),
            'source_law': node_data.get('source_law', '')
        }
        
        entities.append(entity)
    
    logger.info(f"Extracted {len(entities)} entities from graph")
    return entities


def extract_relationships_from_graph(graph: nx.Graph) -> List[Dict[str, Any]]:
    """Extract relationship edges from graph"""
    relationships = []
    
    for source, target, edge_data in graph.edges(data=True):
        relationship = {
            'source': source,
            'target': target,
            'type': edge_data.get('edge_type', ''),
            'keywords': edge_data.get('keywords', ''),
            'description': edge_data.get('description', ''),
            'source_article': edge_data.get('source_article', ''),
            'source_law': edge_data.get('source_law', ''),
            'weight': float(edge_data.get('weight', 1.0))
        }
        
        relationships.append(relationship)
    
    logger.info(f"Extracted {len(relationships)} relationships from graph")
    return relationships


async def upload_entities_to_chromadb(
    entities: List[Dict[str, Any]],
    embedding_func: GeminiEmbedder
):
    """Upload entities to ChromaDB"""
    logger.info("Initializing Entity Vector Storage...")
    
    entity_vdb = EntityVectorStorage(
        api_key=CHROMA_API_KEY,
        tenant=CHROMA_TENANT,
        database=CHROMA_DATABASE,
        embedding_func=embedding_func
    )
    
    logger.info(f"Uploading {len(entities)} entities to ChromaDB...")
    
    # Upload in batches
    batch_size = 10
    for i in tqdm(range(0, len(entities), batch_size), desc="Uploading entities"):
        batch = entities[i:i+batch_size]
        
        for entity in batch:
            try:
                await entity_vdb.add_entity(
                    entity_name=entity['name'],
                    entity_type=entity['type'],
                    description=entity['description'],
                    source_article=entity['source_article'],
                    source_law=entity['source_law']
                )
            except Exception as e:
                logger.error(f"Error uploading entity {entity['name']}: {e}")
        
        # Small delay to avoid rate limits
        await asyncio.sleep(1)
    
    # Get statistics
    stats = entity_vdb.storage.get_statistics()
    logger.info(f"Entity upload complete. Statistics: {stats}")
    
    return entity_vdb


async def upload_relationships_to_chromadb(
    relationships: List[Dict[str, Any]],
    embedding_func: GeminiEmbedder
):
    """Upload relationships to ChromaDB"""
    logger.info("Initializing Relationship Vector Storage...")
    
    rel_vdb = RelationshipVectorStorage(
        api_key=CHROMA_API_KEY,
        tenant=CHROMA_TENANT,
        database=CHROMA_DATABASE,
        embedding_func=embedding_func
    )
    
    logger.info(f"Uploading {len(relationships)} relationships to ChromaDB...")
    
    # Upload in batches
    batch_size = 10
    for i in tqdm(range(0, len(relationships), batch_size), desc="Uploading relationships"):
        batch = relationships[i:i+batch_size]
        
        for rel in batch:
            try:
                await rel_vdb.add_relationship(
                    source_entity=rel['source'],
                    target_entity=rel['target'],
                    relationship_type=rel['type'],
                    keywords=rel['keywords'],
                    description=rel['description'],
                    source_article=rel['source_article'],
                    source_law=rel['source_law']
                )
            except Exception as e:
                logger.error(f"Error uploading relationship {rel['source']}->{rel['target']}: {e}")
        
        # Small delay to avoid rate limits
        await asyncio.sleep(1)
    
    # Get statistics
    stats = rel_vdb.storage.get_statistics()
    logger.info(f"Relationship upload complete. Statistics: {stats}")
    
    return rel_vdb


async def main():
    """Main execution function"""
    print("=" * 60)
    print("Load Existing GraphML and Upload to ChromaDB")
    print("=" * 60)
    
    # Check required API keys
    if not GEMINI_API_KEY:
        logger.error("GEMINI_API_KEY not found in environment variables!")
        print("\nPlease set GEMINI_API_KEY in .env file")
        return
    
    if not CHROMA_API_KEY or not CHROMA_TENANT:
        logger.error("ChromaDB credentials not found in environment variables!")
        print("\nPlease set ChromaDB credentials in .env file:")
        print("CHROMA_API_KEY=your_chroma_api_key")
        print("CHROMA_TENANT=your_chroma_tenant")
        print("CHROMA_DATABASE=Dev")
        return
    
    # Find GraphML file
    output_dir = Path(__file__).parent.parent / "outputs"
    graphml_files = list(output_dir.glob("*.graphml"))
    
    if not graphml_files:
        logger.error(f"No GraphML files found in {output_dir}")
        print("\nPlease run the extraction pipeline first:")
        print("python main.py --limit 3")
        return
    
    # Use the most recent GraphML file
    graphml_path = sorted(graphml_files)[-1]
    print(f"\nUsing GraphML file: {graphml_path.name}")
    
    try:
        # Step 1: Load graph
        print("\n[Step 1/4] Loading GraphML...")
        graph = load_graphml(graphml_path)
        
        # Step 2: Extract entities and relationships
        print("\n[Step 2/4] Extracting entities and relationships...")
        entities = extract_entities_from_graph(graph)
        relationships = extract_relationships_from_graph(graph)
        
        print(f"  - Entities: {len(entities)}")
        print(f"  - Relationships: {len(relationships)}")
        
        # Step 3: Initialize Gemini embedder
        print("\n[Step 3/4] Initializing Gemini embedder...")
        embedder = GeminiEmbedder(GEMINI_API_KEY)
        
        # Step 4: Upload to ChromaDB
        print("\n[Step 4/4] Uploading to ChromaDB Cloud...")
        
        entity_vdb = await upload_entities_to_chromadb(entities, embedder)
        rel_vdb = await upload_relationships_to_chromadb(relationships, embedder)
        
        # Summary
        print("\n" + "=" * 60)
        print("Upload Complete!")
        print("=" * 60)
        print(f"✓ Entities uploaded: {len(entities)}")
        print(f"✓ Relationships uploaded: {len(relationships)}")
        print(f"✓ ChromaDB Database: {CHROMA_DATABASE}")
        print(f"✓ Collections:")
        print(f"  - legal_entities_collection")
        print(f"  - legal_relationships_collection")
        
        # Save summary
        summary_path = output_dir / "chromadb_upload_summary.json"
        summary = {
            "graphml_file": str(graphml_path),
            "total_entities": len(entities),
            "total_relationships": len(relationships),
            "chroma_database": CHROMA_DATABASE,
            "embedding_model": EMBEDDING_MODEL
        }
        
        with open(summary_path, 'w', encoding='utf-8') as f:
            json.dump(summary, f, indent=2, ensure_ascii=False)
        
        print(f"\nSummary saved to: {summary_path}")
        
    except Exception as e:
        logger.error(f"Error during execution: {e}", exc_info=True)
        print(f"\n❌ Error: {e}")
        return


if __name__ == "__main__":
    # Check if running in test mode
    if len(sys.argv) > 1 and sys.argv[1] == "--test":
        print("Testing ChromaDB connection...")
        # Test connection only
        try:
            # Load env vars
            load_dotenv()
            api_key = os.getenv("CHROMA_API_KEY")
            tenant = os.getenv("CHROMA_TENANT")
            database = os.getenv("CHROMA_DATABASE", "Dev")
            
            if not api_key or not tenant:
                print("❌ ChromaDB credentials not found in .env file")
                return
            
            import chromadb
            client = chromadb.CloudClient(
                api_key=api_key,
                tenant=tenant,
                database=database
            )
            print("✓ ChromaDB connection successful!")
            collections = client.list_collections()
            print(f"✓ Existing collections: {[c.name for c in collections]}")
        except Exception as e:
            print(f"❌ Connection failed: {e}")
    else:
        # Run main upload
        asyncio.run(main())
