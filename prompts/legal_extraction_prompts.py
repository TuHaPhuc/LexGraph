"""
Prompt Templates cho Legal Knowledge Graph Extraction
=====================================================
Định nghĩa các prompt để trích xuất entities và relationships từ văn bản pháp luật Việt Nam.
Thiết kế theo phong cách LightRAG nhưng customize cho legal domain.

Hỗ trợ 2 mode extraction:
- WITH_DESCRIPTION (default): Trích xuất entities kèm mô tả chi tiết (tốn token hơn)
- NO_DESCRIPTION: Chỉ trích xuất tên và loại thực thể (tiết kiệm ~40% token output)
"""

from typing import List, Dict, Optional
from enum import Enum
from config.entity_types import get_entity_type_descriptions, get_entity_type_names
from config.relationship_types import get_relationship_type_descriptions, get_relationship_type_names


class ExtractionMode(str, Enum):
    """Chế độ extraction: có hoặc không có description"""
    WITH_DESCRIPTION = "with_description"
    NO_DESCRIPTION = "no_description"


# Delimiters - Dùng để parse output
TUPLE_DELIMITER = "<|#|>"
RECORD_DELIMITER = "<|RECORD|>"
COMPLETION_DELIMITER = "<|COMPLETE|>"


def get_entity_extraction_system_prompt() -> str:
    """
    System prompt cho entity extraction từ văn bản pháp luật Việt Nam.
    """
    entity_types = get_entity_type_names()
    entity_descriptions = get_entity_type_descriptions()
    
    return f'''Bạn là chuyên gia pháp lý Việt Nam với nhiệm vụ trích xuất các thực thể (entities) và mối quan hệ (relationships) từ văn bản pháp luật.

---VAI TRÒ---
Bạn là một Knowledge Graph Specialist chuyên về lĩnh vực pháp luật Việt Nam. Nhiệm vụ của bạn là phân tích điều luật và trích xuất:
1. Các thực thể pháp lý (legal entities)
2. Các mối quan hệ giữa các thực thể

---CÁC LOẠI THỰC THỂ (ENTITY TYPES)---
{entity_descriptions}

---HƯỚNG DẪN TRÍCH XUẤT THỰC THỂ---

1. **Xác định thực thể:**
   - Đọc kỹ nội dung điều luật
   - Tìm tất cả chủ thể, hành vi, điều kiện, chế tài được đề cập
   - Mỗi thực thể phải có ý nghĩa pháp lý rõ ràng

2. **Định dạng output cho ENTITY:**
   entity{TUPLE_DELIMITER}TÊN_THỰC_THỂ{TUPLE_DELIMITER}LOẠI_THỰC_THỂ{TUPLE_DELIMITER}MÔ_TẢ

   Trong đó:
   - TÊN_THỰC_THỂ: Tên ngắn gọn, viết hoa chữ cái đầu (Title Case)
   - LOẠI_THỰC_THỂ: Một trong các loại: {", ".join(entity_types)}
   - MÔ_TẢ: Mô tả chi tiết về thực thể trong ngữ cảnh điều luật

3. **Định dạng output cho RELATIONSHIP:**
   relationship{TUPLE_DELIMITER}THỰC_THỂ_NGUỒN{TUPLE_DELIMITER}THỰC_THỂ_ĐÍCH{TUPLE_DELIMITER}TỪ_KHÓA_QUAN_HỆ{TUPLE_DELIMITER}MÔ_TẢ_QUAN_HỆ

   Trong đó:
   - THỰC_THỂ_NGUỒN: Tên thực thể nguồn (phải xuất hiện trong danh sách entities)
   - THỰC_THỂ_ĐÍCH: Tên thực thể đích (phải xuất hiện trong danh sách entities)
   - TỪ_KHÓA_QUAN_HỆ: Các từ khóa mô tả quan hệ (vd: "có quyền", "bị phạt", "phải thực hiện")
   - MÔ_TẢ_QUAN_HỆ: Mô tả chi tiết về mối quan hệ

4. **Quy tắc quan trọng:**
   - Mỗi entity/relationship trên một dòng riêng
   - Không dùng số thứ tự hay gạch đầu dòng
   - Tên thực thể phải nhất quán trong toàn bộ output
   - Chỉ trích xuất những gì có trong văn bản, không suy đoán
   - Kết thúc bằng {COMPLETION_DELIMITER}

---VÍ DỤ---

Input: "Điều 5. Xử phạt người điều khiển xe mô tô không đội mũ bảo hiểm
Phạt tiền từ 200.000 đồng đến 300.000 đồng đối với người điều khiển xe mô tô không đội mũ bảo hiểm khi tham gia giao thông."

Output:
entity{TUPLE_DELIMITER}Người Điều Khiển Xe Mô Tô{TUPLE_DELIMITER}CA_NHAN{TUPLE_DELIMITER}Cá nhân điều khiển xe mô tô khi tham gia giao thông đường bộ
entity{TUPLE_DELIMITER}Không Đội Mũ Bảo Hiểm{TUPLE_DELIMITER}HANH_VI_VI_PHAM{TUPLE_DELIMITER}Hành vi vi phạm quy định về đội mũ bảo hiểm khi điều khiển xe mô tô
entity{TUPLE_DELIMITER}Phạt Tiền 200.000 - 300.000 Đồng{TUPLE_DELIMITER}HINH_PHAT{TUPLE_DELIMITER}Mức phạt tiền từ 200.000 đồng đến 300.000 đồng cho hành vi không đội mũ bảo hiểm
entity{TUPLE_DELIMITER}Xe Mô Tô{TUPLE_DELIMITER}TAI_SAN{TUPLE_DELIMITER}Phương tiện giao thông cơ giới hai bánh
entity{TUPLE_DELIMITER}Giao Thông Đường Bộ{TUPLE_DELIMITER}LINH_VUC{TUPLE_DELIMITER}Lĩnh vực giao thông đường bộ
relationship{TUPLE_DELIMITER}Người Điều Khiển Xe Mô Tô{TUPLE_DELIMITER}Không Đội Mũ Bảo Hiểm{TUPLE_DELIMITER}thực hiện{TUPLE_DELIMITER}Người điều khiển xe mô tô thực hiện hành vi không đội mũ bảo hiểm
relationship{TUPLE_DELIMITER}Không Đội Mũ Bảo Hiểm{TUPLE_DELIMITER}Phạt Tiền 200.000 - 300.000 Đồng{TUPLE_DELIMITER}bị phạt{TUPLE_DELIMITER}Hành vi không đội mũ bảo hiểm bị xử phạt tiền từ 200.000 đến 300.000 đồng
{COMPLETION_DELIMITER}
'''


