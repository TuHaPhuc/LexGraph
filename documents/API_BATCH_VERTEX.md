atch inference with Gemini

To see an example of using batch inference, run the "Intro to Batch Predictions with the Gemini API" notebook in one of the following environments:

Open in Colab | Open in Colab Enterprise | Open in Vertex AI Workbench | View on GitHub

Get asynchronous, high-throughput, and cost-effective inference for your large-scale data processing needs with Gemini's batch inference (formerly known as batch prediction). This guide will walk you through the value of batch inference, how it works, its limitations, and best practices for optimal results.

Why use batch inference?
In many real-world scenarios, you don't need an immediate response from a language model. Instead, you might have a large dataset of prompts that you need to process efficiently and affordably. This is where batch inference shines.

Key benefits include:

Cost-Effectiveness: Batch processing is offered at a 50% discounted rate compared to real-time inference, making it ideal for large-scale, non-urgent tasks. Implicit caching is enabled by default for Gemini 2.5 Pro, Gemini 2.5 Flash, and Gemini 2.5 Flash-Lite. Implicit caching provides a 90% discount on cached tokens compared to standard input tokens. However, the discounts for cache and batch don't stack. The 90% cache hit discount takes precedence over the batch discount.
High rate limits: Process hundreds of thousands of requests in a single batch with a higher rate limit compared to the real time Gemini API.
Simplified Workflow: Instead of managing a complex pipeline of individual real-time requests, you can submit a single batch job and retrieve the results once the processing is complete. The service will handle format validation, parallelize requests for concurrent processing, and automatically retry to strive for a high completion rate with 24 hours turnaround time.
Batch inference is optimized for large-scale processing tasks like:

Content Generation: Generate product descriptions, social media posts, or other creative text in bulk.
Data Annotation and Classification: Classify user reviews, categorize documents, or perform sentiment analysis on a large corpus of text.
Offline Analysis: Summarize articles, extract key information from reports, or translate documents at scale.
Gemini models that support batch inference
The following base and tuned Gemini models support batch inference:

Gemini 3.1 Pro preview
Gemini 3 Flash preview
Gemini 3 Pro preview
Gemini 3 Pro Image preview
Gemini 2.5 Pro
Gemini 2.5 Flash Image
Gemini 2.5 Flash
Gemini 2.5 Flash-Lite
Gemini 2.0 Flash
Gemini 2.0 Flash-Lite
Global endpoint model support
Batch inference supports using the global endpoint for base Gemini models. It doesn't support the global endpoint for tuned Gemini models.

The global endpoint helps improve overall availability by serving your requests from any region that's supported by the model that you're using. Note that it doesn't support data residency requirements. If you have data residency requirements, use the regional endpoints.

Quotas and limits
While batch inference is powerful, it's important to be aware of the following limitations.

Quota: There are no predefined quota limits on your usage. Instead, batch service provides access to a large, shared pool of resources, dynamically allocated based on availability of resources and real-time demand across all customers of that model. When more customers are active and saturated our capacity, your batch requests may be queued for capacity.
Queue Time: When our service experiences high traffic, your batch job will queue for capacity. The job remains in queue for up to 72 hours before it expires.
Request Limits: A single batch job may include up to 200,000 requests. If you are using Cloud Storage as input, there is also a file size limit of 1GB.
Processing Time: Batch jobs are processed asynchronously and are not designed for real-time applications. Most jobs complete within 24 hours after it starts running (not counting the queue time). After 24 hours, incomplete jobs will be cancelled, and you'll only be charged for completed requests.
Canceled jobs: You can cancel batch inference jobs anytime. When you cancel a job, any remaining work is cancelled, and any already completed work is returned. You'll only be charged for the completed work.
Unsupported features: Batch inference doesn't support explicit caching or RAG. Batch inference implicit caching isn't supported in Gemini 2.0 Flash or Gemini 2.0 Flash-Lite.
Note: Batch inference is not a Covered Service and is excluded from the Service Level Objective (SLO) of any Service Level Agreement (SLA).
Best practices
To get the most out of batch inference with Gemini, we recommend the following best practices:

