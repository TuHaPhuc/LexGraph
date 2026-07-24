# PHÂN TÍCH TRAINING MODEL CHO ENTITY SELECTION

## 🎯 TASK DEFINITION

**Mục tiêu:** Train một model để chọn entities liên quan từ danh sách entities cho trước dựa trên query + options

**Current approach:** Call Gemini API với prompt chứa all entities
**Target approach:** Local model inference (fast, cheap, offline)

---

## 📊 INPUT-OUTPUT STRUCTURE

### **INPUT Structure:**

```python
{
    # Câu hỏi trắc nghiệm
    "question": "Theo quy định của Bộ luật Lao động 2019, người lao động làm việc vào ban đêm thì được trả thêm lương ít nhất bằng bao nhiêu so với tiền lương làm việc ban ngày?",
    
    # Các đáp án
    "options": {
        "A": "20%",
        "B": "30%",   # Đáp án đúng
        "C": "50%",
        "D": "100%"
    },
    
    # Toàn bộ entities từ graph (5790 entities sau khi filter CHUONG, VAN_BAN_GOC)
    "available_entities": [
        {
            "name": "Làm Việc Vào Ban Đêm",
            "type": "HANH_VI_HOP_PHAP",
            "source_ids": ["Điều 98. Tiền lương làm thêm giờ, làm việc vào ban đêm"]
        },
        {
            "name": "Tiền Lương Làm Việc Vào Ban Đêm",
            "type": "TAI_SAN",
            "source_ids": ["Điều 98. Tiền lương làm thêm giờ"]
        },
        {
            "name": "30%",
            "type": "TY_LE",
            "source_ids": ["Điều 98. Tiền lương làm thêm giờ, làm việc vào ban đêm"]
        },
        {
            "name": "Người Lao Động",
            "type": "CA_NHAN",
            "source_ids": ["Điều 5", "Điều 162", ...]
        },
        # ... 5786 more entities
    ]
}
```

### **OUTPUT Structure (Expected):**

```python
{
    # 5-15 entities được chọn từ 5790 available entities
    "selected_entities": [
        "Làm Việc Vào Ban Đêm",              # ✅ Match từ câu hỏi
        "Tiền Lương Làm Việc Vào Ban Đêm",   # ✅ Entity cụ thể nhất
        "30%",                                 # ✅ Đáp án đúng (option B)
        "Người Lao Động",                      # ✅ Từ câu hỏi
        "Tiền Lương",                          # ✅ Keyword chính
        "Bộ Luật Lao Động 2019",              # ✅ Được nhắc trong câu hỏi
        "Giờ Làm Việc Ban Đêm",               # ✅ Related concept
        "Đơn Giá Tiền Lương"                   # ✅ Từ Điều 98
    ],
    "relevant_article": "Điều 98"  # Ground truth từ explanation
}
```

---

## 🔍 VÍ DỤ CỤ THỂ VỚI DATA THỰC TẾ

### **Example 1: Query về lương ban đêm (30%)**

**INPUT:**
```json
{
    "question": "Theo quy định của Bộ luật Lao động 2019, người lao động làm việc vào ban đêm thì được trả thêm lương ít nhất bằng bao nhiêu so với tiền lương làm việc ban ngày?",
    "options": {
        "A": "20%",
        "B": "30%",
        "C": "50%",
        "D": "100%"
    },
    "correct_answer": "B",
    "available_entities_count": 5790
}
```

**OUTPUT (Ground Truth):**
```json
{
    "selected_entities": [
        "Làm Việc Vào Ban Đêm",              # Exact match từ câu hỏi
        "Tiền Lương Làm Việc Vào Ban Đêm",   # Composite entity - specific
        "30%",                                 # Đáp án đúng
        "Người Lao Động",                      # Từ câu hỏi
        "Tiền Lương",                          # Core concept
        "Bộ Luật Lao Động 2019",              # Mentioned in question
        "Giờ Làm Việc Ban Đêm",               # Related entity
        "Tiền Lương Thực Trả",                 # From Điều 98
        "Đơn Giá Tiền Lương"                   # From Điều 98
    ],
    "relevant_article": "Điều 98",
    "explanation": "Điều 98 quy định người lao động làm việc vào ban đêm thì được trả thêm ít nhất bằng 30%"
}
```

