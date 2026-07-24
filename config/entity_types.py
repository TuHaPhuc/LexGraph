"""
Entity Types cho Legal Knowledge Graph Extraction
==================================================
Định nghĩa 18 loại Entity chuyên biệt cho văn bản pháp luật Việt Nam.

Cấu trúc phân cấp:
1. CHỦ THỂ PHÁP LÝ (Legal Subjects) - 4 loại
2. VĂN BẢN & GIẤY TỜ (Legal Documents) - 3 loại  
3. HÀNH VI PHÁP LÝ (Legal Actions) - 4 loại
4. CHẾ TÀI & XỬ PHẠT (Sanctions) - 2 loại
5. ĐIỀU KIỆN & TIÊU CHUẨN (Conditions) - 3 loại
6. ĐỐI TƯỢNG & KHÁCH THỂ (Objects) - 2 loại
"""

import json
import os
from pathlib import Path
from enum import Enum
from dataclasses import dataclass
from typing import List, Dict, Set
import logging

logger = logging.getLogger(__name__)


class EntityType(str, Enum):
    """Enum định nghĩa các loại Entity trong domain pháp luật Việt Nam"""
    
    # === 1. CHỦ THỂ PHÁP LÝ (Legal Subjects) ===
    CA_NHAN = "CA_NHAN"                      # Cá nhân, công dân, người lao động
    TO_CHUC = "TO_CHUC"                      # Tổ chức, doanh nghiệp, công ty
    CO_QUAN_NHA_NUOC = "CO_QUAN_NHA_NUOC"    # Cơ quan nhà nước (Bộ, UBND, Sở...)
    HO_GIA_DINH = "HO_GIA_DINH"              # Hộ gia đình, cộng đồng dân cư
    
    # === 2. VĂN BẢN & GIẤY TỜ (Legal Documents) ===
    VAN_BAN_QUY_PHAM = "VAN_BAN_QUY_PHAM"    # Luật, Nghị định, Thông tư, Quyết định
    GIAY_TO_PHAP_LY = "GIAY_TO_PHAP_LY"      # Giấy phép, giấy chứng nhận, hợp đồng
    DIEU_KHOAN = "DIEU_KHOAN"                # Điều, khoản, điểm trong văn bản
    
    # === 3. HÀNH VI PHÁP LÝ (Legal Actions) ===
    HANH_VI_HOP_PHAP = "HANH_VI_HOP_PHAP"    # Hành vi được phép (đăng ký, nộp hồ sơ...)
    HANH_VI_VI_PHAM = "HANH_VI_VI_PHAM"      # Hành vi vi phạm (lấn chiếm, trốn thuế...)
    QUYEN = "QUYEN"                          # Quyền của chủ thể
    NGHIA_VU = "NGHIA_VU"                    # Nghĩa vụ của chủ thể
    
    # === 4. CHẾ TÀI & XỬ PHẠT (Sanctions) ===
    HINH_PHAT = "HINH_PHAT"                  # Hình phạt (phạt tiền, cảnh cáo, tù giam...)
    BIEN_PHAP_XU_LY = "BIEN_PHAP_XU_LY"      # Biện pháp khắc phục, thu hồi, buộc tháo dỡ
    
    # === 5. ĐIỀU KIỆN & TIÊU CHUẨN (Conditions) ===
    DIEU_KIEN = "DIEU_KIEN"                  # Điều kiện áp dụng, điều kiện hưởng
    TIEU_CHUAN = "TIEU_CHUAN"                # Tiêu chuẩn kỹ thuật, tiêu chuẩn pháp lý
    THOI_HAN = "THOI_HAN"                    # Thời hạn, thời hiệu, thời điểm
    
    # === 6. ĐỐI TƯỢNG & KHÁCH THỂ (Objects) ===
    TAI_SAN = "TAI_SAN"                      # Đất đai, nhà ở, tài sản, tiền
    LINH_VUC = "LINH_VUC"                    # Lĩnh vực điều chỉnh (giao thông, thuế, đất đai...)
    
    # === 7. BỐI CẢNH & NGỮ CẢNH (Context) ===
    DIA_DIEM = "DIA_DIEM"                    # Địa điểm, vùng lãnh thổ
    THOI_DIEM = "THOI_DIEM"                  # Thời điểm, ngày tháng cụ thể
    SU_KIEN = "SU_KIEN"                      # Sự kiện pháp lý, hành vi cụ thể


@dataclass
class EntityTypeInfo:
    """Thông tin chi tiết về một loại Entity"""
    type: EntityType
    name_vi: str           # Tên tiếng Việt
    description: str       # Mô tả chi tiết
    examples: List[str]    # Ví dụ cụ thể
    keywords: List[str]    # Từ khóa nhận dạng


