"""
Relationship Types cho Legal Knowledge Graph Extraction
=======================================================
Định nghĩa các loại Relationship chuyên biệt cho văn bản pháp luật Việt Nam.

Phân loại:
1. QUAN HỆ CẤU TRÚC (Structural) - Quan hệ phân cấp văn bản
2. QUAN HỆ THAM CHIẾU (Reference) - Liên kết giữa các văn bản/điều khoản
3. QUAN HỆ CHỦ THỂ-HÀNH VI (Subject-Action) - Ai làm gì
4. QUAN HỆ ĐIỀU KIỆN-KẾT QUẢ (Condition-Result) - Logic pháp lý
5. QUAN HỆ CHẾ TÀI (Sanction) - Xử phạt vi phạm
"""

from enum import Enum
from dataclasses import dataclass
from typing import List, Dict, Tuple


class RelationshipType(str, Enum):
    """Enum định nghĩa các loại Relationship trong domain pháp luật Việt Nam"""
    
    # === 1. QUAN HỆ CẤU TRÚC (Structural Relationships) ===
    THUOC_VAN_BAN = "THUOC_VAN_BAN"          # Điều thuộc văn bản
    THUOC_CHUONG = "THUOC_CHUONG"            # Điều thuộc chương
    THUOC_MUC = "THUOC_MUC"                  # Điều thuộc mục
    CO_KHOAN = "CO_KHOAN"                    # Điều có khoản
    CO_DIEM = "CO_DIEM"                      # Khoản có điểm
    
    # === 2. QUAN HỆ THAM CHIẾU (Reference Relationships) ===
    THAM_CHIEU = "THAM_CHIEU"                # Điều này tham chiếu điều khác
    HUONG_DAN = "HUONG_DAN"                  # Văn bản hướng dẫn văn bản khác
    SUA_DOI = "SUA_DOI"                      # Văn bản sửa đổi văn bản khác
    BO_SUNG = "BO_SUNG"                      # Văn bản bổ sung văn bản khác
    THAY_THE = "THAY_THE"                    # Văn bản thay thế văn bản khác
    BAI_BO = "BAI_BO"                        # Văn bản bãi bỏ văn bản khác
    
    # === 3. QUAN HỆ CHỦ THỂ-HÀNH VI (Subject-Action Relationships) ===
    THUC_HIEN = "THUC_HIEN"                  # Chủ thể thực hiện hành vi
    CO_QUYEN = "CO_QUYEN"                    # Chủ thể có quyền
    CO_NGHIA_VU = "CO_NGHIA_VU"              # Chủ thể có nghĩa vụ
    CHIU_TRACH_NHIEM = "CHIU_TRACH_NHIEM"    # Chủ thể chịu trách nhiệm
    QUAN_LY = "QUAN_LY"                      # Cơ quan quản lý đối tượng
    BAN_HANH = "BAN_HANH"                    # Cơ quan ban hành văn bản
    CAP_PHEP = "CAP_PHEP"                    # Cơ quan cấp phép
    
    # === 4. QUAN HỆ ĐIỀU KIỆN-KẾT QUẢ (Condition-Result Relationships) ===
    YEU_CAU_DIEU_KIEN = "YEU_CAU_DIEU_KIEN"  # Hành vi yêu cầu điều kiện
    TRONG_THOI_HAN = "TRONG_THOI_HAN"        # Hành vi trong thời hạn
    AP_DUNG_TRONG = "AP_DUNG_TRONG"          # Quy định áp dụng trong lĩnh vực
    DOI_VOI = "DOI_VOI"                      # Quy định đối với chủ thể
    LIEN_QUAN_DEN = "LIEN_QUAN_DEN"          # Quy định liên quan đến tài sản
    
    # === 5. QUAN HỆ CHẾ TÀI (Sanction Relationships) ===
    VI_PHAM_BI_PHAT = "VI_PHAM_BI_PHAT"      # Hành vi vi phạm bị phạt
    AP_DUNG_CHE_TAI = "AP_DUNG_CHE_TAI"      # Áp dụng chế tài cho vi phạm
    BUOC_KHAC_PHUC = "BUOC_KHAC_PHUC"        # Buộc khắc phục hậu quả
    MUC_PHAT = "MUC_PHAT"                    # Mức phạt cụ thể


