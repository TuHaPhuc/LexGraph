"""
Test Vertex AI Batch API with GCS Storage
==========================================
Test batch inference với Gemini qua Vertex AI, lưu kết quả vào GCS bucket.
"""

import os
import json
import time
from pathlib import Path
from datetime import datetime

# Set credentials trước khi import google libraries
credentials_path = Path(__file__).parent.parent / "config" / "application_default_credentials.json"
os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = str(credentials_path)

from google import genai
from google.genai import types
from google.cloud import storage

# Configuration
PROJECT_ID = "project-cc522a37-361b-4c41-8c3"
LOCATION = "us-east1"  # Match bucket location (us-east1 - South Carolina)
MODEL_ID = "gemini-2.5-flash"

# GCS Configuration - từ hình ảnh bucket
GCS_BUCKET = "vertex-batch-storage-001"
GCS_INPUT_PREFIX = "input"
GCS_OUTPUT_PREFIX = "output"

# Local storage configuration
LOCAL_BATCH_DIR = Path(__file__).parent.parent / "data" / "batch_inputs"
LOCAL_OUTPUT_DIR = Path(__file__).parent.parent / "data" / "batch_outputs"


def upload_batch_input_to_gcs(requests: list, job_name: str) -> str:
    """
    Save batch requests locally then upload to GCS bucket
    
    Args:
        requests: List of request dictionaries
        job_name: Unique job name
        
    Returns:
        GCS URI of uploaded file
    """
    # Tạo JSONL content
    jsonl_content = "\n".join(json.dumps(req, ensure_ascii=False) for req in requests)
    
    # Lưu local trước
    LOCAL_BATCH_DIR.mkdir(parents=True, exist_ok=True)
    local_file = LOCAL_BATCH_DIR / f"{job_name}.jsonl"
    local_file.write_text(jsonl_content, encoding="utf-8")
    print(f"💾 Saved locally to: {local_file}")
    
    # Upload to GCS
    storage_client = storage.Client(project=PROJECT_ID)
    bucket = storage_client.bucket(GCS_BUCKET)
    
    blob_name = f"{GCS_INPUT_PREFIX}/{job_name}.jsonl"
    blob = bucket.blob(blob_name)
    blob.upload_from_string(jsonl_content, content_type="application/jsonl")
    
    gcs_uri = f"gs://{GCS_BUCKET}/{blob_name}"
    print(f"☁️  Uploaded to GCS: {gcs_uri}")
    
    return gcs_uri


def download_batch_output_from_gcs(output_uri: str, job_name: str = None) -> list:
    """
    Download và parse batch output từ GCS, lưu local
    
    Args:
        output_uri: GCS URI của output folder
        job_name: Optional job name for local file naming
        
    Returns:
        List of response dictionaries
    """
    storage_client = storage.Client(project=PROJECT_ID)
    
    # Parse bucket and prefix from URI
    # Format: gs://bucket-name/prefix/
    uri_parts = output_uri.replace("gs://", "").split("/", 1)
    bucket_name = uri_parts[0]
    prefix = uri_parts[1] if len(uri_parts) > 1 else ""
    
    bucket = storage_client.bucket(bucket_name)
    blobs = list(bucket.list_blobs(prefix=prefix))
    
    results = []
    all_content = []
    for blob in blobs:
        if blob.name.endswith(".jsonl"):
            content = blob.download_as_text()
            all_content.append(content)
            for line in content.strip().split("\n"):
                if line:
                    results.append(json.loads(line))
    
    # Lưu output local
    if results and job_name:
        LOCAL_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        local_file = LOCAL_OUTPUT_DIR / f"{job_name}_output.jsonl"
        local_file.write_text("\n".join(all_content), encoding="utf-8")
        print(f"💾 Saved output locally to: {local_file}")
    
    return results


