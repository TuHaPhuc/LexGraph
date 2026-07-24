#!/usr/bin/env python
"""
Agentic Query CLI
=================
Command-line interface for testing the agentic query system.

Usage:
    python query_agentic_cli.py "Câu hỏi của bạn"
    python query_agentic_cli.py --trace "Câu hỏi của bạn"
    python query_agentic_cli.py --interactive
"""

import argparse
import json
import logging
import sys
from pathlib import Path
from datetime import datetime

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(name)s: %(message)s'
)
logger = logging.getLogger(__name__)

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent))

from query.agentic import AgenticQueryEngine, AgenticQueryResult


def print_citations(citations, verbose: bool = False):
    """Print citations in a formatted way"""
    if not citations:
        print("\n📚 Không có trích dẫn")
        return
    
    print("\n📚 Trích dẫn:")
    print("-" * 40)
    for cit in citations:
        print(f"  {cit.id} {cit.article_number} - {cit.law_name}")
        if verbose and cit.content_snippet:
            print(f"      \"{cit.content_snippet[:100]}...\"")
    print("-" * 40)


def run_streaming_query(engine: AgenticQueryEngine, question: str, show_trace: bool = False, verbose: bool = False, force_strategy: str = None):
    """Run query with streaming response and thinking display"""
    import sys
    
    print("\n" + "=" * 60)
    print("🤖 AGENTIC QUERY (STREAMING MODE)")
    print("=" * 60)
    print(f"\n❓ Câu hỏi: {question}")
    
    thinking_shown = False
    answer_started = False
    
    def on_thinking(text):
        nonlocal thinking_shown
        if not thinking_shown:
            print("\n💭 Suy luận:")
            print("-" * 40)
            thinking_shown = True
        print(text, end="", flush=True)
    
    def on_text(text):
        nonlocal answer_started
        if not answer_started:
            if thinking_shown:
                print("\n" + "-" * 40)
            print("\n💡 Câu trả lời:")
            answer_started = True
        print(text, end="", flush=True)
    
    print("\n⏳ Đang xử lý...")
    
    # Run query with streaming callbacks
    # Always return_trace=True so trace file has all steps
    result = engine.query(
        question,
        return_trace=True,  # Always get full trace for file saving
        on_thinking=on_thinking,
        on_text=on_text,
        force_strategy=force_strategy
    )
    
    # Print newline after streaming
    print("\n")
    
    # Print metadata and citations
    print(f"\n📊 Confidence: {result.confidence:.2%}")
    print_citations(result.citations, verbose)
    
    if result.metadata:
        print("\n📈 Metadata:")
        print(f"   • Time: {result.metadata.get('total_time', 0):.1f}s")
        print(f"   • Verification: {'✓' if result.metadata.get('verification_passed') else '✗'}")
        if result.trace_file:
            print(f"   • Trace: {result.trace_file}")
    
    if show_trace:
        print_trace(result.reasoning_trace, verbose)
    
    print("\n" + "=" * 60)


def print_trace(trace, verbose: bool = False):
    """Print reasoning trace"""
    if not trace:
        print("\n📝 Không có trace")
        return
    
    print("\n📝 Reasoning Trace:")
    print("=" * 60)
    
    for i, step in enumerate(trace, 1):
        icon = {
            "plan": "🎯",
            "retrieve": "🔍",
            "evaluate": "📊",
            "refine": "🔄",
            "generate": "✍️",
            "reflect": "🤔"
        }.get(step.step_type.value, "•")
        
        print(f"\n{icon} Step {i}: {step.step_name}")
        print(f"   ⏱️  Duration: {step.duration_ms}ms")
        print(f"   📥 Input: {step.input_summary}")
        print(f"   📤 Output: {step.output_summary}")
        
        if verbose and step.full_output:
            print(f"   📋 Full Output:")
            output_str = json.dumps(step.full_output, ensure_ascii=False, indent=6)
            # Truncate if too long
            if len(output_str) > 500:
                output_str = output_str[:500] + "..."
            print(output_str)
    
    print("\n" + "=" * 60)


def print_result(result: AgenticQueryResult, show_trace: bool = False, verbose: bool = False):
    """Print query result"""
    print("\n" + "=" * 60)
    print("🤖 AGENTIC QUERY RESULT")
    print("=" * 60)
    
    print(f"\n❓ Câu hỏi: {result.query}")
    print(f"\n💡 Câu trả lời:\n{result.answer}")
    
    print(f"\n📊 Confidence: {result.confidence:.2%}")
    
    # Print citations
    print_citations(result.citations, verbose)
    
    # Print metadata
    if result.metadata:
        print("\n📈 Metadata:")
        print(f"   • Model: {result.metadata.get('model', 'N/A')}")
        print(f"   • Max Iterations: {result.metadata.get('max_iterations', 'N/A')}")
        print(f"   • Iterations Used: {result.metadata.get('iterations_used', result.iterations_used)}")
        print(f"   • Confidence Threshold: {result.metadata.get('confidence_threshold', 'N/A')}")
        print(f"   • Entities: {result.metadata.get('total_entities', 'N/A')}")
        print(f"   • Articles: {result.metadata.get('total_articles', 'N/A')}")
        print(f"   • Time: {result.metadata.get('total_time', 0):.1f}s ({result.metadata.get('processing_time_ms', 0)}ms)")
        print(f"   • Verification: {'✓' if result.metadata.get('verification_passed') else '✗'}")
        if result.trace_file:
            print(f"   • Trace: {result.trace_file}")
    
    # Print trace if requested
    if show_trace:
        print_trace(result.reasoning_trace, verbose)
    
    print("\n" + "=" * 60)