@dataclass
class RelationshipTypeInfo:
    """Thông tin chi tiết về một loại Relationship"""
    type: RelationshipType
    name_vi: str                      # Tên tiếng Việt
    description: str                  # Mô tả chi tiết
    source_types: List[str]           # Loại entity nguồn hợp lệ
    target_types: List[str]           # Loại entity đích hợp lệ
    keywords: List[str]               # Từ khóa nhận dạng trong text
    examples: List[Tuple[str, str]]   # Ví dụ (source, target)


# Dictionary chứa thông tin chi tiết của từng Relationship Type
LEGAL_RELATIONSHIP_TYPES: Dict[RelationshipType, RelationshipTypeInfo] = {
    
    # === 1. QUAN HỆ CẤU TRÚC ===
    RelationshipType.THUOC_VAN_BAN: RelationshipTypeInfo(
        type=RelationshipType.THUOC_VAN_BAN,
        name_vi="Thuộc văn bản",
        description="Điều/Chương thuộc về một văn bản quy phạm pháp luật",
        source_types=["DIEU_KHOAN"],
        target_types=["VAN_BAN_QUY_PHAM"],
        keywords=["của Luật", "của Nghị định", "của Thông tư"],
        examples=[
            ("Điều 5", "Luật Đất đai 2013"),
            ("Chương II", "Nghị định 100/2019/NĐ-CP")
        ]
    ),
    
    RelationshipType.THUOC_CHUONG: RelationshipTypeInfo(
        type=RelationshipType.THUOC_CHUONG,
        name_vi="Thuộc chương",
        description="Điều thuộc về một chương trong văn bản",
        source_types=["DIEU_KHOAN"],
        target_types=["DIEU_KHOAN"],
        keywords=["trong Chương", "thuộc Chương"],
        examples=[("Điều 5", "Chương I")]
    ),
    
    # === 2. QUAN HỆ THAM CHIẾU ===
    RelationshipType.THAM_CHIEU: RelationshipTypeInfo(
        type=RelationshipType.THAM_CHIEU,
        name_vi="Tham chiếu",
        description="Điều này tham chiếu/dẫn chiếu đến điều/khoản khác",
        source_types=["DIEU_KHOAN"],
        target_types=["DIEU_KHOAN", "VAN_BAN_QUY_PHAM"],
        keywords=[
            "theo quy định tại Điều", "quy định tại khoản",
            "căn cứ Điều", "theo Điều", "tại Điều", "nêu tại Điều",
            "được quy định tại", "áp dụng Điều"
        ],
        examples=[
            ("Điều 10", "Điều 5"),
            ("khoản 2 Điều 15", "khoản 1 Điều 10")
        ]
    ),
    
    RelationshipType.HUONG_DAN: RelationshipTypeInfo(
        type=RelationshipType.HUONG_DAN,
        name_vi="Hướng dẫn",
        description="Văn bản hướng dẫn thi hành văn bản khác",
        source_types=["VAN_BAN_QUY_PHAM"],
        target_types=["VAN_BAN_QUY_PHAM"],
        keywords=[
            "hướng dẫn thi hành", "quy định chi tiết",
            "hướng dẫn thực hiện", "để thi hành"
        ],
        examples=[
            ("Nghị định 100/2019/NĐ-CP", "Luật Xử lý vi phạm hành chính"),
            ("Thông tư 35/2019/TT-BTC", "Nghị định 100/2019/NĐ-CP")
        ]
    ),
    
    RelationshipType.SUA_DOI: RelationshipTypeInfo(
        type=RelationshipType.SUA_DOI,
        name_vi="Sửa đổi",
        description="Văn bản sửa đổi nội dung văn bản khác",
        source_types=["VAN_BAN_QUY_PHAM"],
        target_types=["VAN_BAN_QUY_PHAM", "DIEU_KHOAN"],
        keywords=["sửa đổi", "được sửa đổi bởi", "sửa đổi, bổ sung"],
        examples=[("Nghị định 123/2021", "Nghị định 100/2019")]
    ),
    
    RelationshipType.BO_SUNG: RelationshipTypeInfo(
        type=RelationshipType.BO_SUNG,
        name_vi="Bổ sung",
        description="Văn bản bổ sung nội dung văn bản khác",
        source_types=["VAN_BAN_QUY_PHAM"],
        target_types=["VAN_BAN_QUY_PHAM", "DIEU_KHOAN"],
        keywords=["bổ sung", "được bổ sung bởi", "thêm"],
        examples=[("Nghị định 123/2021", "Nghị định 100/2019")]
    ),
    
    RelationshipType.THAY_THE: RelationshipTypeInfo(
        type=RelationshipType.THAY_THE,
        name_vi="Thay thế",
        description="Văn bản thay thế văn bản cũ",
        source_types=["VAN_BAN_QUY_PHAM"],
        target_types=["VAN_BAN_QUY_PHAM"],
        keywords=["thay thế", "thay thế cho", "hết hiệu lực"],
        examples=[("Luật Đất đai 2024", "Luật Đất đai 2013")]
    ),
    
    RelationshipType.BAI_BO: RelationshipTypeInfo(
        type=RelationshipType.BAI_BO,
        name_vi="Bãi bỏ",
        description="Văn bản bãi bỏ văn bản hoặc điều khoản khác",
        source_types=["VAN_BAN_QUY_PHAM"],
        target_types=["VAN_BAN_QUY_PHAM", "DIEU_KHOAN"],
        keywords=["bãi bỏ", "hủy bỏ", "không còn hiệu lực"],
        examples=[("Luật mới", "Điều 5 Luật cũ")]
    ),
    
    # === 3. QUAN HỆ CHỦ THỂ-HÀNH VI ===
    RelationshipType.THUC_HIEN: RelationshipTypeInfo(
        type=RelationshipType.THUC_HIEN,
        name_vi="Thực hiện",
        description="Chủ thể thực hiện hành vi",
        source_types=["CA_NHAN", "TO_CHUC", "CO_QUAN_NHA_NUOC", "HO_GIA_DINH"],
        target_types=["HANH_VI_HOP_PHAP", "HANH_VI_VI_PHAM"],
        keywords=["thực hiện", "tiến hành", "làm", "thi hành"],
        examples=[
            ("người lao động", "ký hợp đồng lao động"),
            ("doanh nghiệp", "đăng ký kinh doanh")
        ]
    ),
    
    RelationshipType.CO_QUYEN: RelationshipTypeInfo(
        type=RelationshipType.CO_QUYEN,
        name_vi="Có quyền",
        description="Chủ thể có quyền theo quy định pháp luật",
        source_types=["CA_NHAN", "TO_CHUC", "CO_QUAN_NHA_NUOC", "HO_GIA_DINH"],
        target_types=["QUYEN"],
        keywords=["có quyền", "được quyền", "quyền"],
        examples=[
            ("công dân", "quyền khiếu nại"),
            ("người lao động", "quyền được nghỉ phép")
        ]
    ),
    
    RelationshipType.CO_NGHIA_VU: RelationshipTypeInfo(
        type=RelationshipType.CO_NGHIA_VU,
        name_vi="Có nghĩa vụ",
        description="Chủ thể có nghĩa vụ theo quy định pháp luật",
        source_types=["CA_NHAN", "TO_CHUC", "CO_QUAN_NHA_NUOC", "HO_GIA_DINH"],
        target_types=["NGHIA_VU"],
        keywords=["có nghĩa vụ", "phải", "có trách nhiệm", "bắt buộc"],
        examples=[
            ("doanh nghiệp", "nghĩa vụ nộp thuế"),
            ("công dân", "nghĩa vụ quân sự")
        ]
    ),
    
    RelationshipType.CHIU_TRACH_NHIEM: RelationshipTypeInfo(
        type=RelationshipType.CHIU_TRACH_NHIEM,
        name_vi="Chịu trách nhiệm",
        description="Chủ thể chịu trách nhiệm về hành vi hoặc kết quả",
        source_types=["CA_NHAN", "TO_CHUC", "CO_QUAN_NHA_NUOC"],
        target_types=["HANH_VI_VI_PHAM", "NGHIA_VU"],
        keywords=["chịu trách nhiệm", "phải chịu", "bị truy cứu"],
        examples=[("người vi phạm", "hành vi vi phạm giao thông")]
    ),
    
    RelationshipType.QUAN_LY: RelationshipTypeInfo(
        type=RelationshipType.QUAN_LY,
        name_vi="Quản lý",
        description="Cơ quan nhà nước quản lý đối tượng",
        source_types=["CO_QUAN_NHA_NUOC"],
        target_types=["LINH_VUC", "TAI_SAN", "TO_CHUC", "CA_NHAN"],
        keywords=["quản lý", "có thẩm quyền", "phụ trách"],
        examples=[
            ("Bộ Tài nguyên", "đất đai"),
            ("UBND tỉnh", "dự án đầu tư")
        ]
    ),
    
    RelationshipType.BAN_HANH: RelationshipTypeInfo(
        type=RelationshipType.BAN_HANH,
        name_vi="Ban hành",
        description="Cơ quan ban hành văn bản pháp luật",
        source_types=["CO_QUAN_NHA_NUOC"],
        target_types=["VAN_BAN_QUY_PHAM"],
        keywords=["ban hành", "công bố", "ký ban hành"],
        examples=[
            ("Quốc hội", "Luật Đất đai"),
            ("Chính phủ", "Nghị định 100/2019")
        ]
    ),
    
    RelationshipType.CAP_PHEP: RelationshipTypeInfo(
        type=RelationshipType.CAP_PHEP,
        name_vi="Cấp phép",
        description="Cơ quan cấp giấy phép, giấy chứng nhận",
        source_types=["CO_QUAN_NHA_NUOC"],
        target_types=["GIAY_TO_PHAP_LY"],
        keywords=["cấp", "cấp phép", "cấp giấy phép", "cấp chứng nhận"],
        examples=[
            ("Sở Kế hoạch", "giấy phép kinh doanh"),
            ("UBND", "giấy chứng nhận quyền sử dụng đất")
        ]
    ),
    
    # === 4. QUAN HỆ ĐIỀU KIỆN-KẾT QUẢ ===
    RelationshipType.YEU_CAU_DIEU_KIEN: RelationshipTypeInfo(
        type=RelationshipType.YEU_CAU_DIEU_KIEN,
        name_vi="Yêu cầu điều kiện",
        description="Hành vi/quyền yêu cầu phải đáp ứng điều kiện",
        source_types=["HANH_VI_HOP_PHAP", "QUYEN"],
        target_types=["DIEU_KIEN", "TIEU_CHUAN"],
        keywords=["phải có", "phải đáp ứng", "điều kiện", "yêu cầu"],
        examples=[
            ("đăng ký kinh doanh", "có vốn điều lệ tối thiểu"),
            ("được cấp bằng lái xe", "đủ 18 tuổi")
        ]
    ),
    
    RelationshipType.TRONG_THOI_HAN: RelationshipTypeInfo(
        type=RelationshipType.TRONG_THOI_HAN,
        name_vi="Trong thời hạn",
        description="Hành vi phải thực hiện trong thời hạn quy định",
        source_types=["HANH_VI_HOP_PHAP", "NGHIA_VU"],
        target_types=["THOI_HAN"],
        keywords=["trong thời hạn", "trong vòng", "trước ngày", "không quá"],
        examples=[
            ("nộp hồ sơ", "trong thời hạn 30 ngày"),
            ("khiếu nại", "trong vòng 90 ngày")
        ]
    ),
    
    RelationshipType.AP_DUNG_TRONG: RelationshipTypeInfo(
        type=RelationshipType.AP_DUNG_TRONG,
        name_vi="Áp dụng trong",
        description="Quy định áp dụng trong lĩnh vực cụ thể",
        source_types=["VAN_BAN_QUY_PHAM", "DIEU_KHOAN"],
        target_types=["LINH_VUC"],
        keywords=["trong lĩnh vực", "về", "điều chỉnh", "áp dụng cho"],
        examples=[
            ("Nghị định 100/2019", "giao thông đường bộ"),
            ("Luật Thuế", "lĩnh vực thuế")
        ]
    ),
    
    RelationshipType.DOI_VOI: RelationshipTypeInfo(
        type=RelationshipType.DOI_VOI,
        name_vi="Đối với",
        description="Quy định áp dụng đối với loại chủ thể cụ thể",
        source_types=["VAN_BAN_QUY_PHAM", "DIEU_KHOAN", "HINH_PHAT"],
        target_types=["CA_NHAN", "TO_CHUC", "CO_QUAN_NHA_NUOC"],
        keywords=["đối với", "áp dụng cho", "dành cho"],
        examples=[
            ("mức phạt", "cá nhân"),
            ("quy định", "doanh nghiệp")
        ]
    ),
    
    RelationshipType.LIEN_QUAN_DEN: RelationshipTypeInfo(
        type=RelationshipType.LIEN_QUAN_DEN,
        name_vi="Liên quan đến",
        description="Quy định liên quan đến đối tượng/tài sản",
        source_types=["DIEU_KHOAN", "HANH_VI_HOP_PHAP", "HANH_VI_VI_PHAM"],
        target_types=["TAI_SAN", "GIAY_TO_PHAP_LY"],
        keywords=["liên quan đến", "về", "đối với", "trong việc"],
        examples=[
            ("vi phạm", "đất đai"),
            ("quy định", "giấy phép kinh doanh")
        ]
    ),
    
    # === 5. QUAN HỆ CHẾ TÀI ===
    RelationshipType.VI_PHAM_BI_PHAT: RelationshipTypeInfo(
        type=RelationshipType.VI_PHAM_BI_PHAT,
        name_vi="Vi phạm bị phạt",
        description="Hành vi vi phạm bị xử phạt",
        source_types=["HANH_VI_VI_PHAM"],
        target_types=["HINH_PHAT"],
        keywords=["bị phạt", "bị xử phạt", "phạt tiền", "bị cảnh cáo"],
        examples=[
            ("vượt đèn đỏ", "phạt tiền từ 4 đến 6 triệu"),
            ("không đội mũ bảo hiểm", "phạt tiền 200.000 - 400.000")
        ]
    ),
    
    RelationshipType.AP_DUNG_CHE_TAI: RelationshipTypeInfo(
        type=RelationshipType.AP_DUNG_CHE_TAI,
        name_vi="Áp dụng chế tài",
        description="Áp dụng chế tài cho hành vi vi phạm",
        source_types=["HINH_PHAT", "BIEN_PHAP_XU_LY"],
        target_types=["HANH_VI_VI_PHAM"],
        keywords=["áp dụng", "xử phạt", "bị áp dụng"],
        examples=[
            ("tước giấy phép lái xe", "điều khiển xe khi say rượu"),
            ("phạt tiền", "vi phạm quy định về thuế")
        ]
    ),
    
    RelationshipType.BUOC_KHAC_PHUC: RelationshipTypeInfo(
        type=RelationshipType.BUOC_KHAC_PHUC,
        name_vi="Buộc khắc phục",
        description="Buộc thực hiện biện pháp khắc phục hậu quả",
        source_types=["HANH_VI_VI_PHAM"],
        target_types=["BIEN_PHAP_XU_LY"],
        keywords=["buộc", "buộc khắc phục", "buộc tháo dỡ", "buộc khôi phục"],
        examples=[
            ("xây dựng trái phép", "buộc tháo dỡ công trình"),
            ("lấn chiếm đất", "buộc trả lại đất")
        ]
    ),
    
    RelationshipType.MUC_PHAT: RelationshipTypeInfo(
        type=RelationshipType.MUC_PHAT,
        name_vi="Mức phạt",
        description="Mức phạt cụ thể cho hành vi vi phạm",
        source_types=["HANH_VI_VI_PHAM"],
        target_types=["HINH_PHAT"],
        keywords=[
            "phạt tiền từ", "mức phạt", "đến", "triệu đồng",
            "phạt từ", "bị phạt"
        ],
        examples=[
            ("không chấp hành hiệu lệnh", "phạt tiền từ 4.000.000 đến 6.000.000 đồng")
        ]
    ),
}