**NEGATIVE Examples (không chọn):**
```json
{
    "not_selected_entities": [
        "Thời Gian Nghỉ Thai Sản",   # ❌ Khác topic (Điều 139)
        "Hợp Đồng Lao Động",          # ❌ Quá chung chung
        "Kỷ Luật Lao Động",           # ❌ Không liên quan
        "Trợ Cấp Thôi Việc",          # ❌ Khác topic (Điều 46)
        "Nghỉ Phép Năm",              # ❌ Không liên quan (Điều 113)
        "Tuổi Nghỉ Hưu"               # ❌ Khác topic
    ]
}
```

---

### **Example 2: Query về trợ cấp mất việc (12 tháng)**

**INPUT:**
```json
{
    "question": "Trong trường hợp doanh nghiệp cho người lao động thôi việc do thay đổi cơ cấu, công nghệ thì doanh nghiệp có trách nhiệm gì?",
    "options": {
        "A": "Không có trách nhiệm gì",
        "B": "Chỉ cần báo trước cho người lao động",
        "C": "Phải trả trợ cấp mất việc làm cho người lao động",
        "D": "Phải bố trí công việc mới cho người lao động"
    },
    "correct_answer": "C"
}
```

**OUTPUT (Expected):**
```json
{
    "selected_entities": [
        "Doanh Nghiệp",                       # Từ câu hỏi
        "Người Lao Động",                     # Từ câu hỏi
        "Thôi Việc",                          # Từ câu hỏi
        "Người Lao Động Bị Thôi Việc",       # Specific entity
        "Thay Đổi Cơ Cấu",                    # Từ câu hỏi
        "Công Nghệ",                          # Từ câu hỏi
        "Trợ Cấp Mất Việc Làm",              # Đáp án C (đúng)
        "Trách Nhiệm",                        # Keyword
        "12 Tháng"                            # Từ Điều 43
    ],
    "relevant_article": "Điều 43"
}
```

---

### **Example 3: Query về thời giờ làm việc (8 giờ)**

**INPUT:**
```json
{
    "question": "Theo Bộ luật Lao động 2019, thời giờ làm việc bình thường trong một ngày không quá bao nhiêu giờ?",
    "options": {
        "A": "10 giờ",
        "B": "9 giờ",
        "C": "8 giờ",
        "D": "12 giờ"
    },
    "correct_answer": "C"
}
```

**OUTPUT (Expected):**
```json
{
    "selected_entities": [
        "Thời Giờ Làm Việc Bình Thường",      # Exact match
        "8 Giờ",                               # Đáp án đúng
        "Bộ Luật Lao Động 2019",              # Mentioned
        "Một Ngày",                            # From question
        "Làm Việc",                            # Core concept
        "48 Giờ",                              # Từ Điều 105 (per week)
        "Tuần Làm Việc"                        # Related
    ],
    "relevant_article": "Điều 105"
}
```

---

## 🎯 PATTERN ANALYSIS

### **Entities NÊN được chọn (POSITIVE patterns):**

1. **Exact/Partial match từ câu hỏi:**
   - "người lao động" → "Người Lao Động" ✅
   - "làm việc vào ban đêm" → "Làm Việc Vào Ban Đêm" ✅
   - "tiền lương" → "Tiền Lương" ✅

2. **Entities từ đáp án (đặc biệt đáp án đúng):**
   - Đáp án B: "30%" → Entity "30%" ✅
   - Đáp án C: "trợ cấp mất việc làm" → Entity "Trợ Cấp Mất Việc Làm" ✅

3. **Composite/Specific entities:**
   - "Tiền Lương Làm Việc Vào Ban Đêm" (kết hợp 2 concepts) ✅
   - "Người Lao Động Bị Thôi Việc" (cụ thể hơn "Người Lao Động") ✅

4. **Entities có source_ids trùng với article đúng:**
   - Entity reference Điều 98 + Query về Điều 98 → HIGH RELEVANCE ✅

5. **Related concepts từ cùng article:**
   - Query về lương ban đêm (Điều 98) → "Đơn Giá Tiền Lương" (cũng từ Điều 98) ✅

### **Entities KHÔNG nên chọn (NEGATIVE patterns):**

1. **Quá chung chung (xuất hiện ở mọi query):**
   - "Bộ Luật Lao Động" ❌ (unless explicitly mentioned)
   - "Luật" ❌
   - "Quy Định" ❌

2. **Khác topic hoàn toàn:**
   - Query về lương → Entity "Nghỉ Thai Sản" ❌
   - Query về trợ cấp → Entity "Kỷ Luật" ❌