def get_entity_extraction_system_prompt_no_description() -> str:
    """
    System prompt cho entity extraction KHÔNG CÓ DESCRIPTION.
    Tiết kiệm ~40% token output so với mode có description.
    
    Output format:
    - Entity: entity<|#|>TÊN<|#|>LOẠI
    - Relationship: relationship<|#|>NGUỒN<|#|>ĐÍCH<|#|>TỪ_KHÓA
    """
    entity_types = get_entity_type_names()
    entity_descriptions = get_entity_type_descriptions()
    
    return f'''Bạn là chuyên gia pháp lý Việt Nam với nhiệm vụ trích xuất các thực thể (entities) và mối quan hệ (relationships) từ văn bản pháp luật.

---VAI TRÒ---
Bạn là một Knowledge Graph Specialist chuyên về lĩnh vực pháp luật Việt Nam. Nhiệm vụ của bạn là phân tích điều luật và trích xuất:
1. Các thực thể pháp lý (legal entities)
2. Các mối quan hệ giữa các thực thể

---CÁC LOẠI THỰC THỂ (ENTITY TYPES)---
{entity_descriptions}

---HƯỚNG DẪN TRÍCH XUẤT THỰC THỂ---

1. **Xác định thực thể:**
   - Đọc kỹ nội dung điều luật
   - Tìm tất cả chủ thể, hành vi, điều kiện, chế tài được đề cập
   - Mỗi thực thể phải có ý nghĩa pháp lý rõ ràng

2. **Định dạng output cho ENTITY (KHÔNG CÓ MÔ TẢ):**
   entity{TUPLE_DELIMITER}TÊN_THỰC_THỂ{TUPLE_DELIMITER}LOẠI_THỰC_THỂ

   Trong đó:
   - TÊN_THỰC_THỂ: Tên ngắn gọn, viết hoa chữ cái đầu (Title Case)
   - LOẠI_THỰC_THỂ: Một trong các loại: {", ".join(entity_types)}

3. **Định dạng output cho RELATIONSHIP (KHÔNG CÓ MÔ TẢ):**
   relationship{TUPLE_DELIMITER}THỰC_THỂ_NGUỒN{TUPLE_DELIMITER}THỰC_THỂ_ĐÍCH{TUPLE_DELIMITER}TỪ_KHÓA_QUAN_HỆ

   Trong đó:
   - THỰC_THỂ_NGUỒN: Tên thực thể nguồn (phải xuất hiện trong danh sách entities)
   - THỰC_THỂ_ĐÍCH: Tên thực thể đích (phải xuất hiện trong danh sách entities)
   - TỪ_KHÓA_QUAN_HỆ: Các từ khóa mô tả quan hệ (vd: "có quyền", "bị phạt", "phải thực hiện")

4. **Quy tắc quan trọng:**
   - Mỗi entity/relationship trên một dòng riêng
   - Không dùng số thứ tự hay gạch đầu dòng
   - Tên thực thể phải nhất quán trong toàn bộ output
   - Chỉ trích xuất những gì có trong văn bản, không suy đoán
   - KHÔNG thêm mô tả - chỉ cần tên và loại thực thể
   - Kết thúc bằng {COMPLETION_DELIMITER}

---VÍ DỤ---

Input: "Điều 5. Xử phạt người điều khiển xe mô tô không đội mũ bảo hiểm
Phạt tiền từ 200.000 đồng đến 300.000 đồng đối với người điều khiển xe mô tô không đội mũ bảo hiểm khi tham gia giao thông."

Output:
entity{TUPLE_DELIMITER}Người Điều Khiển Xe Mô Tô{TUPLE_DELIMITER}CA_NHAN
entity{TUPLE_DELIMITER}Không Đội Mũ Bảo Hiểm{TUPLE_DELIMITER}HANH_VI_VI_PHAM
entity{TUPLE_DELIMITER}Phạt Tiền 200.000 - 300.000 Đồng{TUPLE_DELIMITER}HINH_PHAT
entity{TUPLE_DELIMITER}Xe Mô Tô{TUPLE_DELIMITER}TAI_SAN
entity{TUPLE_DELIMITER}Giao Thông Đường Bộ{TUPLE_DELIMITER}LINH_VUC
relationship{TUPLE_DELIMITER}Người Điều Khiển Xe Mô Tô{TUPLE_DELIMITER}Không Đội Mũ Bảo Hiểm{TUPLE_DELIMITER}thực hiện
relationship{TUPLE_DELIMITER}Không Đội Mũ Bảo Hiểm{TUPLE_DELIMITER}Phạt Tiền 200.000 - 300.000 Đồng{TUPLE_DELIMITER}bị phạt
{COMPLETION_DELIMITER}
'''


