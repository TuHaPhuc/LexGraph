#!/usr/bin/env python3
"""
Test Ollama integration: thinking + streaming
=============================================
Tests qwen3:8b and qwen3.5:9b with thinking mode via both:
  1. ollama Python SDK
  2. Our LLMProvider abstraction layer

Usage:
    source /home/anhcuong/legal-graph/legal-graph/bin/activate
    python3 scripts/test_ollama.py
"""

import os
import sys
import time

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

OLLAMA_HOST = os.environ.get("OLLAMA_HOST", "http://localhost:11435")
TEST_PROMPT = "Điều 123 Bộ luật Lao động 2019 quy định gì về nghỉ phép năm? Trả lời ngắn gọn."


def separator(title):
    print(f"\n{'='*60}")
    print(f"  {title}")
    print(f"{'='*60}\n")


# ==================== Test 1: ollama SDK - basic generate ====================
def test_sdk_basic():
    separator("Test 1: ollama SDK - Basic Generate (qwen3:8b)")
    try:
        import ollama
        client = ollama.Client(host=OLLAMA_HOST)
        
        start = time.time()
        response = client.chat(
            model="qwen3:8b",
            messages=[{"role": "user", "content": TEST_PROMPT}],
        )
        elapsed = time.time() - start
        
        content = response.message.content
        print(f"  Response ({elapsed:.1f}s, {len(content)} chars):")
        print(f"  {content[:300]}...")
        print(f"\n  ✅ SDK basic generate: OK")
        return True
    except Exception as e:
        print(f"  ❌ Error: {e}")
        return False


# ==================== Test 2: ollama SDK - thinking mode ====================
def test_sdk_thinking():
    separator("Test 2: ollama SDK - Thinking Mode (qwen3:8b, think=True)")
    try:
        import ollama
        client = ollama.Client(host=OLLAMA_HOST)
        
        start = time.time()
        response = client.chat(
            model="qwen3:8b",
            messages=[{"role": "user", "content": TEST_PROMPT}],
            think=True,
        )
        elapsed = time.time() - start
        
        content = response.message.content or ""
        thinking = response.message.thinking or ""
        
        print(f"  Thinking ({len(thinking)} chars):")
        if thinking:
            print(f"    {thinking[:300]}...")
        else:
            print(f"    (empty)")
        
        print(f"\n  Response ({elapsed:.1f}s, {len(content)} chars):")
        print(f"    {content[:300]}...")
        print(f"\n  ✅ SDK thinking mode: OK")
        return True
    except Exception as e:
        print(f"  ❌ Error: {e}")
        return False


# ==================== Test 3: ollama SDK - streaming ====================
def test_sdk_streaming():
    separator("Test 3: ollama SDK - Streaming (qwen3:8b)")
    try:
        import ollama
        client = ollama.Client(host=OLLAMA_HOST)
        
        start = time.time()
        chunks = 0
        total_text = ""
        
        stream = client.chat(
            model="qwen3:8b",
            messages=[{"role": "user", "content": TEST_PROMPT}],
            stream=True,
        )
        
        print("  Streaming chunks: ", end="", flush=True)
        for chunk in stream:
            chunks += 1
            text = chunk.message.content or ""
            total_text += text
            if chunks <= 5:
                print(f"[{repr(text[:20])}]", end="", flush=True)
            elif chunks == 6:
                print("...", end="", flush=True)
        
        elapsed = time.time() - start
        print(f"\n  Total: {chunks} chunks, {len(total_text)} chars in {elapsed:.1f}s")
        print(f"  ✅ SDK streaming: OK")
        return True
    except Exception as e:
        print(f"  ❌ Error: {e}")
        return False


# ==================== Test 4: ollama SDK - streaming + thinking ====================
def test_sdk_streaming_thinking():
    separator("Test 4: ollama SDK - Streaming + Thinking (qwen3:8b)")
    try:
        import ollama
        client = ollama.Client(host=OLLAMA_HOST)
        
        start = time.time()
        thinking_text = ""
        response_text = ""
        thinking_chunks = 0
        response_chunks = 0
        
        stream = client.chat(
            model="qwen3:8b",
            messages=[{"role": "user", "content": TEST_PROMPT}],
            stream=True,
            think=True,
        )
        
        print("  Streaming with thinking...")
        for chunk in stream:
            thinking_part = getattr(chunk.message, 'thinking', None) or ""
            content_part = chunk.message.content or ""
            
            if thinking_part:
                thinking_chunks += 1
                thinking_text += thinking_part
            if content_part:
                response_chunks += 1
                response_text += content_part
        
        elapsed = time.time() - start
        print(f"  Thinking: {thinking_chunks} chunks, {len(thinking_text)} chars")
        if thinking_text:
            print(f"    Preview: {thinking_text[:200]}...")
        print(f"  Response: {response_chunks} chunks, {len(response_text)} chars")
        if response_text:
            print(f"    Preview: {response_text[:200]}...")
        print(f"  Total time: {elapsed:.1f}s")
        print(f"  ✅ SDK streaming+thinking: OK")
        return True
    except Exception as e:
        print(f"  ❌ Error: {e}")
        return False


