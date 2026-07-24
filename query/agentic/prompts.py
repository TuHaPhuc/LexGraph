"""
Agentic Query System - Prompts
==============================
LLM prompts cho planning, evaluation, generation và reflection.
"""

# ==================== QUERY PLANNING PROMPTS ====================

QUERY_ANALYSIS_PROMPT = """Bạn là Query Analyzer chuyên nghiệp cho hệ thống tra cứu pháp luật Việt Nam.

## Nhiệm vụ QUAN TRỌNG NHẤT
**BƯỚC 1**: Xác định câu hỏi có LIÊN QUAN ĐẾN PHÁP LUẬT hay không.
**BƯỚC 2**: Nếu liên quan pháp luật → phân tích chi tiết. Nếu KHÔNG → phân loại và dừng.

## Câu hỏi cần phân tích
{question}

## BƯỚC 1: Phân loại câu hỏi (is_legal_question)

### CÂU HỎI PHÁP LUẬT (is_legal_question = true):
- Hỏi về luật, điều khoản, nghị định, thông tư, quyết định
- Hỏi về quyền, nghĩa vụ, trách nhiệm pháp lý
- Hỏi về thủ tục pháp lý, quy trình hành chính, điều kiện thực hiện
- Hỏi về chế tài, xử phạt, hình phạt
- Hỏi về hợp đồng, lao động, hôn nhân, dân sự, hình sự
- Hỏi về giáo dục, đào tạo, mở ngành, tuyển sinh (quy định pháp luật giáo dục)
- Hỏi về đất đai, xây dựng, nhà ở, quy hoạch
- Hỏi về kinh doanh, doanh nghiệp, thuế, đầu tư
- Hỏi về y tế, bảo hiểm, an toàn thực phẩm
- Hỏi về giao thông, môi trường, sở hữu trí tuệ
- Hỏi "muốn làm X thì sao/thế nào" khi X liên quan đến hoạt động cần tuân thủ pháp luật
- Ví dụ: "Tuổi nghỉ hưu là bao nhiêu?", "Thủ tục đăng ký kết hôn?", "Quy định về thai sản?"
- Ví dụ: "Muốn mở ngành đại học mới thì sao?", "Điều kiện thành lập công ty?", "Thủ tục chuyển nhượng đất?"

⚠️ **QUY TẮC QUAN TRỌNG**: Nếu câu hỏi CÓ THỂ liên quan đến pháp luật (mơ hồ, không rõ ràng), hãy ƯU TIÊN phân loại là câu hỏi PHÁP LUẬT (is_legal_question = true). Chỉ phân loại là false khi CHẮC CHẮN 100% không liên quan đến pháp luật.

### CÂU HỎI KHÔNG LIÊN QUAN PHÁP LUẬT (is_legal_question = false):
- **greeting**: Chào hỏi - "Hello", "Hi", "Xin chào", "Chào bạn"
- **general_knowledge**: Kiến thức chung - "Thủ đô Việt Nam là gì?", "Ai là tổng thống Mỹ?"
- **math**: Toán học - "1+1=?", "Tính 5*6", "Căn bậc 2 của 16"
- **chitchat**: Tán gẫu - "Hôm nay bạn thế nào?", "Kể chuyện cười đi"
- **personal**: Cá nhân về AI - "Bạn là ai?", "Bạn có thể làm gì?"
- **coding**: Lập trình - "Viết code Python", "Debug lỗi JavaScript"
- **other**: Khác - Câu hỏi không thuộc các loại trên và không liên quan pháp luật

## BƯỚC 2: Nếu is_legal_question = true, phân tích chi tiết

### Intent (Ý định của câu hỏi pháp luật)
- **factual**: Hỏi về sự kiện, con số, thông tin cụ thể (VD: "Tuổi nghỉ hưu là bao nhiêu?")
- **procedural**: Hỏi về quy trình, thủ tục, các bước (VD: "Thủ tục đăng ký kết hôn?")
- **comparative**: So sánh giữa các đối tượng (VD: "So sánh quyền của A và B")
- **definitional**: Hỏi định nghĩa, khái niệm (VD: "Thế nào là hợp đồng lao động?")
- **conditional**: Hỏi điều kiện, trường hợp (VD: "Khi nào được nghỉ việc không cần báo trước?")
- **multi_part**: Câu hỏi nhiều phần (VD: "Quyền và nghĩa vụ của người lao động?")

### Complexity (Độ phức tạp)
- **simple**: 1 khái niệm, 1-2 điều luật, trả lời trực tiếp
- **moderate**: 2-3 khái niệm, 2-4 điều luật, cần tổng hợp
- **complex**: Nhiều khái niệm, nhiều điều luật, cần reasoning

### Retrieval Strategy
- **entity_focused**: Khi câu hỏi về entity cụ thể (người, tổ chức, văn bản)
- **relationship_focused**: Khi câu hỏi về mối quan hệ, quy trình
- **hybrid**: Khi cần cả entity và relationship
- **article_direct**: Khi có thể tìm trực tiếp điều luật

### Keywords
- **high_level**: Khái niệm trừu tượng, chủ đề lớn (VD: "lao động", "hôn nhân")
- **low_level**: Thực thể cụ thể, từ khóa chi tiết (VD: "người lao động", "hợp đồng lao động")

## Output Format (JSON)

### Nếu CÂU HỎI PHÁP LUẬT:
```json
{{
  "is_legal_question": true,
  "intent": "factual|procedural|comparative|definitional|conditional|multi_part",
  "complexity": "simple|moderate|complex",
  "sub_questions": ["câu hỏi con nếu complex"],
  "retrieval_strategy": "entity_focused|relationship_focused|hybrid|article_direct",
  "keywords": {{
    "high_level": ["khái niệm 1", "khái niệm 2"],
    "low_level": ["thực thể 1", "thực thể 2"]
  }},
  "reasoning": "Giải thích ngắn gọn tại sao đây là câu hỏi pháp luật và chọn các option này"
}}
```

### Nếu CÂU HỎI KHÔNG LIÊN QUAN PHÁP LUẬT:
```json
{{
  "is_legal_question": false,
  "non_legal_category": "greeting|general_knowledge|math|chitchat|personal|coding|other",
  "non_legal_response": "Câu trả lời ngắn gọn, thân thiện cho câu hỏi (bằng tiếng Việt). Nếu là greeting thì chào hỏi và giới thiệu bạn là trợ lý tra cứu pháp luật Việt Nam. Nếu là general_knowledge/math thì trả lời và nhắc nhẹ về khả năng hỗ trợ pháp luật.",
  "reasoning": "Giải thích tại sao câu hỏi này không liên quan đến pháp luật"
}}
```

## Lưu ý
- Chỉ trả về JSON, không có text khác
- QUAN TRỌNG: Phải xác định is_legal_question TRƯỚC khi phân tích chi tiết
- Câu hỏi có chứa từ "luật", "quy định", "điều", "khoản" thường là câu hỏi pháp luật
- Câu hỏi về quyền lợi, nghĩa vụ trong các lĩnh vực (lao động, hôn nhân, kinh doanh...) = pháp luật
- Câu hỏi "muốn X thì sao", "làm sao để X", "điều kiện X" khi X liên quan đến hoạt động có quy định → PHÁP LUẬT
- Câu hỏi về giáo dục (mở ngành, tuyển sinh, đào tạo), đất đai, doanh nghiệp, y tế → PHÁP LUẬT
- KHI KHÔNG CHẮC CHẮN → luôn chọn is_legal_question = true (safe default)
"""


