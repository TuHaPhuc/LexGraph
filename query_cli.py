"""
CLI Script for Testing Legal Query Engine
=========================================
Simple command-line interface to test the query system.

Usage:
    python query_cli.py "Câu hỏi của bạn" [--mode local|global|hybrid]
    python query_cli.py --interactive
"""

import argparse
import logging
import sys
import os
import re
import yaml
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent))

from query import LegalQueryEngine, QueryMode

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def expand_env_vars(obj):
    """Recursively expand ${VAR} patterns in config"""
    if isinstance(obj, str):
        # Match ${VAR} pattern
        pattern = r'\$\{([^}]+)\}'
        matches = re.findall(pattern, obj)
        for var_name in matches:
            env_value = os.getenv(var_name, '')
            obj = obj.replace(f'${{{var_name}}}', env_value)
        return obj
    elif isinstance(obj, dict):
        return {k: expand_env_vars(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [expand_env_vars(item) for item in obj]
    return obj


def load_config(config_path: str = "config/settings.yaml") -> dict:
    """Load configuration from YAML file with env var expansion"""
    with open(config_path, 'r', encoding='utf-8') as f:
        config = yaml.safe_load(f)
    return expand_env_vars(config)


def create_engine(config: dict) -> LegalQueryEngine:
    """Create query engine from config"""
    return LegalQueryEngine(
        gemini_api_key=config['gemini']['api_key'],
        neo4j_uri=config['neo4j']['uri'],
        neo4j_user=config['neo4j']['user'],
        neo4j_password=config['neo4j']['password'],
        neo4j_workspace=config.get('neo4j', {}).get('workspace', 'legal_vn'),
        chromadb_api_key=config['chromadb']['api_key'],
        chromadb_tenant=config['chromadb']['tenant'],
        chromadb_database=config['chromadb']['database'],
        chromadb_host=config.get('chromadb', {}).get('host', 'api.trychroma.com'),
        llm_model=config.get('gemini', {}).get('model', 'gemini-2.5-flash'),
        embedding_model=config.get('gemini', {}).get('embedding_model', 'text-embedding-004'),
        temperature=config.get('gemini', {}).get('temperature', 0.3),
        top_k=config.get('retrieval', {}).get('top_k', 10),
        top_k_articles=config.get('retrieval', {}).get('top_k_articles', 5)
    )


def print_result(result, engine=None):
    """Pretty print query result"""
    print("\n" + "="*80)
    print(f"📝 CÂU HỎI: {result.query}")
    print(f"🔍 CHẾ ĐỘ: {result.mode.value.upper()}")
    print("="*80)
    
    print(f"\n📌 TỪ KHÓA:")
    print(f"   High-level: {', '.join(result.keywords.high_level) or '(không có)'}")
    print(f"   Low-level: {', '.join(result.keywords.low_level) or '(không có)'}")
    
    print(f"\n📊 CONTEXT ĐÃ TRUY XUẤT:")
    print(f"   - Entities: {len(result.context.entities)}")
    print(f"   - Relationships: {len(result.context.relationships)}")
    print(f"   - Text chunks: {len(result.context.chunks)}")
    print(f"   - Articles: {len(result.context.articles)}")
    
    print(f"\n💡 TRẢ LỜI:")
    print("-"*80)
    print(result.answer)
    print("-"*80)
    
    if result.references:
        print(f"\n📚 NGUỒN THAM KHẢO ({len(result.references)}):")
        for i, ref in enumerate(result.references[:5], 1):
            print(f"   {i}. [{ref['type']}] {ref['name']} - {ref['id']}")
    
    print("="*80)
    
    # Print full prompt if engine is available
    if engine and hasattr(engine, 'response_generator') and hasattr(engine.response_generator, 'last_prompt'):
        print("\n" + "="*80)
        print("📄 FULL PROMPT TRUYỀN VÀO LLM:")
        print("="*80)
        print(engine.response_generator.last_prompt)
        print("="*80 + "\n")
    else:
        print()


def single_query(engine: LegalQueryEngine, question: str, mode: str, top_k: int):
    """Execute a single query"""
    mode_map = {
        'local': QueryMode.LOCAL,
        'global': QueryMode.GLOBAL,
        'hybrid': QueryMode.HYBRID
    }
    
    query_mode = mode_map.get(mode.lower(), QueryMode.HYBRID)
    result = engine.query(question, mode=query_mode, top_k=top_k)
    print_result(result, engine)  # Pass engine to print prompt


def interactive_mode(engine: LegalQueryEngine, default_mode: str, top_k: int):
    """Interactive query mode"""
    print("\n🤖 LEGAL QUERY ENGINE - Interactive Mode")
    print("="*60)
    print("Gõ câu hỏi của bạn (hoặc 'quit' để thoát)")
    print("Đổi mode: /local, /global, /hybrid")
    print("="*60 + "\n")
    
    current_mode = default_mode
    
    while True:
        try:
            user_input = input(f"[{current_mode.upper()}] ❓ Câu hỏi: ").strip()
            
            if not user_input:
                continue
            
            if user_input.lower() in ['quit', 'exit', 'q']:
                print("\n👋 Tạm biệt!")
                break
            
            # Mode change commands
            if user_input.startswith('/'):
                cmd = user_input[1:].lower()
                if cmd in ['local', 'global', 'hybrid']:
                    current_mode = cmd
                    print(f"✅ Đã chuyển sang mode: {current_mode.upper()}")
                else:
                    print(f"❌ Mode không hợp lệ: {cmd}")
                continue
            
            # Execute query
            single_query(engine, user_input, current_mode, top_k)
            
        except KeyboardInterrupt:
            print("\n\n👋 Tạm biệt!")
            break
        except Exception as e:
            print(f"\n❌ Lỗi: {e}")
            logger.exception("Query error")


def main():
    parser = argparse.ArgumentParser(
        description="Legal Knowledge Graph Query CLI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Ví dụ:
    python query_cli.py "Điều kiện thành lập doanh nghiệp là gì?"
    python query_cli.py "Người lao động có quyền gì?" --mode local
    python query_cli.py --interactive --mode hybrid
        """
    )
    
    parser.add_argument(
        "question",
        nargs="?",
        help="Câu hỏi cần trả lời"
    )
    
    parser.add_argument(
        "--mode", "-m",
        choices=['local', 'global', 'hybrid'],
        default='hybrid',
        help="Chế độ query (default: hybrid)"
    )
    
    parser.add_argument(
        "--interactive", "-i",
        action="store_true",
        help="Chạy ở chế độ tương tác"
    )
    
    parser.add_argument(
        "--config", "-c",
        default="config/settings.yaml",
        help="Đường dẫn file config (default: config/settings.yaml)"
    )
    
    parser.add_argument(
        "--top-k", "-k",
        type=int,
        default=10,
        help="Số kết quả truy xuất (default: 10)"
    )
    
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Hiển thị log chi tiết"
    )
    
    args = parser.parse_args()
    
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)
    
    # Load config
    print(f"📁 Loading config from: {args.config}")
    try:
        config = load_config(args.config)
    except Exception as e:
        print(f"❌ Cannot load config: {e}")
        sys.exit(1)
    
    # Create engine
    print("🚀 Initializing Query Engine...")
    try:
        engine = create_engine(config)
    except Exception as e:
        print(f"❌ Cannot initialize engine: {e}")
        logger.exception("Init error")
        sys.exit(1)
    
    print("✅ Query Engine ready!\n")
    
    try:
        if args.interactive:
            interactive_mode(engine, args.mode, args.top_k)
        elif args.question:
            single_query(engine, args.question, args.mode, args.top_k)
        else:
            parser.print_help()
            print("\n❌ Vui lòng cung cấp câu hỏi hoặc sử dụng --interactive")
    finally:
        engine.close()


if __name__ == "__main__":
    main()