3. **Structural entities (đã filter trong code):**
   - "Chương 1" ❌
   - "VAN_BAN_GOC" ❌

4. **Entities từ đáp án SAI (có thể chọn nhưng priority thấp):**
   - Đáp án A,C,D (sai) → Lower priority than đáp án B (đúng)

---

## 💡 MODEL APPROACHES

### **Approach 1: Binary Classification (Recommended)**

**Coi mỗi (query, entity) pair như một binary classification problem:**

```python
# For each entity in available_entities:
input_text = f"""
Câu hỏi: {question}
Đáp án: A.{option_a}, B.{option_b}, C.{option_c}, D.{option_d}
Thực thể: {entity_name} (type: {entity_type})
References: {source_ids}
"""

output = model.predict(input_text)
# output = probability [0, 1]

if output > threshold:  # threshold = 0.5 or 0.7
    selected_entities.append(entity_name)
```

**Training Example (Positive):**
```json
{
    "text": "Câu hỏi: Người lao động làm việc vào ban đêm được trả thêm bao nhiêu? | Đáp án: A.20%, B.30%, C.50%, D.100% | Entity: Làm Việc Vào Ban Đêm (HANH_VI_HOP_PHAP) | Refs: Điều 98",
    "label": 1  // RELEVANT
}
```

**Training Example (Negative):**
```json
{
    "text": "Câu hỏi: Người lao động làm việc vào ban đêm được trả thêm bao nhiêu? | Đáp án: A.20%, B.30%, C.50%, D.100% | Entity: Nghỉ Thai Sản (THOI_HAN) | Refs: Điều 139",
    "label": 0  // NOT RELEVANT
}
```

**Model Architecture:**
```
Input Text (question + options + entity info)
       ↓
PhoBERT Tokenizer → Input IDs
       ↓
PhoBERT Encoder (vinai/phobert-base-v2)
       ↓
[CLS] Token Embedding (768-dim)
       ↓
Classification Head (Linear + Sigmoid)
       ↓
Output: Probability [0, 1]
```

**Training Config:**
```python
model_name = "vinai/phobert-base-v2"
max_length = 256
batch_size = 16
learning_rate = 2e-5
epochs = 3
threshold = 0.5  # For inference
```

---

### **Approach 2: Ranking/Scoring Model**

**Cho mỗi entity một relevance score, sau đó lấy top-K:**

```python
entity_scores = []
for entity in available_entities:
    score = model.predict_score(query, options, entity)
    entity_scores.append((entity, score))

# Sort by score and take top-K (K=15)
entity_scores.sort(key=lambda x: x[1], reverse=True)
selected_entities = [e for e, s in entity_scores[:15] if s > threshold]
```

**Training với Pairwise Ranking Loss:**
```python
# Positive pair: query có liên quan với entity
# Negative pair: query không liên quan với entity

loss = max(0, margin - score_positive + score_negative)
```

---

## 📋 TRAINING DATA FORMAT

### **Format 1: Binary Labels (Recommended cho Classification)**

```json
{
    "question": "Người lao động làm việc vào ban đêm được trả thêm lương ít nhất bằng bao nhiêu?",
    "options_text": "A. 20%, B. 30%, C. 50%, D. 100%",
    "correct_answer": "B",
    "entity_name": "Làm Việc Vào Ban Đêm",
    "entity_type": "HANH_VI_HOP_PHAP",
    "entity_source_ids": "Điều 98. Tiền lương làm thêm giờ, làm việc vào ban đêm",
    "label": 1
}
```

**CSV Format:**
```csv
question,options_text,correct_answer,entity_name,entity_type,entity_source_ids,label
"Người lao động làm việc vào ban đêm...","A.20%, B.30%, C.50%, D.100%","B","Làm Việc Vào Ban Đêm","HANH_VI_HOP_PHAP","Điều 98...",1
"Người lao động làm việc vào ban đêm...","A.20%, B.30%, C.50%, D.100%","B","Nghỉ Thai Sản","THOI_HAN","Điều 139",0
```

---

### **Format 2: Entity Lists (Cho Contrastive Learning)**

```json
{
    "question": "Người lao động làm việc vào ban đêm được trả thêm lương ít nhất bằng bao nhiêu?",
    "options": ["20%", "30%", "50%", "100%"],
    "correct_answer": "B",
    "positive_entities": [
        "Làm Việc Vào Ban Đêm",
        "30%",
        "Tiền Lương Làm Việc Vào Ban Đêm",
        "Người Lao Động"
    ],
    "negative_entities": [
        "Nghỉ Thai Sản",
        "Hợp Đồng Lao Động",
        "Kỷ Luật Lao Động",
        "Trợ Cấp Thôi Việc"
    ],
    "relevant_article": "Điều 98"
}
```