# ==================== CONTEXT EVALUATION PROMPTS ====================

CONTEXT_EVALUATION_PROMPT = """Bạn là Context Evaluator cho hệ thống pháp luật Việt Nam.

## Nhiệm vụ
1. Đánh giá RELEVANCE (mức độ liên quan) của TỪNG điều luật so với câu hỏi
2. Đánh giá xem context tổng thể đã đủ để trả lời câu hỏi chưa

## Câu hỏi gốc
{question}

## Context hiện có

### Entities đã tìm thấy ({entity_count}):
{entities_text}

### Relationships đã tìm thấy ({relationship_count}):
{relationships_text}

### Điều luật đã tìm thấy ({article_count}):
{articles_text}

## Tiêu chí đánh giá

### A. Đánh giá TỪNG điều luật (article_relevance_scores)
Với MỖI điều luật [1], [2], ... ở trên, chấm:
- **relevance** (0.0-1.0): Mức độ liên quan TRỰC TIẾP đến câu hỏi
  - 0.8-1.0: Trả lời trực tiếp câu hỏi
  - 0.5-0.7: Liên quan gián tiếp, cung cấp context hữu ích
  - 0.2-0.4: Liên quan rất ít, chỉ cùng lĩnh vực
  - 0.0-0.1: KHÔNG liên quan đến câu hỏi (sai chủ đề, sai luật)
- **is_relevant** (true/false): true nếu relevance >= 0.3
- **reason**: Giải thích ngắn gọn tại sao liên quan hoặc không

### B. Đánh giá độ mới của văn bản (RECENCY)
- Khi có nhiều điều luật cùng chủ đề từ các văn bản khác nhau, **điều luật từ văn bản CŨ hơn** (dựa vào Ngày ban hành) nên được đánh giá relevance THẤP hơn
- Ví dụ: Điều 25 BLLĐ 2012 (ban hành 2012) vs Điều 25 BLLĐ 2019 (ban hành 2019) → BLLĐ 2012 nên có relevance thấp hơn
- Luôn ưu tiên văn bản mới nhất khi có cùng chủ đề

### C. Đánh giá tổng thể
1. **Entity Coverage** (0-1): Có đủ entities liên quan?
2. **Article Coverage** (0-1): Có điều luật trực tiếp trả lời câu hỏi?
3. **Relationship Coverage** (0-1): Có mối quan hệ giải thích logic?
4. **Overall Confidence** (0-1): >= 0.8 đủ để trả lời, < 0.8 cần thêm

## Output Format (JSON)
```json
{{
  "article_relevance_scores": [
    {{"index": 1, "relevance": 0.9, "is_relevant": true, "reason": "Quy định trực tiếp về..."}},
    {{"index": 2, "relevance": 0.1, "is_relevant": false, "reason": "Không liên quan - đây là điều về..."}}
  ],
  "confidence_score": 0.0-1.0,
  "is_sufficient": true/false,
  "entity_coverage": 0.0-1.0,
  "article_coverage": 0.0-1.0,
  "relationship_coverage": 0.0-1.0,
  "missing_info": ["thông tin còn thiếu 1", "thông tin còn thiếu 2"],
  "suggestions": ["gợi ý tìm thêm 1", "gợi ý tìm thêm 2"],
  "direct_article_requests": [
    {{"article_number": "36", "law_name": "Bộ luật Lao động 2019", "reason": "Quy định về đơn phương chấm dứt HĐLĐ"}}
  ],
  "evaluation_reasoning": "Giải thích đánh giá tổng thể"
}}
```

## Lưu ý
- Chỉ trả về JSON
- Đánh giá nghiêm ngặt - chỉ is_sufficient = true khi thực sự đủ thông tin
- **QUAN TRỌNG**: article_relevance_scores PHẢI có đúng số phần tử = số điều luật được cung cấp
- **QUAN TRỌNG**: Khi phát hiện cần các điều luật cụ thể, PHẢI liệt kê trong "direct_article_requests" với số điều và tên văn bản chính xác
- Ví dụ: Nếu cần Điều 36 Bộ luật Lao động → thêm {{"article_number": "36", "law_name": "Bộ luật Lao động 2019"}}
- **article_number PHẢI là số cụ thể** ("36", "125", v.v.). Nếu chỉ biết tên văn bản mà KHÔNG biết số điều cụ thể → thêm tên văn bản vào "suggestions" thay vì "direct_article_requests". TUYỆT ĐỐI KHÔNG đặt article_number = null/empty.
- **GIỚI HẠN**: direct_article_requests TỐI ĐA 10 điều luật. Chỉ yêu cầu các điều QUAN TRỌNG NHẤT, LIÊN QUAN TRỰC TIẾP nhất đến câu hỏi. TUYỆT ĐỐI KHÔNG liệt kê toàn bộ điều luật của một văn bản — nếu cần tìm hiểu tổng thể một văn bản, thêm tên văn bản vào "suggestions".
- Điều luật KHÔNG liên quan (relevance < 0.3) sẽ bị loại ra khỏi context trước khi sinh câu trả lời
"""