def get_relationship_type_names() -> List[str]:
    """Lấy danh sách tên các Relationship Types"""
    return [r.value for r in RelationshipType]


def get_relationship_type_descriptions() -> str:
    """Tạo mô tả các Relationship Types cho prompt"""
    descriptions = []
    for rel_type, info in LEGAL_RELATIONSHIP_TYPES.items():
        descriptions.append(
            f"- {info.type.value}: {info.description}"
        )
    return "\n".join(descriptions)


def get_valid_relationship_pairs() -> Dict[str, List[Tuple[str, str]]]:
    """Lấy danh sách các cặp (source_type, target_type) hợp lệ cho mỗi relationship"""
    result = {}
    for rel_type, info in LEGAL_RELATIONSHIP_TYPES.items():
        pairs = []
        for src in info.source_types:
            for tgt in info.target_types:
                pairs.append((src, tgt))
        result[rel_type.value] = pairs
    return result


def get_relationship_keywords() -> Dict[str, List[str]]:
    """Lấy dictionary keywords để nhận dạng Relationship Type"""
    return {
        rel_type.value: info.keywords
        for rel_type, info in LEGAL_RELATIONSHIP_TYPES.items()
    }


if __name__ == "__main__":
    # Test
    print("=" * 60)
    print("LEGAL RELATIONSHIP TYPES")
    print("=" * 60)
    print(f"Tổng số Relationship Types: {len(RelationshipType)}")
    print()
    
    # Group by category
    categories = {
        "CẤU TRÚC": ["THUOC_VAN_BAN", "THUOC_CHUONG", "THUOC_MUC", "CO_KHOAN", "CO_DIEM"],
        "THAM CHIẾU": ["THAM_CHIEU", "HUONG_DAN", "SUA_DOI", "BO_SUNG", "THAY_THE", "BAI_BO"],
        "CHỦ THỂ-HÀNH VI": ["THUC_HIEN", "CO_QUYEN", "CO_NGHIA_VU", "CHIU_TRACH_NHIEM", "QUAN_LY", "BAN_HANH", "CAP_PHEP"],
        "ĐIỀU KIỆN-KẾT QUẢ": ["YEU_CAU_DIEU_KIEN", "TRONG_THOI_HAN", "AP_DUNG_TRONG", "DOI_VOI", "LIEN_QUAN_DEN"],
        "CHẾ TÀI": ["VI_PHAM_BI_PHAT", "AP_DUNG_CHE_TAI", "BUOC_KHAC_PHUC", "MUC_PHAT"]
    }
    
    for cat_name, rel_names in categories.items():
        print(f"\n--- {cat_name} ---")
        for name in rel_names:
            rel_type = RelationshipType(name)
            info = LEGAL_RELATIONSHIP_TYPES[rel_type]
            print(f"  {name}: {info.description}")