# ==================== Test 5: qwen3.5:9b thinking ====================
def test_qwen35():
    separator("Test 5: qwen3.5:9b - Thinking + Streaming")
    try:
        import ollama
        client = ollama.Client(host=OLLAMA_HOST)
        
        start = time.time()
        thinking_text = ""
        response_text = ""
        
        stream = client.chat(
            model="qwen3.5:9b",
            messages=[{"role": "user", "content": TEST_PROMPT}],
            stream=True,
            think=True,
        )
        
        for chunk in stream:
            thinking_part = getattr(chunk.message, 'thinking', None) or ""
            content_part = chunk.message.content or ""
            thinking_text += thinking_part
            response_text += content_part
        
        elapsed = time.time() - start
        print(f"  Thinking: {len(thinking_text)} chars")
        if thinking_text:
            print(f"    Preview: {thinking_text[:200]}...")
        print(f"  Response ({elapsed:.1f}s): {len(response_text)} chars")
        if response_text:
            print(f"    Preview: {response_text[:200]}...")
        print(f"  ✅ qwen3.5:9b streaming+thinking: OK")
        return True
    except Exception as e:
        print(f"  ❌ Error: {e}")
        return False


# ==================== Test 6: LLMProvider abstraction ====================
def test_llm_provider():
    separator("Test 6: LLMProvider Abstraction Layer (OllamaProvider)")
    try:
        from query.agentic.llm_provider import create_provider
        
        # Test basic generate
        print("  6a. OllamaProvider.generate()...")
        provider = create_provider(
            {"provider": "ollama", "model": "qwen3:8b"},
            ollama_host=OLLAMA_HOST,
        )
        start = time.time()
        result = provider.generate(TEST_PROMPT, temperature=0.3, max_tokens=1024)
        elapsed = time.time() - start
        print(f"      Response ({elapsed:.1f}s, {len(result)} chars): {result[:200]}...")
        print(f"      ✅ generate(): OK")
        
        # Test thinking
        print("\n  6b. OllamaProvider.generate_with_thinking()...")
        start = time.time()
        response_text, thinking_text = provider.generate_with_thinking(
            TEST_PROMPT, temperature=0.3, max_tokens=2048, show_thinking=True
        )
        elapsed = time.time() - start
        print(f"      Thinking ({len(thinking_text)} chars): {thinking_text[:150]}...")
        print(f"      Response ({elapsed:.1f}s, {len(response_text)} chars): {response_text[:150]}...")
        print(f"      ✅ generate_with_thinking(): OK")
        
        # Test streaming
        print("\n  6c. OllamaProvider.generate_stream()...")
        start = time.time()
        thinking_acc = []
        text_acc = []
        
        def on_think(t):
            thinking_acc.append(t)
        def on_txt(t):
            text_acc.append(t)
        
        full_text, full_thinking = provider.generate_stream(
            TEST_PROMPT, temperature=0.3, show_thinking=True,
            on_thinking=on_think, on_text=on_txt,
        )
        
        elapsed = time.time() - start
        print(f"      Thinking callbacks: {len(thinking_acc)}, total {len(full_thinking)} chars")
        print(f"      Text callbacks: {len(text_acc)}, total {len(full_text)} chars")
        print(f"      Time: {elapsed:.1f}s")
        print(f"      ✅ generate_stream(): OK")
        
        return True
    except Exception as e:
        import traceback
        print(f"  ❌ Error: {e}")
        traceback.print_exc()
        return False


# ==================== Main ====================
def main():
    print("=" * 60)
    print("  Ollama Integration Test Suite")
    print(f"  Host: {OLLAMA_HOST}")
    print("=" * 60)
    
    # Check ollama SDK
    try:
        import ollama
        ver = getattr(ollama, '__version__', 'unknown')
        print(f"  ollama SDK version: {ver}")
    except ImportError:
        print("  ❌ ollama SDK not installed! Run: pip install ollama")
        sys.exit(1)
    
    # Check connectivity
    try:
        client = ollama.Client(host=OLLAMA_HOST)
        models = client.list()
        model_names = [m.model for m in models.models]
        print(f"  Available models: {', '.join(model_names)}")
    except Exception as e:
        print(f"  ❌ Cannot connect to Ollama at {OLLAMA_HOST}: {e}")
        sys.exit(1)
    
    results = {}
    
    # Run tests
    results["SDK basic"] = test_sdk_basic()
    results["SDK thinking"] = test_sdk_thinking()
    results["SDK streaming"] = test_sdk_streaming()
    results["SDK stream+think"] = test_sdk_streaming_thinking()
    
    if "qwen3.5:9b" in model_names:
        results["qwen3.5:9b"] = test_qwen35()
    else:
        print(f"\n  ⚠️  Skipping qwen3.5:9b test (not pulled)")
    
    results["LLMProvider"] = test_llm_provider()
    
    # Summary
    separator("Summary")
    passed = sum(1 for v in results.values() if v)
    total = len(results)
    for name, ok in results.items():
        status = "✅" if ok else "❌"
        print(f"  {status} {name}")
    print(f"\n  {passed}/{total} tests passed")
    
    if passed == total:
        print("  🎉 All tests passed! Ollama is ready for production.")
    else:
        print("  ⚠️  Some tests failed. Check errors above.")
    
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