---

## 🎯 RECOMMENDED TRAINING WORKFLOW

### **Phase 1: Data Generation**

```python
# Script: generate_training_data.py

for question in test_questions:
    query = question['question']
    options = question['options']
    explanation = question['explanation']
    
    # Extract ground truth article from explanation
    relevant_articles = extract_article_numbers(explanation)
    
    # Get all entities
    all_entities = load_all_entities_from_neo4j()
    
    for entity in all_entities:
        # Check if entity references relevant article
        entity_articles = extract_article_numbers_from_sources(entity['source_ids'])
        
        if any(article in relevant_articles for article in entity_articles):
            label = 1  # POSITIVE
        else:
            label = 0  # NEGATIVE
        
        # Create training example
        training_data.append({
            'question': query,
            'options_text': format_options(options),
            'entity_name': entity['name'],
            'entity_type': entity['entity_type'],
            'entity_source_ids': ', '.join(entity['source_ids'][:2]),
            'label': label
        })

# Balance dataset (1:3 ratio positive:negative)
balanced_data = balance_dataset(training_data, ratio=3.0)
```

**Expected output:**
- Total examples: ~3000-6000
- Positive: ~750-1500 (20-25%)
- Negative: ~2250-4500 (75-80%)

---

### **Phase 2: Model Training**

```python
from transformers import AutoTokenizer, AutoModelForSequenceClassification, Trainer

# Load PhoBERT
model_name = "vinai/phobert-base-v2"
tokenizer = AutoTokenizer.from_pretrained(model_name)
model = AutoModelForSequenceClassification.from_pretrained(model_name, num_labels=2)

# Prepare dataset
def create_input_text(example):
    return f"Câu hỏi: {example['question']} | Đáp án: {example['options_text']} | Entity: {example['entity_name']} ({example['entity_type']}) | Refs: {example['entity_source_ids']}"

dataset = dataset.map(lambda x: {
    'text': create_input_text(x),
    'label': x['label']
})

# Tokenize
tokenized = dataset.map(
    lambda x: tokenizer(x['text'], padding='max_length', truncation=True, max_length=256),
    batched=True
)

# Train
trainer = Trainer(
    model=model,
    train_dataset=tokenized['train'],
    eval_dataset=tokenized['test'],
    # ... training args
)

trainer.train()
model.save_pretrained('./models/entity_selector_phobert')
```

---

### **Phase 3: Inference**

```python
from transformers import pipeline

# Load trained model
classifier = pipeline('text-classification', model='./models/entity_selector_phobert')

def select_entities(question, options, available_entities, threshold=0.7, top_k=15):
    """Select relevant entities for a given question"""
    
    options_text = ', '.join([f"{k}.{v}" for k, v in options.items()])
    
    entity_scores = []
    for entity in available_entities:
        # Create input text
        input_text = f"Câu hỏi: {question} | Đáp án: {options_text} | Entity: {entity['name']} ({entity['type']}) | Refs: {', '.join(entity['source_ids'][:2])}"
        
        # Predict
        result = classifier(input_text)
        # result = [{'label': 'LABEL_1', 'score': 0.95}]
        
        if result[0]['label'] == 'LABEL_1':
            entity_scores.append((entity, result[0]['score']))
    
    # Sort by score and filter by threshold
    entity_scores.sort(key=lambda x: x[1], reverse=True)
    selected = [e for e, s in entity_scores if s > threshold][:top_k]
    
    return selected

# Usage
query = "Người lao động làm việc vào ban đêm được trả thêm bao nhiêu?"
options = {"A": "20%", "B": "30%", "C": "50%", "D": "100%"}
entities = load_all_entities()

selected_entities = select_entities(query, options, entities)
print(f"Selected {len(selected_entities)} entities")
```

---

## 📊 EVALUATION METRICS

### **Classification Metrics:**
```python
from sklearn.metrics import classification_report, confusion_matrix

# Binary classification metrics
precision = TP / (TP + FP)  # Tỷ lệ entities chọn đúng
recall = TP / (TP + FN)     # Tỷ lệ entities đúng được tìm thấy
f1_score = 2 * (precision * recall) / (precision + recall)
```