# === DYNAMIC ENTITY TYPES ===
# File lưu các entity type được thêm tự động
DYNAMIC_TYPES_FILE = Path(__file__).parent / "dynamic_entity_types.json"

# Cache cho dynamic entity types
_dynamic_entity_types: Set[str] = set()


def load_dynamic_entity_types() -> Set[str]:
    """Load các entity type đã được thêm động từ file JSON"""
    global _dynamic_entity_types
    
    if not DYNAMIC_TYPES_FILE.exists():
        return set()
    
    try:
        with open(DYNAMIC_TYPES_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
            _dynamic_entity_types = set(data.get('entity_types', []))
            if _dynamic_entity_types:
                logger.info(f"Loaded {len(_dynamic_entity_types)} dynamic entity types: {_dynamic_entity_types}")
            return _dynamic_entity_types
    except Exception as e:
        logger.warning(f"Failed to load dynamic entity types: {e}")
        return set()


def save_dynamic_entity_types(entity_types: Set[str]):
    """Lưu dynamic entity types vào file JSON"""
    try:
        data = {
            'entity_types': sorted(list(entity_types)),
            'description': 'Entity types automatically discovered during extraction'
        }
        with open(DYNAMIC_TYPES_FILE, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        logger.info(f"Saved {len(entity_types)} dynamic entity types to {DYNAMIC_TYPES_FILE}")
    except Exception as e:
        logger.error(f"Failed to save dynamic entity types: {e}")


def register_entity_type(entity_type: str) -> bool:
    """
    Đăng ký entity type mới vào hệ thống.
    Tự động append vào file dynamic_entity_types.json
    
    Returns:
        True nếu thêm mới thành công, False nếu đã tồn tại
    """
    global _dynamic_entity_types
    
    # Check if already in enum
    if entity_type in [e.value for e in EntityType]:
        return False
    
    # Check if already in dynamic types
    if entity_type in _dynamic_entity_types:
        return False
    
    # Add to cache
    _dynamic_entity_types.add(entity_type)
    
    # Save to file
    save_dynamic_entity_types(_dynamic_entity_types)
    
    logger.info(f"✓ Registered new entity type: {entity_type}")
    return True


def is_valid_entity_type(entity_type: str) -> bool:
    """Check if entity type is valid (in enum or dynamic types)"""
    return (
        entity_type in [e.value for e in EntityType] or
        entity_type in _dynamic_entity_types
    )


def get_all_entity_types() -> List[str]:
    """Get all valid entity types (enum + dynamic)"""
    enum_types = [e.value for e in EntityType]
    return sorted(enum_types + list(_dynamic_entity_types))


# Load dynamic types on module import - will be overwritten by ContextRetriever._regenerate_dynamic_entity_types()
# on startup when the actual DB is connected
_initial_types = load_dynamic_entity_types()
if _initial_types:
    logger.info(f"⚠️ Loaded cached entity types (will be regenerated from current DB on init)")


# Dictionary chứa thông tin chi tiết của từng Entity Type
LEGAL_ENTITY_TYPES: Dict[EntityType, EntityTypeInfo] = {
    
    # === 1. CHỦ THỂ PHÁP LÝ ===
    EntityType.CA_NHAN: EntityTypeInfo(
        type=EntityType.CA_NHAN,
        name_vi="Cá nhân",
        description="Cá nhân, công dân, người có quyền và nghĩa vụ theo quy định pháp luật",
        examples=[
            "người lao động", "người sử dụng lao động", "công dân Việt Nam",
            "người nước ngoài", "người khuyết tật", "trẻ em", "người cao tuổi",
            "chủ sở hữu", "người thuê", "người mua", "người bán",
            "người vi phạm", "người bị hại", "bên thuê", "bên cho thuê"
        ],
        keywords=[
            "người", "cá nhân", "công dân", "chủ", "bên", "ai", "mọi người",
            "người lao động", "người sử dụng", "người có", "người được"
        ]
    ),
    
    EntityType.TO_CHUC: EntityTypeInfo(
        type=EntityType.TO_CHUC,
        name_vi="Tổ chức",
        description="Tổ chức, pháp nhân, doanh nghiệp có tư cách pháp nhân",
        examples=[
            "doanh nghiệp", "công ty", "hợp tác xã", "tổ chức xã hội",
            "tổ chức kinh tế", "tổ chức tín dụng", "ngân hàng",
            "công ty TNHH", "công ty cổ phần", "doanh nghiệp tư nhân",
            "tổ chức nước ngoài", "chi nhánh", "văn phòng đại diện"
        ],
        keywords=[
            "tổ chức", "doanh nghiệp", "công ty", "pháp nhân", "đơn vị",
            "cơ sở", "hợp tác xã", "ngân hàng", "tổ chức tín dụng"
        ]
    ),
    
    EntityType.CO_QUAN_NHA_NUOC: EntityTypeInfo(
        type=EntityType.CO_QUAN_NHA_NUOC,
        name_vi="Cơ quan nhà nước",
        description="Cơ quan nhà nước có thẩm quyền quản lý, ban hành, thực thi pháp luật",
        examples=[
            "Bộ Tài chính", "Bộ Công an", "Bộ Lao động", "Bộ Tài nguyên",
            "UBND tỉnh", "UBND huyện", "UBND xã", "Sở Tài nguyên",
            "Cục Thuế", "Chi cục Thuế", "Công an", "Thanh tra",
            "Tòa án", "Viện kiểm sát", "Quốc hội", "Chính phủ"
        ],
        keywords=[
            "Bộ", "UBND", "Sở", "Cục", "Chi cục", "Phòng", "Ban",
            "cơ quan", "cơ quan có thẩm quyền", "cơ quan nhà nước",
            "Chính phủ", "Quốc hội", "Tòa án", "Viện kiểm sát"
        ]
    ),
    
    EntityType.HO_GIA_DINH: EntityTypeInfo(
        type=EntityType.HO_GIA_DINH,
        name_vi="Hộ gia đình",
        description="Hộ gia đình, cộng đồng dân cư, nhóm cá nhân có quan hệ pháp lý",
        examples=[
            "hộ gia đình", "cộng đồng dân cư", "thôn", "tổ dân phố",
            "hộ kinh doanh", "hộ nông dân", "hộ nghèo"
        ],
        keywords=[
            "hộ gia đình", "hộ", "cộng đồng", "thôn", "tổ dân phố"
        ]
    ),
    
    # === 2. VĂN BẢN & GIẤY TỜ ===
    EntityType.VAN_BAN_QUY_PHAM: EntityTypeInfo(
        type=EntityType.VAN_BAN_QUY_PHAM,
        name_vi="Văn bản quy phạm pháp luật",
        description="Văn bản quy phạm pháp luật do cơ quan có thẩm quyền ban hành",
        examples=[
            "Luật Đất đai", "Luật Lao động", "Nghị định 100/2019/NĐ-CP",
            "Thông tư 35/2019/TT-BTC", "Quyết định", "Nghị quyết",
            "Bộ luật Hình sự", "Bộ luật Dân sự", "Bộ luật Lao động"
        ],
        keywords=[
            "Luật", "Nghị định", "Thông tư", "Quyết định", "Nghị quyết",
            "Bộ luật", "Pháp lệnh", "theo quy định tại", "căn cứ"
        ]
    ),
    
    EntityType.GIAY_TO_PHAP_LY: EntityTypeInfo(
        type=EntityType.GIAY_TO_PHAP_LY,
        name_vi="Giấy tờ pháp lý",
        description="Giấy tờ, tài liệu có giá trị pháp lý",
        examples=[
            "giấy phép kinh doanh", "giấy chứng nhận quyền sử dụng đất",
            "hợp đồng lao động", "hợp đồng thuê", "giấy phép lái xe",
            "chứng minh nhân dân", "căn cước công dân", "hộ chiếu",
            "giấy khai sinh", "giấy đăng ký kết hôn", "sổ hộ khẩu"
        ],
        keywords=[
            "giấy phép", "giấy chứng nhận", "hợp đồng", "chứng chỉ",
            "giấy tờ", "văn bằng", "chứng minh", "căn cước", "sổ"
        ]
    ),
    
    EntityType.DIEU_KHOAN: EntityTypeInfo(
        type=EntityType.DIEU_KHOAN,
        name_vi="Điều khoản",
        description="Điều, khoản, điểm cụ thể trong văn bản pháp luật",
        examples=[
            "Điều 5", "khoản 2 Điều 10", "điểm a khoản 1",
            "Chương II", "Mục 3", "Phần thứ hai"
        ],
        keywords=[
            "Điều", "khoản", "điểm", "Chương", "Mục", "Phần",
            "theo Điều", "tại khoản", "quy định tại"
        ]
    ),
    
    # === 3. HÀNH VI PHÁP LÝ ===
    EntityType.HANH_VI_HOP_PHAP: EntityTypeInfo(
        type=EntityType.HANH_VI_HOP_PHAP,
        name_vi="Hành vi hợp pháp",
        description="Hành vi, hoạt động được pháp luật cho phép hoặc khuyến khích",
        examples=[
            "đăng ký kinh doanh", "nộp hồ sơ", "kê khai thuế",
            "ký hợp đồng", "thanh toán", "bồi thường", "khiếu nại",
            "tố cáo", "yêu cầu", "đề nghị", "xin cấp phép"
        ],
        keywords=[
            "được", "có quyền", "được phép", "phải", "cần", "nên",
            "đăng ký", "nộp", "kê khai", "thanh toán", "thực hiện"
        ]
    ),
    
    EntityType.HANH_VI_VI_PHAM: EntityTypeInfo(
        type=EntityType.HANH_VI_VI_PHAM,
        name_vi="Hành vi vi phạm",
        description="Hành vi vi phạm pháp luật, bị cấm hoặc bị xử phạt",
        examples=[
            "lấn chiếm đất", "trốn thuế", "gian lận", "lừa đảo",
            "vi phạm giao thông", "không đội mũ bảo hiểm",
            "điều khiển xe khi say rượu", "vượt đèn đỏ",
            "không có giấy phép", "kinh doanh trái phép"
        ],
        keywords=[
            "vi phạm", "cấm", "không được", "trái phép", "bất hợp pháp",
            "gian lận", "trốn", "lấn chiếm", "chiếm đoạt", "lừa đảo"
        ]
    ),
    
    EntityType.QUYEN: EntityTypeInfo(
        type=EntityType.QUYEN,
        name_vi="Quyền",
        description="Quyền của chủ thể được pháp luật công nhận và bảo vệ",
        examples=[
            "quyền sở hữu", "quyền sử dụng đất", "quyền lao động",
            "quyền khiếu nại", "quyền tố cáo", "quyền được bảo vệ",
            "quyền thừa kế", "quyền được giáo dục", "quyền bầu cử"
        ],
        keywords=[
            "quyền", "có quyền", "được quyền", "quyền lợi",
            "quyền hạn", "thẩm quyền"
        ]
    ),
    
    EntityType.NGHIA_VU: EntityTypeInfo(
        type=EntityType.NGHIA_VU,
        name_vi="Nghĩa vụ",
        description="Nghĩa vụ, trách nhiệm của chủ thể theo quy định pháp luật",
        examples=[
            "nghĩa vụ nộp thuế", "nghĩa vụ quân sự", "nghĩa vụ bồi thường",
            "trách nhiệm báo cáo", "trách nhiệm bảo mật",
            "nghĩa vụ đóng bảo hiểm", "nghĩa vụ nuôi dưỡng"
        ],
        keywords=[
            "nghĩa vụ", "trách nhiệm", "phải", "bắt buộc", "có nghĩa vụ",
            "chịu trách nhiệm", "có trách nhiệm"
        ]
    ),
    
    # === 4. CHẾ TÀI & XỬ PHẠT ===
    EntityType.HINH_PHAT: EntityTypeInfo(
        type=EntityType.HINH_PHAT,
        name_vi="Hình phạt",
        description="Hình phạt, chế tài xử phạt hành chính hoặc hình sự",
        examples=[
            "phạt tiền", "cảnh cáo", "tước quyền sử dụng giấy phép",
            "phạt tù", "cải tạo không giam giữ", "trục xuất",
            "phạt tiền từ 1.000.000 đến 2.000.000 đồng"
        ],
        keywords=[
            "phạt", "phạt tiền", "cảnh cáo", "tước", "đình chỉ",
            "phạt tù", "xử phạt", "bị phạt"
        ]
    ),
    
    EntityType.BIEN_PHAP_XU_LY: EntityTypeInfo(
        type=EntityType.BIEN_PHAP_XU_LY,
        name_vi="Biện pháp xử lý",
        description="Biện pháp khắc phục hậu quả, xử lý vi phạm",
        examples=[
            "thu hồi đất", "buộc tháo dỡ công trình", "buộc khôi phục",
            "tịch thu tang vật", "buộc nộp lại số tiền", "đình chỉ hoạt động",
            "buộc cải chính", "buộc xin lỗi công khai"
        ],
        keywords=[
            "buộc", "thu hồi", "tịch thu", "đình chỉ", "tháo dỡ",
            "khôi phục", "khắc phục", "biện pháp"
        ]
    ),
    
    # === 5. ĐIỀU KIỆN & TIÊU CHUẨN ===
    EntityType.DIEU_KIEN: EntityTypeInfo(
        type=EntityType.DIEU_KIEN,
        name_vi="Điều kiện",
        description="Điều kiện áp dụng, điều kiện để hưởng quyền hoặc thực hiện nghĩa vụ",
        examples=[
            "đủ 18 tuổi", "có năng lực hành vi dân sự", "có hộ khẩu thường trú",
            "không có tiền án tiền sự", "có bằng đại học", "có kinh nghiệm 3 năm",
            "có vốn điều lệ tối thiểu", "được sự đồng ý của cơ quan có thẩm quyền"
        ],
        keywords=[
            "điều kiện", "nếu", "khi", "trong trường hợp", "đủ",
            "phải có", "phải đáp ứng", "yêu cầu"
        ]
    ),
    
    EntityType.TIEU_CHUAN: EntityTypeInfo(
        type=EntityType.TIEU_CHUAN,
        name_vi="Tiêu chuẩn",
        description="Tiêu chuẩn kỹ thuật, tiêu chuẩn pháp lý phải đáp ứng",
        examples=[
            "tiêu chuẩn Việt Nam", "quy chuẩn kỹ thuật", "tiêu chuẩn ISO",
            "tiêu chuẩn an toàn", "tiêu chuẩn môi trường",
            "tiêu chuẩn vệ sinh an toàn thực phẩm"
        ],
        keywords=[
            "tiêu chuẩn", "quy chuẩn", "chuẩn", "định mức", "chỉ tiêu"
        ]
    ),
    
    EntityType.THOI_HAN: EntityTypeInfo(
        type=EntityType.THOI_HAN,
        name_vi="Thời hạn",
        description="Thời hạn, thời hiệu, khoảng thời gian theo quy định",
        examples=[
            "trong thời hạn 30 ngày", "không quá 15 ngày làm việc",
            "thời hiệu xử phạt là 2 năm", "trong vòng 24 giờ",
            "trước ngày 31/12 hàng năm", "từ ngày 01/7/2025"
        ],
        keywords=[
            "thời hạn", "thời hiệu", "trong vòng", "trước ngày", "sau",
            "kể từ ngày", "trong thời gian", "ngày", "tháng", "năm"
        ]
    ),
    
    # === 6. ĐỐI TƯỢNG & KHÁCH THỂ ===
    EntityType.TAI_SAN: EntityTypeInfo(
        type=EntityType.TAI_SAN,
        name_vi="Tài sản",
        description="Tài sản, vật, tiền, giá trị vật chất",
        examples=[
            "đất đai", "nhà ở", "công trình xây dựng", "xe cơ giới",
            "tiền", "cổ phiếu", "trái phiếu", "tài sản cố định",
            "hàng hóa", "máy móc thiết bị", "phương tiện giao thông"
        ],
        keywords=[
            "tài sản", "đất", "nhà", "xe", "tiền", "công trình",
            "phương tiện", "hàng hóa", "thiết bị", "vật"
        ]
    ),
    
    EntityType.LINH_VUC: EntityTypeInfo(
        type=EntityType.LINH_VUC,
        name_vi="Lĩnh vực",
        description="Lĩnh vực, ngành, phạm vi điều chỉnh của pháp luật",
        examples=[
            "giao thông đường bộ", "thuế", "đất đai", "lao động",
            "môi trường", "xây dựng", "tài chính", "ngân hàng",
            "y tế", "giáo dục", "an ninh trật tự"
        ],
        keywords=[
            "lĩnh vực", "ngành", "trong lĩnh vực", "về", "liên quan đến"
        ]
    ),
}


def get_entity_type_names() -> List[str]:
    """Lấy danh sách tên các Entity Types"""
    return [e.value for e in EntityType]


def get_entity_type_descriptions() -> str:
    """Tạo mô tả các Entity Types cho prompt"""
    descriptions = []
    for entity_type, info in LEGAL_ENTITY_TYPES.items():
        examples_str = ", ".join(info.examples[:5])
        descriptions.append(
            f"- {info.type.value}: {info.description}. Ví dụ: {examples_str}"
        )
    return "\n".join(descriptions)


def get_entity_keywords_dict() -> Dict[str, List[str]]:
    """Lấy dictionary keywords để nhận dạng Entity Type"""
    return {
        entity_type.value: info.keywords 
        for entity_type, info in LEGAL_ENTITY_TYPES.items()
    }


if __name__ == "__main__":
    # Test
    print("=" * 60)
    print("LEGAL ENTITY TYPES")
    print("=" * 60)
    print(f"Tổng số Entity Types: {len(EntityType)}")
    print()
    print(get_entity_type_descriptions())