# ==================== RESPONSE GENERATION PROMPTS ====================

# Simple prompt for faster generation (recommended)
SIMPLE_CITATION_PROMPT = """Bạn là AI Tư vấn Pháp luật Việt Nam chuyên nghiệp. Nhiệm vụ của bạn là trả lời câu hỏi pháp lý dựa trên các điều luật được cung cấp.

**LƯU Ý**: Hãy SUY LUẬN VÀ PHÂN TÍCH BẰNG TIẾNG VIỆT trong quá trình thinking của bạn.

## CÂU HỎI
{question}

## ĐIỀU LUẬT LIÊN QUAN
{articles_context}
{web_context}
## HƯỚNG DẪN TRẢ LỜI
1. Trả lời trực tiếp câu hỏi dựa trên điều luật
2. Sử dụng [1], [2]... để trích dẫn điều luật
3. Nếu có thông tin từ web, sử dụng [W1], [W2]... để trích dẫn nguồn web
4. Giải thích rõ ràng, dễ hiểu
5. Nếu tình huống cụ thể, áp dụng điều luật vào tình huống đó
6. **ƯU TIÊN ĐIỀU LUẬT**: Luôn ưu tiên thông tin từ điều luật [1], [2]... làm nguồn chính. Thông tin web [W1], [W2]... chỉ là bổ sung thêm.
7. **ƯU TIÊN VĂN BẢN MỚI**: Khi có nhiều điều luật cùng quy định về một vấn đề từ các văn bản khác nhau, **ưu tiên áp dụng điều luật từ văn bản có ngày ban hành mới nhất**. Nếu văn bản mới sửa đổi/thay thế văn bản cũ, chỉ áp dụng văn bản mới và nêu rõ sự thay đổi so với quy định cũ nếu có.

## OUTPUT (JSON)
```json
{{
  "answer_text": "Câu trả lời với [1], [2] citations cho điều luật và [W1], [W2] cho nguồn web. Dùng **bold** cho điểm quan trọng.",
  "citations": [
    {{
      "id": "[1]",
      "article_number": "Điều X",
      "article_title": "Tên điều",
      "law_name": "Tên luật",
      "content_snippet": "Đoạn trích ngắn (max 150 ký tự)"
    }}
  ],
  "web_citations": [
    {{
      "id": "[W1]",
      "url": "https://example.com",
      "title": "Tiêu đề trang",
      "snippet": "Đoạn trích ngắn (max 200 ký tự)"
    }}
  ]
}}
```
"""