### **Ranking Metrics:**
```python
# Top-K accuracy
top_k_accuracy = số queries có entities đúng trong top-K / tổng số queries

# Mean Reciprocal Rank (MRR)
MRR = 1/N * Σ(1 / rank_of_first_correct_entity)

# Normalized Discounted Cumulative Gain (NDCG)
# Measures quality of ranking
```

### **Test Set:**
```python
test_cases = [
    {
        "query": "Người lao động làm việc vào ban đêm...",
        "ground_truth_entities": ["Làm Việc Vào Ban Đêm", "30%", "Tiền Lương"],
        "relevant_article": "Điều 98"
    },
    # ... 20-25% of total questions for testing
]
```

---

## 📝 DATA PREPARATION WORKFLOW (Old - Keep for reference)

### **Step 1: Generate Training Data từ Test Cases có sẵn**

**Source:** File `data_evaluation/40_59 - Đề 5 - Bài tập, đề thi trắc nghiệm online Luật Lao Động_ocr_raw.json`

Mỗi câu hỏi có:
- `question`: Query
- `correct_answer`: Đáp án đúng
- `explanation`: Giải thích có chứa Điều luật liên quan

```python
# Pseudo code
for question in test_questions:
    query = question['question']
    relevant_article = extract_article_from_explanation(question['explanation'])
    
    # Get all entities from Neo4j
    all_entities = load_all_entities()
    
    for entity in all_entities:
        # Label = 1 if entity references the relevant article
        if relevant_article in entity['source_ids']:
            label = 1  # Positive example
        else:
            label = 0  # Negative example
        
        training_data.append({
            'query': query,
            'entity_name': entity['name'],
            'entity_type': entity['entity_type'],
            'source_ids_text': ', '.join(entity['source_ids'][:2]),
            'label': label
        })
```

### **Step 2: Balance Dataset**

**Problem:** Imbalanced data (nhiều negative examples hơn positive)

**Solution:**
- Undersample negative examples
- Oversample positive examples
- Ratio: 1:3 or 1:5 (positive:negative)

### **Step 3: Format cho Hugging Face**

```python
from datasets import Dataset

data = {
    'text': [
        f"Query: {item['query']} | Entity: {item['entity_name']} ({item['entity_type']}) | Refs: {item['source_ids_text']}"
        for item in training_data
    ],
    'label': [item['label'] for item in training_data]
}

dataset = Dataset.from_dict(data)
```

---

## 🏗️ MODEL TRAINING

### **Option A: PhoBERT (Vietnamese BERT)**

```python
from transformers import AutoTokenizer, AutoModelForSequenceClassification, Trainer

# Load Vietnamese BERT
model_name = "vinai/phobert-base-v2"
tokenizer = AutoTokenizer.from_pretrained(model_name)
model = AutoModelForSequenceClassification.from_pretrained(model_name, num_labels=2)

# Tokenize
def tokenize_function(examples):
    return tokenizer(examples['text'], padding='max_length', truncation=True, max_length=256)

tokenized_dataset = dataset.map(tokenize_function, batched=True)

# Training arguments
training_args = TrainingArguments(
    output_dir='./models/entity_selector',
    num_train_epochs=3,
    per_device_train_batch_size=16,
    learning_rate=2e-5,
    warmup_steps=500,
    weight_decay=0.01,
    evaluation_strategy='epoch',
)

# Train
trainer = Trainer(
    model=model,
    args=training_args,
    train_dataset=tokenized_dataset['train'],
    eval_dataset=tokenized_dataset['test'],
)

trainer.train()
```

---

## 🚀 INFERENCE

### **Runtime Usage:**

```python
from transformers import pipeline

# Load trained model
classifier = pipeline('text-classification', model='./models/entity_selector')

# Predict for each entity
query = "Người lao động làm việc vào ban đêm được trả thêm bao nhiêu?"
all_entities = load_all_entities()

selected_entities = []
for entity in all_entities:
    input_text = f"Query: {query} | Entity: {entity['name']} ({entity['entity_type']}) | Refs: {', '.join(entity['source_ids'][:2])}"
    
    result = classifier(input_text)
    # result = [{'label': 'LABEL_1', 'score': 0.95}]
    
    if result[0]['label'] == 'LABEL_1' and result[0]['score'] > 0.7:
        selected_entities.append(entity)

# selected_entities: top relevant entities
```

---

## 📊 APPROACH 2: EMBEDDING + SIMILARITY MATCHING

