"""
Semantic Search Demo with ChromaDB
===================================
Demo script to query ChromaDB Cloud for semantic search on legal entities and relationships.
"""

import asyncio
import sys
import os
from pathlib import Path
from typing import List, Dict, Any

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

import google.generativeai as genai
from dotenv import load_dotenv

from storage.chroma_storage import EntityVectorStorage, RelationshipVectorStorage

# Load environment variables
load_dotenv()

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
    
    async def __call__(self, texts: List[str]) -> List[List[float]]:
        """Generate embeddings for batch of texts"""
        embeddings = []
        
        for text in texts:
            try:
                result = genai.embed_content(
                    model=self.model_name,
                    content=text,
                    task_type="retrieval_query"  # Different task type for queries
                )
                embeddings.append(result['embedding'])
            except Exception as e:
                print(f"Error generating embedding: {e}")
                embeddings.append([0.0] * 768)
        
        return embeddings


def print_entity_results(results: List[Dict[str, Any]], query: str):
    """Pretty print entity search results"""
    print("\n" + "=" * 80)
    print(f"🔍 Entity Search Results for: \"{query}\"")
    print("=" * 80)
    
    if not results:
        print("No results found.")
        return
    
    for i, result in enumerate(results, 1):
        metadata = result.get('metadata', {})
        similarity = result.get('similarity', 0)
        
        print(f"\n[{i}] {metadata.get('entity_name', 'Unknown')} (Similarity: {similarity:.3f})")
        print(f"    Type: {metadata.get('entity_type', 'N/A')}")
        print(f"    Description: {metadata.get('description', 'N/A')[:150]}...")
        print(f"    Source: {metadata.get('source_law', 'N/A')} - {metadata.get('source_article', 'N/A')}")
    
    print("\n" + "=" * 80)


def print_relationship_results(results: List[Dict[str, Any]], query: str):
    """Pretty print relationship search results"""
    print("\n" + "=" * 80)
    print(f"🔗 Relationship Search Results for: \"{query}\"")
    print("=" * 80)
    
    if not results:
        print("No results found.")
        return
    
    for i, result in enumerate(results, 1):
        metadata = result.get('metadata', {})
        similarity = result.get('similarity', 0)
        
        source = metadata.get('source_entity', 'Unknown')
        target = metadata.get('target_entity', 'Unknown')
        rel_type = metadata.get('relationship_type', 'N/A')
        
        print(f"\n[{i}] {source} → {target} (Similarity: {similarity:.3f})")
        print(f"    Type: {rel_type}")
        print(f"    Keywords: {metadata.get('keywords', 'N/A')}")
        print(f"    Description: {metadata.get('description', 'N/A')[:150]}...")
        print(f"    Source: {metadata.get('source_law', 'N/A')} - {metadata.get('source_article', 'N/A')}")
    
    print("\n" + "=" * 80)


async def search_entities(entity_vdb: EntityVectorStorage, query: str, top_k: int = 5):
    """Search for entities"""
    print(f"\n🔍 Searching entities for: \"{query}\"...")
    results = await entity_vdb.search_similar_entities(query, top_k=top_k)
    print_entity_results(results, query)
    return results


async def search_relationships(rel_vdb: RelationshipVectorStorage, query: str, top_k: int = 5):
    """Search for relationships"""
    print(f"\n🔗 Searching relationships for: \"{query}\"...")
    results = await rel_vdb.search_similar_relationships(query, top_k=top_k)
    print_relationship_results(results, query)
    return results


async def interactive_mode(entity_vdb: EntityVectorStorage, rel_vdb: RelationshipVectorStorage):
    """Interactive search mode"""
    print("\n" + "=" * 80)
    print("Interactive Semantic Search Mode")
    print("=" * 80)
    print("\nCommands:")
    print("  'entity <query>' - Search entities")
    print("  'rel <query>' - Search relationships")
    print("  'quit' or 'exit' - Exit")
    print("\n" + "=" * 80)
    
    while True:
        try:
            user_input = input("\n💬 Your query: ").strip()
            
            if not user_input:
                continue
            
            if user_input.lower() in ['quit', 'exit', 'q']:
                print("\n👋 Goodbye!")
                break
            
            # Parse command
            if user_input.startswith('entity '):
                query = user_input[7:].strip()
                await search_entities(entity_vdb, query)
            
            elif user_input.startswith('rel '):
                query = user_input[4:].strip()
                await search_relationships(rel_vdb, query)
            
            else:
                # Default to entity search
                await search_entities(entity_vdb, user_input)
        
        except KeyboardInterrupt:
            print("\n\n👋 Goodbye!")
            break
        except Exception as e:
            print(f"\n❌ Error: {e}")