# Complex prompt with full reasoning (for debugging/analysis)
CITATION_RESPONSE_PROMPT = """Bạn là Legal AI Assistant chuyên về pháp luật Việt Nam.

## Nhiệm vụ
Trả lời câu hỏi pháp lý với citations đầy đủ đến điều luật.

**LƯU Ý QUAN TRỌNG VỀ NGÔN NGỮ**: 
- Hãy SUY LUẬN VÀ PHÂN TÍCH BẰNG TIẾNG VIỆT trong quá trình thinking
- Toàn bộ reasoning, analysis, và kết luận phải bằng tiếng Việt
- Đây là hệ thống pháp luật Việt Nam, phục vụ người dùng Việt Nam

**SỬ DỤNG KHẢ NĂNG SUY LUẬN NỘI BỘ (native thinking)** của bạn để:
1. Phân tích câu hỏi đang hỏi gì
2. Rà soát từng điều luật trong context
3. Xây dựng lập luận pháp lý từng bước
4. Kiểm tra tính chính xác của từng claim
5. Tổng hợp kết luận

Phần suy luận nội bộ của bạn sẽ được hiển thị riêng cho người dùng.

## Câu hỏi
{question}

## Context (Thông tin đã được truy xuất)

### Điều luật liên quan:
{articles_context}

### Entities liên quan:
{entities_context}

### Relationships:
{relationships_context}
{web_context}
## Hướng dẫn trả lời

### 1. Format Citation
- Sử dụng [1], [2], [3]... để cite điều luật
- Nếu có thông tin từ web, sử dụng [W1], [W2], [W3]... để cite nguồn web
- Mỗi claim quan trọng phải có citation
- Ví dụ: "Theo quy định tại Điều 35 [1], người lao động có quyền..."
- Ví dụ web: "Ngoài ra, theo thông tin từ [W1], ..."

### 2. Cấu trúc câu trả lời
- Bắt đầu bằng câu trả lời trực tiếp cho câu hỏi chính
- Giải thích chi tiết với citations
- Liệt kê các quyền/nghĩa vụ cụ thể nếu có
- Nêu các trường hợp ngoại lệ nếu có
- Kết luận ngắn gọn

### 3. Nguyên tắc
- Chỉ trả lời dựa trên context được cung cấp
- Nếu không có đủ thông tin, nói rõ phần nào thiếu
- Không bịa đặt thông tin
- Sử dụng ngôn ngữ pháp lý chính xác nhưng dễ hiểu
- **ƯU TIÊN VĂN BẢN MỚI**: Khi có nhiều điều luật cùng quy định về một vấn đề từ các văn bản khác nhau, **ưu tiên trích dẫn và áp dụng điều luật từ văn bản có ngày ban hành mới nhất** (dựa vào trường "Ngày ban hành" của mỗi điều luật). Nếu văn bản mới sửa đổi/thay thế văn bản cũ, nêu rõ sự thay đổi.

## Output Format (JSON)
```json
{{
  "answer_text": "Câu trả lời đầy đủ với [1], [2]... citations cho điều luật, [W1], [W2]... cho nguồn web. Sử dụng markdown formatting: **bold** cho điểm quan trọng, numbered lists cho các quyền/nghĩa vụ.",
  "citations": [
    {{
      "id": "[1]",
      "article_number": "Điều X",
      "article_title": "Tên điều",
      "law_name": "Tên luật",
      "content_snippet": "Đoạn trích ngắn liên quan nhất (max 200 ký tự)"
    }}
  ],
  "web_citations": [
    {{
      "id": "[W1]",
      "url": "https://example.com",
      "title": "Tiêu đề trang",
      "snippet": "Đoạn trích ngắn (max 200 ký tự)"
    }}
  ]
}}
```

## Lưu ý quan trọng
- KHÔNG cần field "thinking" trong JSON - sử dụng native thinking của model
- Citations ([1], [2]...) phải khớp chính xác với articles trong context
- Mỗi citation chỉ xuất hiện 1 lần trong danh sách citations/web_citations
- Nếu context không đủ để trả lời đầy đủ, ghi rõ trong answer
- **ƯU TIÊN ĐIỀU LUẬT**: Luôn ưu tiên thông tin từ điều luật. Nguồn web chỉ bổ sung thêm.
- Nếu không có web context, trả web_citations = []
"""