def create_batch_request(text: str, system_instruction: str = None, thinking_budget: int = 0) -> dict:
    """
    Tạo batch request theo format Vertex AI
    
    Args:
        text: User prompt text
        system_instruction: Optional system instruction
        thinking_budget: 0=tắt thinking, -1=dynamic, >0=giới hạn tokens
        
    Returns:
        Request dictionary
    """
    generation_config = {
        "temperature": 0.2,
        "maxOutputTokens": 1000,
    }
    
    # Tắt thinking để tiết kiệm chi phí thinking tokens
    if thinking_budget >= 0:
        generation_config["thinkingConfig"] = {
            "thinkingBudget": thinking_budget
        }
    
    request = {
        "request": {
            "contents": [
                {
                    "role": "user",
                    "parts": [{"text": text}]
                }
            ],
            "generationConfig": generation_config
        }
    }
    
    if system_instruction:
        request["request"]["system_instruction"] = {
            "parts": [{"text": system_instruction}]
        }
    
    return request


def test_batch_simple():
    """Test simple batch job"""
    print("=" * 60)
    print("TEST: Batch Simple Generation")
    print("=" * 60)
    
    # Initialize client với Vertex AI
    client = genai.Client(
        vertexai=True,
        project=PROJECT_ID,
        location=LOCATION,
    )
    
    # Create batch requests
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    job_name = f"batch_test_{timestamp}"
    
    requests = [
        create_batch_request("Giải thích Điều 1 Luật Doanh nghiệp 2020 trong 2 câu."),
        create_batch_request("Định nghĩa 'Công ty cổ phần' theo pháp luật Việt Nam."),
        create_batch_request("Liệt kê 3 quyền cơ bản của cổ đông."),
    ]
    
    print(f"\n📝 Job Name: {job_name}")
    print(f"📊 Number of requests: {len(requests)}")
    
    # Upload to GCS
    print("\n⏳ Uploading batch input to GCS...")
    input_uri = upload_batch_input_to_gcs(requests, job_name)
    
    # Set output URI
    output_uri = f"gs://{GCS_BUCKET}/{GCS_OUTPUT_PREFIX}/{job_name}/"
    
    print(f"📤 Input URI: {input_uri}")
    print(f"📥 Output URI: {output_uri}")
    
    # Create batch job
    print("\n⏳ Creating batch job...")
    
    batch_job = client.batches.create(
        model=MODEL_ID,
        src=input_uri,
        config=types.CreateBatchJobConfig(
            display_name=job_name,
            dest=output_uri,
        )
    )
    
    print(f"✅ Batch job created: {batch_job.name}")
    print(f"   State: {batch_job.state}")
    
    # Poll for completion
    print("\n⏳ Waiting for batch job to complete...")
    print("   (Batch jobs typically take 1-24 hours, polling every 30 seconds)")
    
    max_wait_time = 600  # 10 minutes for test
    wait_interval = 30
    elapsed = 0
    
    while elapsed < max_wait_time:
        # Get job status
        job = client.batches.get(name=batch_job.name)
        state = str(job.state)
        
        print(f"   [{elapsed}s] State: {state}")
        
        if "SUCCEEDED" in state:
            print(f"\n✅ Batch job completed successfully!")
            break
        elif "FAILED" in state or "CANCELLED" in state:
            print(f"\n❌ Batch job failed: {state}")
            return False
        
        time.sleep(wait_interval)
        elapsed += wait_interval
    
    if elapsed >= max_wait_time:
        print(f"\n⚠️  Job still running after {max_wait_time}s. Check console for status.")
        print(f"   Job name: {batch_job.name}")
        return True  # Job created successfully, just not completed yet
    
    # Download results
    print("\n⏳ Downloading results...")
    results = download_batch_output_from_gcs(output_uri, job_name)
    
    print(f"\n📊 Results ({len(results)} responses):")
    print("-" * 40)
    for i, result in enumerate(results, 1):
        print(f"\n[{i}] Status: {result.get('status', 'OK')}")
        if 'response' in result and result['response']:
            response = result['response']
            if 'candidates' in response:
                text = response['candidates'][0]['content']['parts'][0]['text']
                print(f"    Response: {text[:200]}...")
                
                # Token usage
                if 'usageMetadata' in response:
                    usage = response['usageMetadata']
                    print(f"    Tokens - Input: {usage.get('promptTokenCount', 0)}, "
                          f"Output: {usage.get('candidatesTokenCount', 0)}")
    print("-" * 40)
    
    return True