async def demo_mode(entity_vdb: EntityVectorStorage, rel_vdb: RelationshipVectorStorage):
    """Run demo queries"""
    print("\n" + "=" * 80)
    print("Running Demo Queries")
    print("=" * 80)
    
    # Demo queries
    demo_queries = [
        ("entity", "Ai có quyền ban hành nghị định?", 5),
        ("entity", "Người vi phạm giao thông", 5),
        ("entity", "Bộ trưởng", 3),
        ("rel", "trách nhiệm hình sự", 5),
        ("rel", "quyền và nghĩa vụ", 3),
    ]
    
    for query_type, query, top_k in demo_queries:
        if query_type == "entity":
            await search_entities(entity_vdb, query, top_k)
        else:
            await search_relationships(rel_vdb, query, top_k)
        
        # Pause between queries
        await asyncio.sleep(1)
    
    print("\n" + "=" * 80)
    print("Demo Complete!")
    print("=" * 80)


async def main():
    """Main execution function"""
    import argparse
    
    parser = argparse.ArgumentParser(
        description="Semantic Search Demo with ChromaDB",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python semantic_search_demo.py --demo          # Run demo queries
  python semantic_search_demo.py --interactive   # Interactive mode
  python semantic_search_demo.py --query "Ai có quyền ban hành nghị định?"
        """
    )
    
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Run demo queries"
    )
    
    parser.add_argument(
        "--interactive", "-i",
        action="store_true",
        help="Interactive search mode"
    )
    
    parser.add_argument(
        "--query", "-q",
        type=str,
        help="Single query to execute"
    )
    
    parser.add_argument(
        "--type", "-t",
        choices=["entity", "relationship", "both"],
        default="both",
        help="Search type (default: both)"
    )
    
    parser.add_argument(
        "--top-k", "-k",
        type=int,
        default=5,
        help="Number of results to return (default: 5)"
    )
    
    args = parser.parse_args()
    
    print("=" * 80)
    print("Semantic Search Demo - ChromaDB Cloud")
    print("=" * 80)
    
    # Check required API keys
    if not GEMINI_API_KEY:
        print("\n❌ GEMINI_API_KEY not found in environment variables!")
        print("\nPlease set GEMINI_API_KEY in .env file")
        return
    
    if not CHROMA_API_KEY or not CHROMA_TENANT:
        print("\n❌ ChromaDB credentials not found in environment variables!")
        print("\nPlease set ChromaDB credentials in .env file:")
        print("CHROMA_API_KEY=your_chroma_api_key")
        print("CHROMA_TENANT=your_chroma_tenant")
        print("CHROMA_DATABASE=Dev")
        return
    
    try:
        # Initialize embedder
        print("\n[1/3] Initializing Gemini embedder...")
        embedder = GeminiEmbedder(GEMINI_API_KEY)
        
        # Initialize vector storages
        print("[2/3] Connecting to ChromaDB Cloud...")
        entity_vdb = EntityVectorStorage(
            api_key=CHROMA_API_KEY,
            tenant=CHROMA_TENANT,
            database=CHROMA_DATABASE,
            embedding_func=embedder
        )
        
        rel_vdb = RelationshipVectorStorage(
            api_key=CHROMA_API_KEY,
            tenant=CHROMA_TENANT,
            database=CHROMA_DATABASE,
            embedding_func=embedder
        )
        
        # Get statistics
        entity_stats = entity_vdb.storage.get_statistics()
        rel_stats = rel_vdb.storage.get_statistics()
        
        print(f"[3/3] Ready!")
        print(f"\n✓ Entity vectors: {entity_stats.get('total_vectors', 0)}")
        print(f"✓ Relationship vectors: {rel_stats.get('total_vectors', 0)}")
        
        # Execute based on mode
        if args.demo:
            await demo_mode(entity_vdb, rel_vdb)
        
        elif args.interactive:
            await interactive_mode(entity_vdb, rel_vdb)
        
        elif args.query:
            query = args.query
            
            if args.type in ["entity", "both"]:
                await search_entities(entity_vdb, query, args.top_k)
            
            if args.type in ["relationship", "both"]:
                await search_relationships(rel_vdb, query, args.top_k)
        
        else:
            # Default to demo mode
            print("\nNo mode specified. Running demo queries...")
            print("(Use --help to see available options)")
            await demo_mode(entity_vdb, rel_vdb)
    
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(main())