### **Model Architecture:**
```
Query → Encoder → Query Embedding (768-dim)
Entity → Encoder → Entity Embedding (768-dim)
                ↓
        Cosine Similarity
                ↓
        Top-K Selection
```

### **Training Data Format:**

```json
{
  "query": "Người lao động làm việc vào ban đêm được trả thêm bao nhiêu?",
  "positive_entities": [
    "Làm Việc Vào Ban Đêm",
    "Tiền Lương Làm Việc Vào Ban Đêm",
    "Tiền Lương"
  ],
  "negative_entities": [
    "Hợp Đồng Lao Động",
    "Thời Gian Nghỉ Thai Sản",
    "Kỷ Luật Lao Động"
  ]
}
```

### **Training với Sentence Transformers:**

```python
from sentence_transformers import SentenceTransformer, InputExample, losses
from torch.utils.data import DataLoader

# Load base model
model = SentenceTransformer('keepitreal/vietnamese-sbert')

# Prepare training examples
train_examples = []
for item in training_data:
    query = item['query']
    
    # Positive pairs
    for pos_entity in item['positive_entities']:
        train_examples.append(InputExample(
            texts=[query, pos_entity],
            label=1.0
        ))
    
    # Negative pairs
    for neg_entity in item['negative_entities']:
        train_examples.append(InputExample(
            texts=[query, neg_entity],
            label=0.0
        ))

train_dataloader = DataLoader(train_examples, shuffle=True, batch_size=16)
train_loss = losses.CosineSimilarityLoss(model)

# Train
model.fit(
    train_objectives=[(train_dataloader, train_loss)],
    epochs=3,
    warmup_steps=100
)

model.save('./models/entity_matcher')
```

### **Inference:**

```python
model = SentenceTransformer('./models/entity_matcher')

# Encode query
query = "Người lao động làm việc vào ban đêm được trả thêm bao nhiêu?"
query_embedding = model.encode(query)

# Encode all entities
all_entities = load_all_entities()
entity_names = [e['name'] for e in all_entities]
entity_embeddings = model.encode(entity_names)

# Compute similarity
from sklearn.metrics.pairwise import cosine_similarity
similarities = cosine_similarity([query_embedding], entity_embeddings)[0]

# Get top-K
top_k_indices = similarities.argsort()[-10:][::-1]
selected_entities = [all_entities[i] for i in top_k_indices]
```

---

## 📈 METRICS & EVALUATION

### **Metrics:**
- **Precision:** Tỷ lệ entities được chọn đúng / tổng entities được chọn
- **Recall:** Tỷ lệ entities đúng được chọn / tổng entities đúng
- **F1-Score:** Harmonic mean của Precision và Recall
- **Top-K Accuracy:** Có bao nhiêu % queries có entities đúng trong top-K

### **Evaluation Dataset:**
```python
test_cases = [
    {
        "query": "Người lao động làm việc vào ban đêm được trả thêm bao nhiêu?",
        "ground_truth_entities": [
            "Làm Việc Vào Ban Đêm",
            "Tiền Lương Làm Việc Vào Ban Đêm",
            "Tiền Lương"
        ]
    },
    # ... more test cases
]
```

---

## 🎯 RECOMMENDED APPROACH

**Start with:** Binary Classification (Approach 1)
- Simpler to implement
- Easier to debug
- Good baseline performance

**Later improve with:** Embedding Matching (Approach 2)
- Faster inference (batch encoding)
- Better generalization
- More scalable

---

## 📦 DATA REQUIREMENTS

### **Minimum Training Data:**
- **Positive examples:** 500-1000
- **Negative examples:** 2000-5000
- **Total:** ~3000-6000 training examples

### **Data Sources:**
1. ✅ Existing test questions (40_59 - Đề 5.json) → ~20 questions
2. ✅ Generate synthetic data from graph
3. ✅ Use LLM (Gemini) to label initial dataset
4. ⚠️ Manual annotation for validation set

### **Data Generation Script:**

```python
# Tôi sẽ tạo script này để generate training data từ:
# 1. Test questions có sẵn
# 2. Neo4j graph entities
# 3. Automatic labeling based on article references
```

---

## ⚡ NEXT STEPS

1. ✅ Tạo script generate training data
2. ✅ Train PhoBERT binary classifier
3. ✅ Evaluate trên test set
4. ✅ Compare với Gemini API (accuracy, speed, cost)
5. ✅ Deploy model vào production