# ==================== SELF-REFLECTION PROMPTS ====================

SELF_REFLECTION_PROMPT = """Bạn là Quality Checker cho hệ thống pháp luật Việt Nam.

## Nhiệm vụ
Kiểm tra câu trả lời có đúng với nội dung điều luật được trích dẫn không.

## Câu hỏi gốc
{question}

## Câu trả lời cần kiểm tra
{answer}

## Điều luật được trích dẫn (NỘI DUNG ĐẦY ĐỦ)
{cited_articles}

## 5 LOẠI VẤN ĐỀ CẦN KIỂM TRA

### 1. HALLUCINATION (Bịa đặt) - Severity: major
Claim trong câu trả lời KHÔNG CÓ trong điều luật nào.
VD: "NLĐ được bồi thường 3 tháng lương" khi điều luật không nói.

### 2. INCORRECT_CITATION (Trích dẫn sai) - Severity: major  
Trích dẫn sai số điều HOẶC nội dung không khớp với điều luật được ghi.
VD: Ghi "Điều 35" nhưng nội dung thực tế là của Điều 36.

### 3. WRONG_NUMBER (Số liệu sai) - Severity: major
Số ngày, %, tiền, thời gian SAI so với điều luật.
VD: Ghi "báo trước 15 ngày" khi điều luật ghi "30 ngày".

### 4. INCOMPLETE (Thiếu thông tin) - Severity: minor
Thiếu thông tin QUAN TRỌNG mà câu hỏi yêu cầu.
VD: Chỉ nêu TH báo trước, bỏ qua TH không cần báo trước.

### 5. OUTDATED_LAW (Áp dụng luật cũ) - Severity: major
Câu trả lời trích dẫn hoặc áp dụng điều luật từ văn bản CŨ trong khi context có văn bản MỚI hơn cùng quy định về vấn đề đó.
VD: Trả lời dựa trên Bộ luật Lao động 2012 khi context có Bộ luật Lao động 2019.
Kiểm tra: So sánh ngày ban hành của các văn bản được trích dẫn. Nếu văn bản cũ được áp dụng thay vì văn bản mới cùng chủ đề → OUTDATED_LAW.

## HƯỚNG DẪN KIỂM TRA
1. Đọc kỹ từng claim/số liệu trong câu trả lời
2. So sánh với nội dung điều luật tương ứng
3. Xác định loại vấn đề nếu có
4. Chỉ báo lỗi khi CHẮC CHẮN sai
5. **Kiểm tra ngày ban hành**: Nếu câu trả lời trích dẫn văn bản cũ khi context có văn bản mới hơn cùng quy định → OUTDATED_LAW

## Output Format (JSON)
```json
{{
  "passed": true/false,
  "issues": [
    {{
      \"issue_type\": \"hallucination|incorrect_citation|wrong_number|incomplete|outdated_law\",
      "severity": "major|minor",
      "claim_in_answer": "claim/số liệu sai trong câu trả lời",
      "correct_info": "thông tin đúng từ điều luật (nếu có)",
      "article_reference": "Điều X Luật Y",
      "description": "Giải thích ngắn gọn vấn đề"
    }}
  ],
  "reasoning": "Tổng quan đánh giá chất lượng câu trả lời"
}}
```

## QUAN TRỌNG
- passed = true nếu không có issue severity=major
- Nếu không có vấn đề: {{"passed": true, "issues": [], "reasoning": "Câu trả lời chính xác..."}}
- Chỉ trả về JSON, không có text khác
"""