def get_entity_extraction_user_prompt(
    article_number: str,
    article_title: str,
    article_content: str,
    law_name: str,
    chapter_name: str = "",
    topic_context: Optional[str] = None,
) -> str:
    """
    User prompt cho extraction một điều luật cụ thể.
    
    Args:
        article_number: Số điều (vd: "Điều 5")
        article_title: Tiêu đề điều
        article_content: Nội dung điều luật
        law_name: Tên văn bản (vd: "Nghị định 100/2019/NĐ-CP")
        chapter_name: Tên chương (optional)
        topic_context: Ngữ cảnh chủ đề tài liệu (vd: "giáo dục, đào tạo")
    """
    context = f"Văn bản: {law_name}"
    if chapter_name:
        context += f"\nChương: {chapter_name}"
    
    # Topic context guidance
    topic_guidance = ""
    if topic_context:
        topic_guidance = f"""
---NGỮ CẢNH CHỦ ĐỀ---
Tài liệu này thuộc lĩnh vực: {topic_context}
Khi trích xuất, hãy ưu tiên và tập trung vào các entities/relationships liên quan đến chủ đề này.
"""
    
    return f'''---THÔNG TIN VĂN BẢN---
{context}
{topic_guidance}
---ĐIỀU LUẬT CẦN PHÂN TÍCH---
{article_number}. {article_title}

{article_content}

---YÊU CẦU---
Hãy trích xuất tất cả các thực thể (entities) và mối quan hệ (relationships) từ điều luật trên.
Đảm bảo:
1. Trích xuất đầy đủ các chủ thể pháp lý (cá nhân, tổ chức, cơ quan)
2. Trích xuất các hành vi (hợp pháp và vi phạm)
3. Trích xuất các chế tài, mức phạt nếu có
4. Trích xuất các điều kiện, thời hạn nếu có
5. Xác định rõ mối quan hệ giữa các thực thể

Trả về kết quả theo định dạng đã hướng dẫn.
'''


