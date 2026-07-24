#!/usr/bin/env python3
"""
Neo4j Browser Styling Guide
============================
Hướng dẫn cấu hình màu sắc cho Neo4j Browser.

Cách 1: Import GraSS file (Khuyến nghị)
-----------------------------------------
1. Mở Neo4j Browser: http://localhost:7474
2. Click biểu tượng ⚙️ (Settings) ở cột sidebar bên trái
3. Kéo xuống phần cuối, tìm nút "Import GraSS"
   - Hoặc: Click vào khung Graph Visualization → Click icon ☰ phía trên bên phải → "Export/Import GraSS"
4. Chọn file: config/neo4j_browser_style.grass
5. Styling sẽ được áp dụng ngay lập tức

Cách 2: Sử dụng Cypher commands
---------------------------------
Chạy các lệnh sau trong Neo4j Browser console:

Bước 1 - Xem tất cả node labels có trong database:
    CALL db.labels() YIELD label RETURN label ORDER BY label

Bước 2 - Click vào node label ở sidebar trái để hiện 25 nodes
Bước 3 - Click vào 1 node → Panel phía dưới hiện thông tin node
Bước 4 - Click vào vòng tròn màu ở góc trên → Chọn màu/size/caption

Cách 3: Paste GraSS vào Browser console
-----------------------------------------
1. Trong Neo4j Browser, gõ :style
2. Click "Export" để backup style hiện tại (nếu muốn)
3. Click "Reset" để xóa style cũ
4. Click vùng text area xuất hiện
5. Paste nội dung từ file config/neo4j_browser_style.grass
6. Click "Update" hoặc "Apply"

Bảng màu cho Visual Reference:
================================

📌 STRUCTURAL NODES (Document Hierarchy):
  VAN_BAN_GOC      → #FF6B6B  (Đỏ đậm, to nhất 80px) - Văn bản gốc
  VAN_BAN_QUY_PHAM → #FF8C42  (Cam đậm, 60px) - Văn bản quy phạm  
  CHUONG           → #FFD93D  (Vàng đậm, 55px) - Chương
  DIEU_KHOAN       → #6BCB77  (Xanh lá, 50px) - Điều khoản

👤 PEOPLE & ORGANIZATIONS (Blue shades):
  CA_NHAN          → #4ECDC4  (Xanh ngọc) - Cá nhân
  TO_CHUC          → #45B7D1  (Xanh dương nhạt) - Tổ chức
  CO_QUAN_NHA_NUOC → #2C73D2  (Xanh dương đậm, 60px) - Cơ quan nhà nước
  HO_GIA_DINH      → #96CEB4  (Xanh lá nhạt) - Hộ gia đình

⚖️ LEGAL CONCEPTS (Red/Green shades):
  HANH_VI_HOP_PHAP → #26DE81  (Xanh lá sáng) - Hành vi hợp pháp
  HANH_VI_VI_PHAM  → #FC5C65  (Đỏ hồng) - Hành vi vi phạm
  HINH_PHAT        → #EB3B5A  (Đỏ đậm) - Hình phạt
  BIEN_PHAP_XU_LY  → #FA8231  (Cam) - Biện pháp xử lý

📄 DOCUMENTS & STANDARDS (Purple shades):
  GIAY_TO_PHAP_LY  → #A55EEA  (Tím) - Giấy tờ pháp lý
  DIEU_KIEN        → #778BEB  (Tím nhạt) - Điều kiện
  TIEU_CHUAN       → #CF6A87  (Hồng tím) - Tiêu chuẩn

✅ RIGHTS & OBLIGATIONS (Green/Teal):
  QUYEN            → #20BF6B  (Xanh lá đậm) - Quyền
  NGHIA_VU         → #0FB9B1  (Teal) - Nghĩa vụ

🏷️ DOMAIN & CONTEXT (Yellow/Orange):
  LINH_VUC         → #F7B731  (Vàng) - Lĩnh vực
  DIA_DIEM         → #FD9644  (Cam nhạt) - Địa điểm
  TAI_SAN          → #FED330  (Vàng sáng) - Tài sản

⏰ TIME:
  THOI_HAN         → #2BCBBA  (Teal sáng) - Thời hạn
  THOI_DIEM        → #45AAF2  (Xanh dương sáng) - Thời điểm

📋 OTHER:
  SU_KIEN          → #D1D8E0  (Xám nhạt) - Sự kiện
  CHINH_SACH       → #FC427B  (Hồng đậm) - Chính sách
"""