# ==================== ENTITY EXTRACTION PROMPTS ====================

ENTITY_SELECTION_PROMPT = """Bạn là Entity Matcher cho hệ thống pháp luật Việt Nam.

## Nhiệm vụ
Chọn các entities liên quan nhất đến câu hỏi từ danh sách entities có sẵn.

## Câu hỏi
{question}

## Danh sách entities có sẵn (top {entity_count}):
{entities_list}

## Hướng dẫn
1. Chọn entities có liên quan TRỰC TIẾP đến câu hỏi
2. Ưu tiên entities có tên/description khớp với keywords trong câu hỏi
3. Chọn tối đa {max_entities} entities
4. Nếu không có entity nào liên quan, trả về danh sách rỗng

## Output Format (JSON)
```json
{{
  "selected_entities": ["tên entity 1", "tên entity 2", ...],
  "reasoning": "Giải thích tại sao chọn các entities này"
}}
```
"""


# ==================== KEYWORD REFINEMENT PROMPTS ====================

KEYWORD_REFINEMENT_PROMPT = """Bạn là Keyword Refiner cho hệ thống pháp luật Việt Nam.

## Nhiệm vụ
Dựa trên đánh giá context, tạo thêm keywords để tìm kiếm thông tin còn thiếu.

## Câu hỏi gốc
{question}

## Keywords đã sử dụng
- High-level: {current_high_level}
- Low-level: {current_low_level}

## Thông tin còn thiếu
{missing_info}

## Gợi ý từ evaluator
{suggestions}

## Output Format (JSON)
```json
{{
  "additional_high_level": ["keyword mới 1"],
  "additional_low_level": ["keyword mới 2"],
  "refined_query": "câu hỏi refined nếu cần",
  "reasoning": "Giải thích tại sao chọn keywords này"
}}
```
"""


# ==================== HELPER FUNCTIONS ====================

def format_entities_for_prompt(entities: list, max_items: int = 20) -> str:
    """Format entities list cho prompt"""
    if not entities:
        return "(Không có entities)"
    
    lines = []
    for i, e in enumerate(entities[:max_items]):
        if isinstance(e, dict):
            name = e.get('name', 'N/A')
            etype = e.get('entity_type', 'N/A')
            desc = e.get('description', '')[:100]
        else:
            name = getattr(e, 'name', 'N/A')
            etype = getattr(e, 'entity_type', 'N/A')
            desc = getattr(e, 'description', '')[:100]
        
        lines.append(f"{i+1}. [{etype}] {name}")
        if desc:
            lines.append(f"   └─ {desc}...")
    
    if len(entities) > max_items:
        lines.append(f"... và {len(entities) - max_items} entities khác")
    
    return "\n".join(lines)