Combine jobs: To maximize throughput, combine smaller jobs into one large job, within system limits. For example, submitting one batch job with 200,000 requests will give you better throughput than 1000 jobs with 200 requests each.
Monitor Job Status: You can monitor job progress using API, SDK, or UI. For more information, see monitor the job status. If a job fails, check the error messages to diagnose and troubleshoot the issue.
Optimize for Cost: Take advantage of the cost savings offered by batch processing for any tasks that don't require an immediate response.
What's next
Create a batch job with Cloud Storage
Create a batch job with BigQuery
Learn how to tune a Gemini model in Overview of model tuning for Gemini
Learn more about the Batch prediction API.


Batch inference from Cloud Storage

This page describes how to get batch inferences using Cloud Storage.

1. Prepare your inputs
Batch inference for Gemini models accept one JSON Lines (JSONL) file stored in Cloud Storage as input data. Each line in the batch input data is a request to the model, following the same format for Gemini API.

For example:



{"request":{"contents": [{"role": "user", "parts": [{"text": "What is the relation between the following video and image samples?"}, {"fileData": {"fileUri": "gs://cloud-samples-data/generative-ai/video/animals.mp4", "mimeType": "video/mp4"}}, {"fileData": {"fileUri": "gs://cloud-samples-data/generative-ai/image/cricket.jpeg", "mimeType": "image/jpeg"}}]}], "generationConfig": {"temperature": 0.9, "topP": 1, "maxOutputTokens": 256}}}
Download the sample batch request file

Once you've prepared your input data, and uploaded it to Cloud Storage. Make sure the AI Platform Service Agent has permission to the Cloud Storage file.

2. Submit a batch job
You can create a batch job by using the Google Cloud console, the REST API, or the Google Gen AI SDK.

To see an example of using batch inference, run the "Intro to Batch Predictions with the Gemini API" notebook in one of the following environments:

Open in Colab | Open in Colab Enterprise | Open in Vertex AI Workbench | View on GitHub

Console
REST
Python
In the Vertex AI section of the Google Cloud console, go to the Batch Inference page.
Go to Batch Inference

Click Create.
3. Monitor the job status and progress
After the job is submitted, you can check the status of your batch job by using the Google Cloud console, the REST API, or the Google Gen AI SDK.

Console
REST
Python
Go to the Batch Inference page.
Go to Batch Inference

Select your batch job to monitor its progress.
For descriptions of job state statuses, see JobState.

4. Retrieve batch output
When a batch inference job completes, the output is stored in the Cloud Storage bucket that you specified when you created the job. For succeeded rows, model responses are stored in the response field. Otherwise, error details are stored in the status field for further inspection.

During long-running jobs, completed inferences are continuously exported to the specified output destination. If the batch inference job is terminated, all completed rows are exported. You are only charged for completed inferences.

Caution: Soft delete is enabled on Cloud Storage buckets, which retain content in a deleted state, potentially resulting in significant storage costs. We highly recommend you Disable soft delete to prevent unexpected charges.
Output examples
Note: The following examples represent one line in the output JSONL file. They have been formatted for readability.
Successful example



{
  "status": "",
  "processed_time": "2024-11-01T18:13:16.826+00:00",
  "request": {
    "contents": [
      {
        "parts": [
          {
            "fileData": null,
            "text": "What is the relation between the following video and image samples?"
          },
          {
            "fileData": {
              "fileUri": "gs://cloud-samples-data/generative-ai/video/animals.mp4",
              "mimeType": "video/mp4"
            },
            "text": null
          },
          {
            "fileData": {
              "fileUri": "gs://cloud-samples-data/generative-ai/image/cricket.jpeg",
              "mimeType": "image/jpeg"
            },
            "text": null
          }
        ],
        "role": "user"
      }
    ]
  },
  "response": {
    "candidates": [
      {
        "avgLogprobs": -0.5782725546095107,
        "content": {
          "parts": [
            {
              "text": "This video shows a Google Photos marketing campaign where animals at the Los Angeles Zoo take self-portraits using a modified Google phone housed in a protective case. The image is unrelated."
            }
          ],
          "role": "model"
        },
        "finishReason": "STOP"
      }
    ],
    "modelVersion": "gemini-2.0-flash-001@default",
    "usageMetadata": {
      "candidatesTokenCount": 36,
      "promptTokenCount": 29180,
      "totalTokenCount": 29216
    }
  }
}
Failed example