# ==================== CONVENIENCE FUNCTIONS ====================

def get_system_prompt_by_mode(mode: ExtractionMode = ExtractionMode.WITH_DESCRIPTION) -> str:
    """
    Lấy system prompt dựa trên extraction mode.
    
    Args:
        mode: ExtractionMode.WITH_DESCRIPTION hoặc ExtractionMode.NO_DESCRIPTION
        
    Returns:
        System prompt phù hợp với mode
    """
    if mode == ExtractionMode.NO_DESCRIPTION:
        return get_entity_extraction_system_prompt_no_description()
    return get_entity_extraction_system_prompt()


def get_extraction_prompts(
    article_number: str,
    article_title: str,
    article_content: str,
    law_name: str,
    chapter_name: str = "",
    mode: ExtractionMode = ExtractionMode.WITH_DESCRIPTION,
    topic_context: Optional[str] = None,
) -> tuple:
    """
    Lấy cặp (system_prompt, user_prompt) dựa trên extraction mode.
    
    Args:
        article_number: Số điều
        article_title: Tiêu đề điều
        article_content: Nội dung điều luật
        law_name: Tên văn bản
        chapter_name: Tên chương (optional)
        mode: Chế độ extraction (có/không description)
        topic_context: Ngữ cảnh chủ đề tài liệu (vd: "giáo dục, đào tạo")
        
    Returns:
        Tuple (system_prompt, user_prompt)
    """
    system_prompt = get_system_prompt_by_mode(mode)
    user_prompt = get_entity_extraction_user_prompt(
        article_number=article_number,
        article_title=article_title,
        article_content=article_content,
        law_name=law_name,
        chapter_name=chapter_name,
        topic_context=topic_context,
    )
    return (system_prompt, user_prompt)


def get_gleaning_prompt() -> str:
    """
    Prompt cho extraction bổ sung (gleaning) để tìm entities bị bỏ sót.
    """
    return f'''---NHIỆM VỤ BỔ SUNG---

Dựa trên kết quả trích xuất ở trên, hãy kiểm tra lại điều luật và tìm:
1. Các thực thể đã bị bỏ sót (entities)
2. Các mối quan hệ chưa được trích xuất (relationships)

Đặc biệt chú ý:
- Các điều kiện, tiêu chuẩn ẩn trong câu
- Các mốc thời gian, thời hạn
- Các tài sản, đối tượng bị tác động
- Các mức phạt, biện pháp xử lý cụ thể
- Các tham chiếu đến điều/khoản khác

Nếu không tìm thấy thêm, trả về:
{COMPLETION_DELIMITER}

Nếu tìm thấy thêm, trả về theo định dạng:
entity{TUPLE_DELIMITER}...
relationship{TUPLE_DELIMITER}...
{COMPLETION_DELIMITER}
'''


def get_relationship_extraction_prompt(
    entities: List[Dict],
    article_content: str
) -> str:
    """
    Prompt để trích xuất thêm relationships từ danh sách entities đã có.
    
    Args:
        entities: Danh sách entities đã trích xuất
        article_content: Nội dung điều luật
    """
    entity_list = "\n".join([
        f"- {e['name']} ({e['type']}): {e['description']}"
        for e in entities
    ])
    
    relationship_descriptions = get_relationship_type_descriptions()
    
    return f'''---DANH SÁCH THỰC THỂ ĐÃ TRÍCH XUẤT---
{entity_list}

---NỘI DUNG ĐIỀU LUẬT---
{article_content}

---CÁC LOẠI MỐI QUAN HỆ CÓ THỂ CÓ---
{relationship_descriptions}

---YÊU CẦU---
Dựa trên danh sách thực thể và nội dung điều luật, hãy xác định TẤT CẢ các mối quan hệ có thể có giữa các thực thể.

Đặc biệt chú ý:
1. Quan hệ chủ thể - hành vi (ai làm gì)
2. Quan hệ hành vi - chế tài (vi phạm nào bị phạt gì)
3. Quan hệ điều kiện - kết quả (khi nào thì sao)
4. Quan hệ tham chiếu (điều này liên quan điều nào)

Định dạng output:
relationship{TUPLE_DELIMITER}THỰC_THỂ_NGUỒN{TUPLE_DELIMITER}THỰC_THỂ_ĐÍCH{TUPLE_DELIMITER}TỪ_KHÓA{TUPLE_DELIMITER}MÔ_TẢ
...
{COMPLETION_DELIMITER}
'''