def run_interactive(engine: AgenticQueryEngine, show_trace: bool = False, verbose: bool = False, force_strategy: str = None):
    """Run interactive query session"""
    print("\n" + "=" * 60)
    print("🤖 AGENTIC QUERY - INTERACTIVE MODE")
    print("=" * 60)
    print("Nhập 'exit' hoặc 'quit' để thoát")
    print("Nhập 'trace on/off' để bật/tắt trace")
    print("Nhập 'verbose on/off' để bật/tắt verbose")
    if force_strategy:
        print(f"Strategy: {force_strategy}")
    print("=" * 60 + "\n")
    
    while True:
        try:
            question = input("❓ Câu hỏi: ").strip()
            
            if not question:
                continue
            
            if question.lower() in ['exit', 'quit', 'q']:
                print("👋 Tạm biệt!")
                break
            
            if question.lower() == 'trace on':
                show_trace = True
                print("✓ Trace đã bật")
                continue
            elif question.lower() == 'trace off':
                show_trace = False
                print("✓ Trace đã tắt")
                continue
            
            if question.lower() == 'verbose on':
                verbose = True
                print("✓ Verbose đã bật")
                continue
            elif question.lower() == 'verbose off':
                verbose = False
                print("✓ Verbose đã tắt")
                continue
            
            # Execute query
            print("\n⏳ Đang xử lý...")
            result = engine.query(question, return_trace=show_trace, force_strategy=force_strategy)
            print_result(result, show_trace, verbose)
            
        except KeyboardInterrupt:
            print("\n👋 Tạm biệt!")
            break
        except Exception as e:
            print(f"\n❌ Lỗi: {e}")


def main():
    parser = argparse.ArgumentParser(
        description="Agentic Query CLI for Vietnamese Legal Knowledge Graph",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
    python query_agentic_cli.py "Thời gian thử việc tối đa là bao lâu?"
    python query_agentic_cli.py --trace "Quyền của người lao động khi bị sa thải?"
    python query_agentic_cli.py --interactive
    python query_agentic_cli.py --config config/settings.yaml "Câu hỏi"
        """
    )
    
    parser.add_argument(
        "question",
        nargs="?",
        help="Legal question to ask"
    )
    
    parser.add_argument(
        "-i", "--interactive",
        action="store_true",
        help="Run in interactive mode"
    )
    
    parser.add_argument(
        "-t", "--trace",
        action="store_true",
        help="Show reasoning trace"
    )
    
    parser.add_argument(
        "-s", "--stream",
        action="store_true",
        help="Enable streaming mode with thinking display"
    )
    
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Verbose output"
    )
    
    parser.add_argument(
        "-c", "--config",
        default="config/settings.yaml",
        help="Path to config file (default: config/settings.yaml)"
    )
    
    parser.add_argument(
        "--no-save",
        action="store_true",
        help="Don't save trace to file"
    )
    
    parser.add_argument(
        "--model",
        default="gemini-2.5-flash",
        help="Model name (default: gemini-2.5-flash)"
    )
    
    parser.add_argument(
        "--max-iterations",
        type=int,
        default=2,
        help="Max reasoning iterations (default: 2)"
    )
    
    parser.add_argument(
        "--strategy",
        choices=["local", "global", "hybrid", "entity_focused", "relationship_focused"],
        default=None,
        help="Force retrieval strategy (local=1 LLM call, hybrid=2 LLM calls per iteration)"
    )
    
    parser.add_argument(
        "--no-reflect",
        action="store_true",
        help="Skip self-reflection step to save ~14s"
    )
    
    parser.add_argument(
        "--fast",
        action="store_true",
        help="Fast mode: --strategy local --no-reflect (saves ~50s)"
    )
    
    args = parser.parse_args()
    
    # Handle --fast mode
    if args.fast:
        if not args.strategy:
            args.strategy = "local"
        args.no_reflect = True
    
    # Validate arguments
    if not args.interactive and not args.question:
        parser.error("Please provide a question or use --interactive mode")
    
    # Initialize engine
    try:
        print("🔧 Initializing Agentic Query Engine...")
        
        # Try from config first
        if Path(args.config).exists():
            engine = AgenticQueryEngine.from_config(args.config)
        else:
            engine = AgenticQueryEngine(
                model_name=args.model,
                max_iterations=args.max_iterations,
                save_trace=not args.no_save
            )
        
        # Apply CLI overrides
        if args.no_reflect:
            engine.skip_self_reflection = True
            print("⚡ Self-reflection disabled (--no-reflect)")
        
        if args.fast:
            print("⚡ Fast mode: local strategy + no reflection")
        
        print("✓ Engine initialized\n")
        
    except Exception as e:
        print(f"❌ Failed to initialize engine: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
    
    try:
        if args.interactive:
            run_interactive(engine, args.trace, args.verbose, args.strategy)
        elif args.stream:
            # Streaming mode with thinking display
            run_streaming_query(engine, args.question, args.trace, args.verbose, args.strategy)
        else:
            # Always get full trace for saving, but only display if --trace flag
            result = engine.query(
                args.question,
                return_trace=True,  # Always get trace for file saving
                save_trace=not args.no_save,
                force_strategy=args.strategy
            )
            print_result(result, args.trace, args.verbose)
            
    finally:
        engine.close()


if __name__ == "__main__":
    main()