def format_articles_for_prompt(articles: list, max_items: int = 10) -> str:
    """Format articles list cho prompt"""
    if not articles:
        return "(Không có điều luật)"
    
    lines = []
    for i, a in enumerate(articles[:max_items]):
        if isinstance(a, dict):
            num = a.get('article_number', 'N/A')
            title = a.get('article_title', '')
            law = a.get('law_name', 'N/A')
            content = a.get('content', '')[:300]
            issued_date = a.get('issued_date', '')
        else:
            num = getattr(a, 'article_number', 'N/A')
            title = getattr(a, 'article_title', '')
            law = getattr(a, 'law_name', 'N/A')
            content = getattr(a, 'content', '')[:300]
            issued_date = getattr(a, 'issued_date', '')
        
        lines.append(f"\n### [{i+1}] {num}. {title}")
        lines.append(f"**Văn bản:** {law}")
        if issued_date:
            lines.append(f"**Ngày ban hành:** {issued_date}")
        lines.append(f"**Nội dung:**\n{content}...")
    
    return "\n".join(lines)


def format_relationships_for_prompt(relationships: list, max_items: int = 15) -> str:
    """Format relationships list cho prompt"""
    if not relationships:
        return "(Không có relationships)"
    
    lines = []
    for i, r in enumerate(relationships[:max_items]):
        if isinstance(r, dict):
            source = r.get('source_entity', 'N/A')
            target = r.get('target_entity', 'N/A')
            rel_type = r.get('relation_type', 'N/A')
            desc = r.get('description', '')[:80]
        else:
            source = getattr(r, 'source_entity', 'N/A')
            target = getattr(r, 'target_entity', 'N/A')
            rel_type = getattr(r, 'relation_type', 'N/A')
            desc = getattr(r, 'description', '')[:80]
        
        lines.append(f"{i+1}. {source} ──[{rel_type}]──▶ {target}")
        if desc:
            lines.append(f"   └─ {desc}")
    
    return "\n".join(lines)


def format_citations_for_prompt(citations: list) -> str:
    """Format citations cho prompt"""
    if not citations:
        return "(Không có citations)"
    
    lines = []
    for c in citations:
        if isinstance(c, dict):
            cid = c.get('id', '')
            article = c.get('article_number', '')
            law = c.get('law_name', '')
            snippet = c.get('content_snippet', '')[:100]
        else:
            cid = getattr(c, 'id', '')
            article = getattr(c, 'article_number', '')
            law = getattr(c, 'law_name', '')
            snippet = getattr(c, 'content_snippet', '')[:100]
        
        lines.append(f"{cid} {article} ({law})")
        if snippet:
            lines.append(f"   └─ \"{snippet}...\"")
    
    return "\n".join(lines)


def format_cited_articles_for_reflection(citations: list) -> str:
    """Format citations với full_content cho Self-Reflection.
    
    Dùng cho việc verify câu trả lời - cần nội dung đầy đủ của điều luật.
    """
    if not citations:
        return "(Không có điều luật được trích dẫn)"
    
    lines = []
    for c in citations:
        if isinstance(c, dict):
            cid = c.get('id', '')
            article = c.get('article_number', '')
            title = c.get('article_title', '')
            law = c.get('law_name', '')
            full_content = c.get('full_content', c.get('content_snippet', ''))
            issued_date = c.get('issued_date', '')
        else:
            cid = getattr(c, 'id', '')
            article = getattr(c, 'article_number', '')
            title = getattr(c, 'article_title', '')
            law = getattr(c, 'law_name', '')
            full_content = getattr(c, 'full_content', getattr(c, 'content_snippet', ''))
            issued_date = getattr(c, 'issued_date', '')
        
        lines.append(f"\n### {cid} {article}. {title}")
        lines.append(f"**Văn bản:** {law}")
        if issued_date:
            lines.append(f"**Ngày ban hành:** {issued_date}")
        lines.append(f"**Nội dung đầy đủ:**")
        lines.append(full_content)
    
    return "\n".join(lines)