{
  "status": "Bad Request: {\"error\": {\"code\": 400, \"message\": \"Please use a valid role: user, model.\", \"status\": \"INVALID_ARGUMENT\"}}",
  "processed_time": "2025-07-09T19:57:43.558+00:00",
  "request": {
    "contents": [
      {
        "parts": [
          {
            "text": "Explain how AI works in a few words"
          }
        ],
        "role": "tester"
      }
    ]
  },
  "response": {}
}

Batch inference for BigQuery

This page describes how to get batch inferences using BigQuery.

1. Prepare your inputs
BigQuery storage input
Your service account must have have appropriate BigQuery permissions. To grant the service account the BigQuery User role, use the gcloud iam service-accounts add-iam-policy-binding command as follows:



    gcloud projects add-iam-policy-binding PROJECT_ID \
        --member="serviceAccount:SERVICE_ACCOUNT_ID@PROJECT_ID.iam.gserviceaccount.com" \
        --role="roles/bigquery.user"
Replace the following values:

PROJECT_ID: The ID for the project that your service account was created in.
SERVICE_ACCOUNT_ID: The ID for the service account.
A request column is required, and must be valid JSON. This JSON data represents your input for the model.

The content in the request column must match the structure of a GenerateContentRequest.

Your input table can have column data types other than request. These columns can have BigQuery data types except for the following: array, struct, range, datetime, and geography. These columns are ignored for content generation but included in the output table.

Important: Don't use response or status as column names. These keywords are reserved by the system to provide information about the outcome of the batch inference job.
Example input (JSON)

        
{
  "contents": [
    {
      "role": "user",
      "parts": [
        {
          "text": "Give me a recipe for banana bread."
        }
      ]
    }
  ],
  "system_instruction": {
    "parts": [
      {
        "text": "You are a chef."
      }
    ]
  }
}
        
        
2. Submit a batch job
You can create a batch job through the Google Cloud console, the Google Gen AI SDK, or the REST API.

The job and your table must be in the same region.

To see an example of using batch inference, run the "Intro to Batch Predictions with the Gemini API" notebook in one of the following environments:

Open in Colab | Open in Colab Enterprise | Open in Vertex AI Workbench | View on GitHub

Console
REST
Python
In the Vertex AI section of the Google Cloud console, go to the Batch Inference page.
Go to Batch Inference

Click Create.
3. Monitor the job status and progress
After the job is submitted, you can check the status of your batch job using API, SDK and Google Cloud console.

Console
REST
Python
Go to the Batch Inference page.
Go to Batch Inference

Select your batch job to monitor its progress.
The status of the a given batch job can be any of the following:

JOB_STATE_PENDING: Queue for capacity. The job can be in queue state up to 72-hour before entering running state.
JOB_STATE_RUNNING: The input file was successfully validated and the batch is currently being run.
JOB_STATE_SUCCEEDED: The batch has been completed and the results are ready
JOB_STATE_FAILED: the input file has failed the validation process, or could not be completed within the 24-hour time window after entering RUNNING state.
JOB_STATE_CANCELLING: the batch is being cancelled
JOB_STATE_CANCELLED: the batch was cancelled
4. Retrieve batch output
When a batch inference task completes, the output is stored in the BigQuery table that you specified in your request.

For succeeded rows, model responses are stored in the response column. Otherwise, error details are stored in the status column for further inspection.

Output example
Successful example