def test_batch_legal_extraction():
    """Test batch với legal entity extraction"""
    print("\n" + "=" * 60)
    print("TEST: Batch Legal Entity Extraction")
    print("=" * 60)
    
    client = genai.Client(
        vertexai=True,
        project=PROJECT_ID,
        location=LOCATION,
    )
    
    # Sample legal texts
    legal_texts = [
        """Điều 1. Phạm vi điều chỉnh
        Luật này quy định về việc thành lập, tổ chức quản lý, tổ chức lại, giải thể 
        và hoạt động có liên quan của doanh nghiệp.""",
        
        """Điều 4. Giải thích từ ngữ
        1. Doanh nghiệp là tổ chức có tên riêng, có tài sản, có trụ sở giao dịch, 
        được thành lập hoặc đăng ký thành lập theo quy định của pháp luật.""",
        
        """Điều 46. Công ty cổ phần
        Công ty cổ phần là doanh nghiệp, trong đó vốn điều lệ được chia thành nhiều phần 
        bằng nhau gọi là cổ phần.""",
    ]
    
    system_prompt = """Bạn là chuyên gia trích xuất thực thể pháp lý.
    Trích xuất các thực thể từ văn bản và trả về JSON format:
    {"entities": [{"name": "", "type": "", "description": ""}]}"""
    
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    job_name = f"batch_legal_{timestamp}"
    
    requests = [
        create_batch_request(
            f"Trích xuất thực thể pháp lý từ đoạn văn:\n\n{text}",
            system_prompt
        )
        for text in legal_texts
    ]
    
    print(f"\n📝 Job Name: {job_name}")
    print(f"📊 Number of documents: {len(requests)}")
    
    # Upload to GCS
    print("\n⏳ Uploading batch input to GCS...")
    input_uri = upload_batch_input_to_gcs(requests, job_name)
    output_uri = f"gs://{GCS_BUCKET}/{GCS_OUTPUT_PREFIX}/{job_name}/"
    
    # Create batch job
    print("\n⏳ Creating batch job...")
    
    batch_job = client.batches.create(
        model=MODEL_ID,
        src=input_uri,
        config=types.CreateBatchJobConfig(
            display_name=job_name,
            dest=output_uri,
        )
    )
    
    print(f"✅ Batch job created: {batch_job.name}")
    print(f"   State: {batch_job.state}")
    print(f"\n💡 Monitor job tại:")
    print(f"   https://console.cloud.google.com/vertex-ai/batch-predictions?project={PROJECT_ID}")
    
    return True


def list_batch_jobs():
    """List all batch jobs"""
    print("\n" + "=" * 60)
    print("LIST: All Batch Jobs")
    print("=" * 60)
    
    client = genai.Client(
        vertexai=True,
        project=PROJECT_ID,
        location=LOCATION,
    )
    
    jobs = client.batches.list()
    
    print("\n📋 Batch Jobs:")
    print("-" * 40)
    for job in jobs:
        print(f"  - {job.name}")
        print(f"    State: {job.state}")
        print(f"    Model: {job.model}")
        print()
    print("-" * 40)
    
    return True


if __name__ == "__main__":
    print("\n🚀 Starting Vertex AI Batch Tests\n")
    
    tests = [
        ("Simple Batch Job", test_batch_simple),
        ("Legal Extraction Batch", test_batch_legal_extraction),
        ("List Batch Jobs", list_batch_jobs),
    ]
    
    results = []
    for name, test_func in tests:
        try:
            success = test_func()
            results.append((name, "✅ PASSED" if success else "⚠️  PARTIAL"))
        except Exception as e:
            results.append((name, f"❌ FAILED: {e}"))
            print(f"\n❌ Error in {name}: {e}")
            import traceback
            traceback.print_exc()
    
    print("\n" + "=" * 60)
    print("TEST RESULTS SUMMARY")
    print("=" * 60)
    for name, status in results:
        print(f"  {status} - {name}")
    print("=" * 60)
    print(f"\n💡 GCS Bucket: gs://{GCS_BUCKET}/")
    print(f"   Input folder: {GCS_INPUT_PREFIX}/")
    print(f"   Output folder: {GCS_OUTPUT_PREFIX}/")