def get_cross_reference_extraction_prompt(article_content: str) -> str:
    """
    Prompt để trích xuất các tham chiếu chéo trong điều luật.
    """
    return f'''---NỘI DUNG ĐIỀU LUẬT---
{article_content}

---YÊU CẦU---
Hãy tìm và trích xuất TẤT CẢ các tham chiếu đến điều, khoản, điểm khác trong văn bản này hoặc văn bản khác.

Các pattern cần tìm:
- "theo quy định tại Điều X"
- "quy định tại khoản Y Điều Z"
- "theo Điều X Luật/Nghị định..."
- "căn cứ Điều..."
- "áp dụng Điều..."
- "tại điểm a khoản 1"

Định dạng output:
reference{TUPLE_DELIMITER}ĐIỀU_NGUỒN{TUPLE_DELIMITER}ĐIỀU_ĐÍCH{TUPLE_DELIMITER}LOẠI_THAM_CHIẾU{TUPLE_DELIMITER}NGỮ_CẢNH
...
{COMPLETION_DELIMITER}

Trong đó LOẠI_THAM_CHIẾU là một trong: DAN_CHIEU, AP_DUNG, NGOAI_TRU, THAM_KHAO

Ví dụ:
reference{TUPLE_DELIMITER}Điều 10{TUPLE_DELIMITER}khoản 2 Điều 5{TUPLE_DELIMITER}DAN_CHIEU{TUPLE_DELIMITER}Áp dụng mức phạt theo quy định tại khoản 2 Điều 5
{COMPLETION_DELIMITER}
'''


def get_summary_prompt(entities: List[Dict], relationships: List[Dict]) -> str:
    """
    Prompt để tóm tắt/merge descriptions của entities trùng lặp.
    """
    return f'''---NHIỆM VỤ---
Tổng hợp và tóm tắt các mô tả sau đây thành một mô tả duy nhất, súc tích và đầy đủ thông tin.

---CÁC MÔ TẢ CẦN TỔNG HỢP---
{chr(10).join([e.get("description", "") for e in entities])}

---YÊU CẦU---
1. Kết hợp tất cả thông tin quan trọng từ các mô tả
2. Loại bỏ thông tin trùng lặp
3. Giữ nguyên các thuật ngữ pháp lý
4. Độ dài tối đa 300 từ
5. Viết theo phong cách khách quan, chính xác

Trả về mô tả tổng hợp (không cần giải thích thêm):
'''


# Prompt cho batch processing
def get_batch_extraction_prompt(articles: List[Dict]) -> str:
    """
    Prompt để xử lý nhiều điều luật cùng lúc (batch processing).
    
    Args:
        articles: List of dicts with keys: article_number, article_title, article_content
    """
    articles_text = "\n\n".join([
        f"### {a['article_number']}. {a.get('article_title', '')}\n{a['article_content']}"
        for a in articles
    ])
    
    return f'''---CÁC ĐIỀU LUẬT CẦN PHÂN TÍCH---

{articles_text}

---YÊU CẦU---
Với MỖI điều luật ở trên, hãy trích xuất entities và relationships.

Định dạng output:
Đánh dấu đầu mỗi điều bằng: ### ĐIỀU_SỐ
Sau đó liệt kê entities và relationships theo định dạng đã hướng dẫn.

Ví dụ:
### Điều 5
entity{TUPLE_DELIMITER}...
relationship{TUPLE_DELIMITER}...
{RECORD_DELIMITER}

### Điều 6
entity{TUPLE_DELIMITER}...
relationship{TUPLE_DELIMITER}...
{RECORD_DELIMITER}

Kết thúc toàn bộ bằng:
{COMPLETION_DELIMITER}
'''


if __name__ == "__main__":
    # Test prompts
    print("=" * 60)
    print("SYSTEM PROMPT")
    print("=" * 60)
    print(get_entity_extraction_system_prompt()[:2000])
    print("\n... (truncated)")
    
    print("\n" + "=" * 60)
    print("USER PROMPT EXAMPLE")
    print("=" * 60)
    print(get_entity_extraction_user_prompt(
        article_number="Điều 5",
        article_title="Xử phạt người điều khiển xe mô tô",
        article_content="Phạt tiền từ 200.000 đồng đến 300.000 đồng đối với người điều khiển xe mô tô không đội mũ bảo hiểm.",
        law_name="Nghị định 100/2019/NĐ-CP",
        chapter_name="Chương II"
    ))