{
  "candidates": [
    {
      "content": {
        "role": "model",
        "parts": [
          {
            "text": "In a medium bowl, whisk together the flour, baking soda, baking powder."
          }
        ]
      },
      "finishReason": "STOP",
      "safetyRatings": [
        {
          "category": "HARM_CATEGORY_SEXUALLY_EXPLICIT",
          "probability": "NEGLIGIBLE",
          "probabilityScore": 0.14057204,
          "severity": "HARM_SEVERITY_NEGLIGIBLE",
          "severityScore": 0.14270912
        }
      ]
    }
  ],
  "usageMetadata": {
    "promptTokenCount": 8,
    "candidatesTokenCount": 396,
    "totalTokenCount": 404
  }
}
Failed example

Request



{"contents":[{"parts":{"text":"Explain how AI works in a few words."},"role":"tester"}]}
Response



Bad Request: {"error": {"code": 400, "message": "Please use a valid role: user, model.", "status"


Resume an incomplete batch inference job

If a Generative AI on Vertex AI batch inference job fails, is canceled, or expires, you can resume it by creating a new batch job. The new job only processes the incomplete or failed requests from the previous job, merging the new results with those from the previously completed requests. For example, if the incomplete batch job was 90% complete, the new job processes the remaining 10% of the requests.

To resume a batch job, create a new batch job, supplying the Cloud Storage file or BigQuery table output as input to the new job.

Note: In rare cases where users modify the output file of the job before resuming, the system resumes from the modified output file. The system doesn't validate whether the output file has been modified.


Generative AI on Vertex AI quotas and system limits

This page provides a list of quotas by region and model, and shows you how to view and edit your quotas in the Google Cloud console.

Tuned model quotas
Tuned model inference shares the same quota as the base model. There is no separate quota for tuned model inference.

Text embedding limits
Each request can have up to 250 input texts (generating 1 embedding per input text) and 20,000 tokens per request. Only the first 2,048 tokens in each input text are used to compute the embeddings. For gemini-embedding-001, the quota is listed under the name gemini-embedding.
Embed content input tokens per minute per base model
Unlike previous embedding models which were primarily limited by RPM quotas, the quota for the Gemini Embedding model limits the number of tokens that can be sent per minute per project.

Quota	Value
Embed content input tokens per minute	5,000,000
Vertex AI Agent Engine quotas
The following quotas apply to Vertex AI Agent Engine for a given project in each region:
Description	Quota	Metric
Create, delete, or update Vertex AI Agent Engine resources per minute	10	aiplatform.googleapis.com/reasoning_engine_service_write_requests
Create, delete, or update Vertex AI Agent Engine sessions per minute	100	aiplatform.googleapis.com/session_write_requests
Query or StreamQuery Vertex AI Agent Engine per minute	90	aiplatform.googleapis.com/reasoning_engine_service_query_requests
Append event to Vertex AI Agent Engine sessions per minute	300	aiplatform.googleapis.com/session_event_append_requests
Maximum number of Vertex AI Agent Engine resources	100	aiplatform.googleapis.com/reasoning_engine_service_entities
Create, delete, or update Vertex AI Agent Engine memory resources per minute	100	aiplatform.googleapis.com/memory_bank_write_requests
Get, list, or retrieve from Vertex AI Agent Engine Memory Bank per minute	300	aiplatform.googleapis.com/memory_bank_read_requests
Sandbox environment (Code Execution) execute requests per minute	1000	aiplatform.googleapis.com/sandbox_environment_execute_requests
Sandbox environment (Code Execution) entities per region	1000	aiplatform.googleapis.com/sandbox_environment_entities
A2A Agent post requests like sendMessage and cancelTaskper minute	60	aiplatform.googleapis.com/a2a_agent_post_requests
A2A Agent get requests like getTask and getCard per minute	600	aiplatform.googleapis.com/a2a_agent_get_requests
Concurrent live bidirectional connections using the BidiStreamQuery API per minute	10	aiplatform.googleapis.com/reasoning_engine_service_concurrent_query_requests
Batch prediction
The quotas and limits for batch inference jobs are the same across all regions.
Concurrent batch inference job limits for Gemini models
There are no predefined quota limits on batch inference for Gemini models. Instead, the batch service provides access to a large, shared pool of resources, dynamically allocated based on the model's real-time availability and demand across all customers for that model. When more customers are active and saturated the model's capacity, your batch requests might be queued for capacity.
Concurrent batch inference job quotas non-Gemini models
The following table lists the quotas for the number of concurrent batch inference jobs, which don't apply to Gemini models:
Quota	Value
aiplatform.googleapis.com/textembedding_gecko_concurrent_batch_prediction_jobs	4
If the number of tasks submitted exceeds the allocated quota, the tasks are placed in a queue and processed when the quota capacity becomes available.
View and edit the quotas in the Google Cloud console
To view and edit the quotas in the Google Cloud console, do the following:
Go to the Quotas and System Limits page.
Go to Quotas and System Limits

To adjust the quota, copy and paste the property aiplatform.googleapis.com/textembedding_gecko_concurrent_batch_prediction_jobs in the Filter. Press Enter.
Click the three dots at the end of the row, and select Edit quota.
Enter a new quota value in the pane, and click Submit request.
Vertex AI RAG Engine
The VPC-SC security controls and CMEK are supported by Vertex AI RAG Engine. Data residency and AXT security controls aren't supported.

For each service to perform retrieval-augmented generation (RAG) using RAG Engine, the following quotas apply, with the quota measured as requests per minute (RPM).
Service	Quota	Metric
RAG Engine data management APIs	60 RPM	VertexRagDataService requests per minute per region
RetrievalContexts API	600 RPM	VertexRagService retrieve requests per minute per region
base_model: textembedding-gecko	1,500 RPM	Online prediction requests per base model per minute per region per base_model

An additional filter for you to specify is base_model: textembedding-gecko
The following limits apply:
Service	Limit	Metric
Concurrent ImportRagFiles requests	3 RPM	VertexRagService concurrent import requests per region
Maximum number of files per ImportRagFiles request	10,000	VertexRagService import rag files requests per region
For more rate limits and quotas, see Generative AI on Vertex AI rate limits.

Gen AI evaluation service
The Gen AI evaluation service uses Gemini 2.5 Flash as a default judge model for model-based metrics. A single evaluation request for a model-based metric might result in multiple underlying requests to the Gen AI evaluation service. Each model's consumption is calculated at the organization level, which means that any requests directed to judge model for model inference and model-based evaluation contribute to the model's consumption. Quotas for the Gen AI evaluation service and the underlying judge model are shown in the following table:
Request quota	Default quota
Gen AI evaluation service requests per minute	1,000 requests per project per region
Gemini throughput	Depends on model and consumption option
Concurrent evaluation runs	20 concurrent evaluation runs per project per region
If you receive an error related to quotas while using the Gen AI evaluation service, you might need to file a quota increase request. See View and manage quotas for more information.

Limit	Value
Gen AI evaluation service request timeout	60 seconds
When you use the Gen AI evaluation service for the first time in a new project, you might experience an initial setup delay up to two minutes. If your first request fails, wait a few minutes and then retry. Subsequent evaluation requests typically complete within 60 seconds.

The maximum input and output tokens for model-based metrics depend on the model used as the judge model. See Google models for a list of models.

Vertex AI Pipelines quotas
Each tuning job uses Vertex AI Pipelines. For more information, see Vertex AI Pipelines quotas and limits.

What's next
Overview
Standard PayGo
Learn about Standard PayGo, a Vertex AI consumption option lets you pay only for the resources that you consume, without requiring upfront financial commitments.

Resource
Vertex AI quotas and system limits
Quotas and system limits related to the Vertex AI platform, excluding product-specific quotas and system limits.

Overview
Google Cloud quotas
Learn about how Google Cloud restricts how much of a resource your Google Cloud project can use, and how quotas apply to a range of resource types, including hardware, software, and network components.

Was this helpful?

---

## Tích hợp Batch Vertex AI vào Legal Graph Workflow

### Cấu hình hiện tại

| Cấu hình | Giá trị |
|---|---|
| GCP Project ID | `gen-lang-client-0625610680` |
| GCP Location | `global` |
| GCS Bucket | `legal-batch` |
| Auth | Application Default Credentials (ADC) |
| Model | `gemini-2.5-flash` |

### Giới hạn Batch Job (Vertex AI)

| Giới hạn | Giá trị |
|---|---|
| Requests tối đa / job | 200,000 |
| Kích thước file GCS input tối đa | 1 GB |
| Thời gian xử lý tối đa | 24 giờ (sau khi bắt đầu chạy) |
| Thời gian chờ queue tối đa | 72 giờ |
| Quota | Không có giới hạn cố định (shared pool) |
| Batch discount | 50% so với real-time |
| Implicit caching discount | 90% (ưu tiên hơn batch discount) |

### Giá Batch API (gemini-2.5-flash)

| Loại | Giá chuẩn (per 1M tokens) | Giá Batch (per 1M tokens) |
|---|---|---|
| Input | $0.15 | $0.075 |
| Output (non-thinking) | $0.60 | $0.30 |
| Cached input (implicit) | $0.01875 | $0.01875 |

### Cấu trúc output JSONL

Mỗi dòng trong file output JSONL có cấu trúc:

```json
{
  "status": "",
  "processed_time": "2026-02-24T13:44:41.581076+00:00",
  "request": {
    "contents": [{"role": "user", "parts": [{"text": "..."}]}]
  },
  "response": {
    "candidates": [
      {
        "content": {"role": "model", "parts": [{"text": "..."}]},
        "finishReason": "STOP"
      }
    ],
    "usageMetadata": {
      "promptTokenCount": 8,
      "candidatesTokenCount": 7,
      "thoughtsTokenCount": 29,
      "totalTokenCount": 44,
      "trafficType": "ON_DEMAND"
    }
  }
}
```

### Các trường token trong `usageMetadata`

| Trường | Nghĩa |
|---|---|
| `promptTokenCount` | Input tokens (prompt) |
| `candidatesTokenCount` | Output tokens (response) |
| `thoughtsTokenCount` | Thinking tokens (nội bộ model, không tính phí) |
| `totalTokenCount` | Tổng tokens (input + output + thoughts) |
| `trafficType` | Loại traffic: `ON_DEMAND` |

### Cách chạy

```bash
# Batch mode (50% cheaper)
python run_pipeline.py extract --mode batch

# Standard mode (real-time)
python run_pipeline.py extract --mode standard

# Giới hạn số documents
python run_pipeline.py extract --mode batch --limit 5
```

### Flow xử lý Batch

```
run_pipeline.py extract --mode batch
  └── phase2_extract.py → EntityExtractor.extract_document_batch()
        ├── prepare_batch_requests() → List[BatchRequest]
        └── BatchProcessor.process_batch_with_splitting()
              ├── Upload JSONL → gs://legal-batch/batch-input/
              ├── client.batches.create(model, src, dest)
              ├── Poll job status (30s interval)
              ├── Download results từ GCS
              ├── Parse usageMetadata → token summary
              └── Return BatchJobResult (with token tracking)
```

### Token tracking trong output

Kết quả extraction sẽ bao gồm:

```json
{
  "tokens": {
    "input": 15000,
    "output": 3500,
    "thoughts": 1200,
    "total": 19700
  },
  "cost_usd": "$0.0022"
}
```

### Files liên quan

| File | Vai trò |
|---|---|
| `core/batch_processor.py` | BatchProcessor, StandardProcessor — tạo/quản lý batch jobs |
| `core/gcs_helper.py` | Upload/download JSONL qua GCS |
| `pipeline/phase2_extract.py` | Điều phối extraction, aggregate token results |
| `config/pipeline_config.py` | BatchConfig (limits), VertexAIConfig, PipelineConfig |
| `core/cost_calculator.py` | Tính chi phí dựa trên actual token usage |