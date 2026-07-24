"""
Test Vertex AI Realtime API
============================
Test kết nối và gọi API realtime với Gemini qua Vertex AI.
"""

import os
from pathlib import Path

# Set credentials trước khi import google libraries
credentials_path = Path(__file__).parent.parent / "config" / "application_default_credentials.json"
os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = str(credentials_path)

from google import genai
from google.genai import types

# Configuration
PROJECT_ID = "project-cc522a37-361b-4c41-8c3"
LOCATION = "us-central1"
MODEL_ID = "gemini-2.5-flash"


def test_realtime_simple():
    """Test simple realtime generation"""
    print("=" * 60)
    print("TEST: Realtime Simple Generation")
    print("=" * 60)
    
    # Initialize client với Vertex AI
    client = genai.Client(
        vertexai=True,
        project=PROJECT_ID,
        location=LOCATION,
    )
    
    # Test prompt
    prompt = "Giải thích ngắn gọn về Luật Doanh nghiệp Việt Nam 2020 trong 3 câu."
    
    print(f"\n📝 Prompt: {prompt}")
    print("\n⏳ Đang gọi API...")
    
    response = client.models.generate_content(
        model=MODEL_ID,
        contents=prompt,
        config=types.GenerateContentConfig(
            temperature=0.2,
            max_output_tokens=500,
        )
    )
    
    print("\n✅ Response:")
    print("-" * 40)
    print(response.text)
    print("-" * 40)
    
    # Print usage metadata
    if hasattr(response, 'usage_metadata') and response.usage_metadata:
        print(f"\n📊 Usage Metadata:")
        print(f"   - Input tokens: {response.usage_metadata.prompt_token_count}")
        print(f"   - Output tokens: {response.usage_metadata.candidates_token_count}")
        print(f"   - Total tokens: {response.usage_metadata.total_token_count}")
    
    return True


def test_realtime_legal_extraction():
    """Test realtime với prompt extraction pháp luật"""
    print("\n" + "=" * 60)
    print("TEST: Realtime Legal Entity Extraction")
    print("=" * 60)
    
    client = genai.Client(
        vertexai=True,
        project=PROJECT_ID,
        location=LOCATION,
    )
    
    # Sample legal text
    legal_text = """
    Điều 1. Phạm vi điều chỉnh
    Luật này quy định về việc thành lập, tổ chức quản lý, tổ chức lại, giải thể 
    và hoạt động có liên quan của doanh nghiệp, bao gồm công ty trách nhiệm hữu hạn, 
    công ty cổ phần, công ty hợp danh và doanh nghiệp tư nhân; quy định về nhóm công ty.
    """
    
    extraction_prompt = f"""
    Trích xuất các thực thể pháp lý từ đoạn văn bản sau:
    
    {legal_text}
    
    Trả về JSON với format:
    {{
        "entities": [
            {{"name": "tên thực thể", "type": "loại", "description": "mô tả ngắn"}}
        ]
    }}
    """
    
    print(f"\n📝 Legal Text: {legal_text[:100]}...")
    print("\n⏳ Đang trích xuất entities...")
    
    response = client.models.generate_content(
        model=MODEL_ID,
        contents=extraction_prompt,
        config=types.GenerateContentConfig(
            temperature=0.1,
            max_output_tokens=1000,
            response_mime_type="application/json",
        )
    )
    
    print("\n✅ Extracted Entities:")
    print("-" * 40)
    print(response.text)
    print("-" * 40)
    
    return True


def test_realtime_streaming():
    """Test streaming response"""
    print("\n" + "=" * 60)
    print("TEST: Realtime Streaming")
    print("=" * 60)
    
    client = genai.Client(
        vertexai=True,
        project=PROJECT_ID,
        location=LOCATION,
    )
    
    prompt = "Liệt kê 5 loại hình doanh nghiệp theo Luật Doanh nghiệp Việt Nam."
    
    print(f"\n📝 Prompt: {prompt}")
    print("\n⏳ Streaming response...")
    print("-" * 40)
    
    response = client.models.generate_content_stream(
        model=MODEL_ID,
        contents=prompt,
        config=types.GenerateContentConfig(
            temperature=0.2,
            max_output_tokens=500,
        )
    )
    
    full_text = ""
    for chunk in response:
        if chunk.text:
            print(chunk.text, end="", flush=True)
            full_text += chunk.text
    
    print("\n" + "-" * 40)
    print(f"✅ Streaming hoàn tất ({len(full_text)} chars)")
    
    return True


if __name__ == "__main__":
    print("\n🚀 Starting Vertex AI Realtime Tests\n")
    
    tests = [
        ("Simple Generation", test_realtime_simple),
        ("Legal Extraction", test_realtime_legal_extraction),
        ("Streaming", test_realtime_streaming),
    ]
    
    results = []
    for name, test_func in tests:
        try:
            success = test_func()
            results.append((name, "✅ PASSED"))
        except Exception as e:
            results.append((name, f"❌ FAILED: {e}"))
            print(f"\n❌ Error in {name}: {e}")
    
    print("\n" + "=" * 60)
    print("TEST RESULTS SUMMARY")
    print("=" * 60)
    for name, status in results:
        print(f"  {status} - {name}")
    print("=" * 60)
