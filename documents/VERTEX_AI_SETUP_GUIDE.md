# Hướng dẫn sử dụng Vertex AI API

## Mục lục
1. [Setup môi trường](#1-setup-môi-trường)
2. [Cấu hình credentials](#2-cấu-hình-credentials)
3. [Sử dụng Realtime API](#3-sử-dụng-realtime-api)
4. [Sử dụng Batch API](#4-sử-dụng-batch-api)
5. [Chi phí và giới hạn](#5-chi-phí-và-giới-hạn)

---

Control thinking budget
The thinking budget allows the model to dynamically think for a task or select how many tokens to use for reasoning for certain tasks. It allows users to control quality and speed of response.

Setting budget to 0 turns off thinking and turns the model into a non-thinking model for simpler tasks.

You set the optional thinking_budget parameter in the ThinkingConfig to control and configure how much a model thinks on a given user prompt.

When unset -> dynamic thinking (default)
When set to 0 -> thinking is disabled.
When set to [1-24576] -> model uses the allocated thinking budget
Then use the generate_content or generate_content_stream method to send a request to generate content with the thinking_config.

## 1. Setup môi trường

### 1.1. Tạo Python virtual environment

```bash
# Tạo venv trong project folder
cd /home/anhcuong/legal-graph
python3 -m venv legal-graph

# Activate môi trường
source legal-graph/bin/activate
```

### 1.2. Cài đặt thư viện cần thiết

```bash
pip install --upgrade pip
pip install google-genai google-cloud-aiplatform google-cloud-storage
```

Hoặc cài từ requirements.txt:
```bash
pip install -r requirements.txt
```

---

## 2. Cấu hình credentials

### 2.1. File credentials JSON

Đảm bảo file `application_default_credentials.json` đã có tại:
```
/home/anhcuong/legal-graph/config/application_default_credentials.json
```

File này có cấu trúc:
```json
{
  "client_id": "xxx.apps.googleusercontent.com",
  "client_secret": "xxx",
  "quota_project_id": "project-xxx",
  "refresh_token": "xxx",
  "type": "authorized_user",
  "universe_domain": "googleapis.com"
}
```

### 2.2. Set biến môi trường

**Cách 1: Set trong terminal (tạm thời)**
```bash
export GOOGLE_APPLICATION_CREDENTIALS="/home/anhcuong/legal-graph/config/application_default_credentials.json"
```

**Cách 2: Thêm vào activate script (tự động khi activate venv)**
```bash
echo 'export GOOGLE_APPLICATION_CREDENTIALS="/home/anhcuong/legal-graph/config/application_default_credentials.json"' >> legal-graph/bin/activate
```

**Cách 3: Set trong code Python**
```python
import os
from pathlib import Path

credentials_path = Path(__file__).parent.parent / "config" / "application_default_credentials.json"
os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = str(credentials_path)
```

### 2.3. Kiểm tra kết nối

```python
from google.cloud import aiplatform

aiplatform.init(
    project="project-cc522a37-361b-4c41-8c3",
    location="us-central1",
)

print("Connected to Vertex AI!")
```

---

## 3. Sử dụng Realtime API

### 3.1. Cấu hình cơ bản

```python
import os
from pathlib import Path

# Set credentials
credentials_path = Path("config/application_default_credentials.json").absolute()
os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = str(credentials_path)

from google import genai
from google.genai import types

# Configuration
PROJECT_ID = "project-cc522a37-361b-4c41-8c3"
LOCATION = "us-central1"  # hoặc us-east1
MODEL_ID = "gemini-2.5-flash"

# Initialize client
client = genai.Client(
    vertexai=True,
    project=PROJECT_ID,
    location=LOCATION,
)
```

### 3.2. Generate content cơ bản

```python
response = client.models.generate_content(
    model=MODEL_ID,
    contents="Giải thích Luật Doanh nghiệp 2020 trong 3 câu.",
    config=types.GenerateContentConfig(
        temperature=0.2,
        max_output_tokens=500,
    )
)

print(response.text)

# Xem token usage
if response.usage_metadata:
    print(f"Input tokens: {response.usage_metadata.prompt_token_count}")
    print(f"Output tokens: {response.usage_metadata.candidates_token_count}")
```

### 3.3. Generate với JSON output

```python
response = client.models.generate_content(
    model=MODEL_ID,
    contents="Trích xuất thực thể từ: Công ty cổ phần ABC",
    config=types.GenerateContentConfig(
        temperature=0.1,
        max_output_tokens=1000,
        response_mime_type="application/json",  # Force JSON output
    )
)

import json
entities = json.loads(response.text)
```

### 3.4. Streaming response

```python
response = client.models.generate_content_stream(
    model=MODEL_ID,
    contents="Liệt kê 5 loại hình doanh nghiệp.",
    config=types.GenerateContentConfig(
        temperature=0.2,
        max_output_tokens=500,
    )
)

for chunk in response:
    if chunk.text:
        print(chunk.text, end="", flush=True)
```

### 3.5. Sử dụng System Instruction

```python
response = client.models.generate_content(
    model=MODEL_ID,
    contents="Điều 1 Luật Doanh nghiệp 2020",
    config=types.GenerateContentConfig(
        temperature=0.1,
        max_output_tokens=1000,
        system_instruction="Bạn là chuyên gia pháp luật. Trả lời ngắn gọn.",
    )
)
```

---

## 4. Sử dụng Batch API

### 4.1. Chuẩn bị GCS Bucket

Bucket đã tạo sẵn:
- **Bucket**: `vertex-batch-storage-001`
- **Location**: `us-east1` (South Carolina)
- **Input folder**: `input/`
- **Output folder**: `output/`

### 4.2. Cấu hình Batch

```python
import os
import json
from pathlib import Path
from datetime import datetime

# Set credentials
credentials_path = Path("config/application_default_credentials.json").absolute()
os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = str(credentials_path)

from google import genai
from google.genai import types
from google.cloud import storage

# Configuration
PROJECT_ID = "project-cc522a37-361b-4c41-8c3"
LOCATION = "us-east1"  # Phải match với bucket location
MODEL_ID = "gemini-2.5-flash"

# GCS Configuration
GCS_BUCKET = "vertex-batch-storage-001"
GCS_INPUT_PREFIX = "input"
GCS_OUTPUT_PREFIX = "output"

# Local storage (optional)
LOCAL_BATCH_DIR = Path("data/batch_inputs")
LOCAL_OUTPUT_DIR = Path("data/batch_outputs")
```

### 4.3. Tạo Batch Request

Format JSONL cho mỗi request:
```json
{"request":{"contents":[{"role":"user","parts":[{"text":"Your prompt here"}]}],"generationConfig":{"temperature":0.2,"maxOutputTokens":1000,"thinkingConfig":{"thinkingBudget":0}}}}
```

> **⚠️ Lưu ý về Thinking Tokens:**
> Gemini 2.5 Flash là model "thinking-by-default" — nếu không có `thinkingConfig`, model sẽ tự động thinking và sinh ra thinking tokens (bị tính phí riêng).
> - `thinkingBudget: 0` — Tắt hoàn toàn thinking (khuyến nghị cho extraction tasks)
> - `thinkingBudget: -1` — Dynamic thinking (mặc định, tốn kém nhất)
> - `thinkingBudget: 1024` — Giới hạn số thinking tokens

**Hàm tạo request:**
```python
def create_batch_request(text: str, system_instruction: str = None, thinking_budget: int = 0) -> dict:
    """Tạo batch request theo format Vertex AI
    
    Args:
        thinking_budget: 0=tắt thinking, -1=dynamic, >0=giới hạn tokens
    """
    generation_config = {
        "temperature": 0.2,
        "maxOutputTokens": 1000,
    }
    
    # Tắt thinking để tiết kiệm chi phí (quan trọng!)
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
```

### 4.4. Upload Input lên GCS

```python
def upload_batch_input_to_gcs(requests: list, job_name: str) -> str:
    """Lưu local + upload lên GCS"""
    
    # Tạo JSONL content
    jsonl_content = "\n".join(json.dumps(req, ensure_ascii=False) for req in requests)
    
    # Lưu local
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
```

### 4.5. Tạo và chạy Batch Job

```python
def run_batch_job(requests: list, job_name: str = None):
    """Tạo và submit batch job"""
    
    # Generate job name nếu chưa có
    if not job_name:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        job_name = f"batch_{timestamp}"
    
    # Initialize client
    client = genai.Client(
        vertexai=True,
        project=PROJECT_ID,
        location=LOCATION,
    )
    
    # Upload input
    input_uri = upload_batch_input_to_gcs(requests, job_name)
    output_uri = f"gs://{GCS_BUCKET}/{GCS_OUTPUT_PREFIX}/{job_name}/"
    
    # Create batch job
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
    print(f"   Output: {output_uri}")
    
    return batch_job

# Ví dụ sử dụng
requests = [
    create_batch_request("Giải thích Điều 1 Luật DN 2020"),
    create_batch_request("Định nghĩa 'Công ty cổ phần'"),
    create_batch_request("Liệt kê quyền cổ đông"),
]

job = run_batch_job(requests)
```

### 4.6. Kiểm tra trạng thái Batch Job

```python
def check_batch_status(job_name: str = None):
    """Liệt kê và kiểm tra trạng thái batch jobs"""
    
    client = genai.Client(
        vertexai=True,
        project=PROJECT_ID,
        location=LOCATION,
    )
    
    print("📋 Batch Jobs:")
    print("-" * 60)
    
    for job in client.batches.list():
        print(f"Name: {job.name}")
        print(f"  State: {job.state}")
        print(f"  Model: {job.model}")
        if hasattr(job, 'create_time') and job.create_time:
            print(f"  Created: {job.create_time}")
        print()

# Các trạng thái có thể:
# - JOB_STATE_PENDING: Đang queue chờ capacity (có thể đến 72 giờ)
# - JOB_STATE_RUNNING: Đang xử lý
# - JOB_STATE_SUCCEEDED: Hoàn thành
# - JOB_STATE_FAILED: Thất bại
# - JOB_STATE_CANCELLED: Đã hủy
```

### 4.7. Download kết quả

```python
def download_batch_output(output_uri: str, job_name: str = None) -> list:
    """Download kết quả từ GCS"""
    
    storage_client = storage.Client(project=PROJECT_ID)
    
    # Parse URI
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
    
    # Lưu local
    if results and job_name:
        LOCAL_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        local_file = LOCAL_OUTPUT_DIR / f"{job_name}_output.jsonl"
        local_file.write_text("\n".join(all_content), encoding="utf-8")
        print(f"💾 Saved output to: {local_file}")
    
    return results
```

### 4.8. Parse kết quả Batch

```python
def parse_batch_results(results: list):
    """Parse và hiển thị kết quả batch"""
    
    for i, result in enumerate(results, 1):
        status = result.get('status', '')
        
        if status:  # Có lỗi
            print(f"[{i}] ❌ Error: {status}")
        else:
            response = result.get('response', {})
            if 'candidates' in response:
                text = response['candidates'][0]['content']['parts'][0]['text']
                print(f"[{i}] ✅ {text[:100]}...")
                
                # Token usage
                usage = response.get('usageMetadata', {})
                print(f"    Tokens: {usage.get('promptTokenCount', 0)} in / "
                      f"{usage.get('candidatesTokenCount', 0)} out")
```

### 4.9. Hủy Batch Job

```python
def cancel_batch_job(job_name: str):
    """Hủy batch job đang chạy"""
    
    client = genai.Client(
        vertexai=True,
        project=PROJECT_ID,
        location=LOCATION,
    )
    
    client.batches.cancel(name=job_name)
    print(f"✅ Cancelled job: {job_name}")

# Lưu ý: Chỉ bị tính tiền cho requests đã completed
```

---

## 5. Chi phí và giới hạn

### 5.1. Giá Batch API (gemini-2.5-flash)

| Loại | Giá chuẩn | Giá Batch (giảm 50%) |
|------|-----------|---------------------|
| Input tokens | $0.15/1M | $0.075/1M |
| Output tokens | $0.60/1M | $0.30/1M |
| **Thinking output tokens** | **$3.50/1M** | **$1.75/1M** |
| Cached input | $0.01875/1M | $0.01875/1M |

> **⚠️ Cảnh báo:** Thinking output tokens **đắt gấp ~6 lần** output tokens thường.
> Nếu không cần reasoning phức tạp (ví dụ: entity extraction), hãy tắt thinking bằng cách
> thêm `thinkingConfig: {thinkingBudget: 0}` vào `generationConfig`.

### 5.2. Giới hạn Batch Job

| Giới hạn | Giá trị |
|----------|---------|
| Max requests/job | 200,000 |
| Max file size (GCS) | 1 GB |
| Queue time (max) | 72 giờ |
| Processing time (max) | 24 giờ |
| Quota | Không cố định (shared pool) |

### 5.3. Khi nào dùng Batch vs Realtime?

**Dùng Batch khi:**
- Xử lý lượng lớn dữ liệu (>100 requests)
- Không cần kết quả ngay lập tức
- Muốn tiết kiệm 50% chi phí
- Extraction, annotation, classification hàng loạt

**Dùng Realtime khi:**
- Cần response ngay (<5 giây)
- Interactive application
- Chat, Q&A real-time
- Số lượng requests nhỏ

---

## 6. File test mẫu

- Realtime test: `tests/test_vertex_realtime.py`
- Batch test: `tests/test_vertex_batch.py`
- Connection test: `tests/test_vertex.py`

**Chạy test:**
```bash
cd /home/anhcuong/legal-graph
source legal-graph/bin/activate

# Test connection
python tests/test_vertex.py

# Test realtime
python tests/test_vertex_realtime.py

# Test batch
python tests/test_vertex_batch.py
```

---

## 7. Troubleshooting

### Lỗi credentials
```
DefaultCredentialsError: Could not automatically determine credentials
```
→ Kiểm tra `GOOGLE_APPLICATION_CREDENTIALS` đã set đúng path chưa

### Lỗi permission GCS
```
403 Forbidden: Access denied
```
→ Kiểm tra Service Account có quyền Storage Object Admin trên bucket

### Batch job stuck ở PENDING
→ Bình thường, có thể queue đến 72h. Kiểm tra console để theo dõi.

### Batch job FAILED
→ Kiểm tra format JSONL input có đúng không. Xem error message trong output file.
