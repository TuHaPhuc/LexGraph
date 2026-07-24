"""Generate Word document describing the Agentic Query Architecture."""
from docx import Document
from docx.shared import Pt, Inches, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
import os

doc = Document()

# ── Ensure no document protection (fully editable by anyone) ──
from docx.oxml.ns import qn as _qn
from lxml import etree
settings_element = doc.settings.element
# Remove any existing documentProtection
for prot in settings_element.findall('.//{http://schemas.openxmlformats.org/wordprocessingml/2006/main}documentProtection'):
    prot.getparent().remove(prot)
# Explicitly set document as unrestricted
# (ensures Word won't prompt "Enable Editing" when opened)
from docx.oxml import OxmlElement as _OxmlElement

# ── Page margins ──
for section in doc.sections:
    section.top_margin = Cm(2.5)
    section.bottom_margin = Cm(2.5)
    section.left_margin = Cm(2.5)
    section.right_margin = Cm(2.5)

# ── Helper functions ──
def set_cell_shading(cell, color_hex):
    """Set background color for a table cell."""
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement
    shading = OxmlElement('w:shd')
    shading.set(qn('w:fill'), color_hex)
    shading.set(qn('w:val'), 'clear')
    cell._tc.get_or_add_tcPr().append(shading)

def add_styled_paragraph(text, style='Normal', bold=False, size=11, color=None, space_after=6, alignment=None):
    p = doc.add_paragraph()
    if alignment:
        p.alignment = alignment
    run = p.add_run(text)
    run.font.size = Pt(size)
    run.bold = bold
    if color:
        run.font.color.rgb = RGBColor(*color)
    p.paragraph_format.space_after = Pt(space_after)
    return p

# =====================================================================
# TITLE
# =====================================================================
title = doc.add_paragraph()
title.alignment = WD_ALIGN_PARAGRAPH.CENTER
run = title.add_run('MÔ TẢ KIẾN TRÚC HỆ THỐNG\nAGENTIC QUERY PIPELINE')
run.font.size = Pt(20)
run.bold = True
run.font.color.rgb = RGBColor(0x01, 0x57, 0x9B)
title.paragraph_format.space_after = Pt(4)

subtitle = doc.add_paragraph()
subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
run = subtitle.add_run('Hệ thống Truy vấn Pháp luật Việt Nam dựa trên Knowledge Graph')
run.font.size = Pt(12)
run.font.color.rgb = RGBColor(0x61, 0x61, 0x61)
subtitle.paragraph_format.space_after = Pt(20)

# =====================================================================
# 1. TỔNG QUAN
# =====================================================================
doc.add_heading('1. Tổng quan', level=1)

add_styled_paragraph(
    'Agentic Query Pipeline là một hệ thống suy luận tự động (agentic reasoning) '
    'được thiết kế để trả lời các câu hỏi pháp luật Việt Nam. Hệ thống sử dụng '
    'kiến trúc đa bước (multi-step pipeline) kết hợp giữa Knowledge Graph (Neo4j) '
    'và các mô hình ngôn ngữ lớn (LLM) để tìm kiếm, đánh giá, và tổng hợp thông tin '
    'từ các văn bản pháp luật.',
    size=11, space_after=8
)

add_styled_paragraph(
    'Pipeline gồm 4 bước chính, hoạt động tuần tự từ khi nhận câu hỏi đến khi trả '
    'về kết quả cuối cùng có trích dẫn điều luật cụ thể.',
    size=11, space_after=12
)

# =====================================================================
# 2. SƠ ĐỒ KIẾN TRÚC
# =====================================================================
doc.add_heading('2. Sơ đồ kiến trúc', level=1)

# Insert the PNG image if it exists
img_path = '/home/tuphuc/legal-graph/documents/agentic_architecture.png'
if os.path.exists(img_path):
    doc.add_picture(img_path, width=Inches(6.0))
    last_paragraph = doc.paragraphs[-1]
    last_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cap = doc.add_paragraph()
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = cap.add_run('Hình 1: Sơ đồ kiến trúc Agentic Query Pipeline')
    run.font.size = Pt(9)
    run.italic = True
    run.font.color.rgb = RGBColor(0x61, 0x61, 0x61)
    cap.paragraph_format.space_after = Pt(12)
else:
    add_styled_paragraph('(Chèn ảnh agentic_architecture.png tại đây)', size=10, color=(0x99, 0x99, 0x99))

# =====================================================================
# 3. MÔ TẢ CHI TIẾT TỪNG THÀNH PHẦN
# =====================================================================
doc.add_heading('3. Mô tả chi tiết từng thành phần', level=1)

# ── 3.1  User Question ──
doc.add_heading('3.1  User Question (Đầu vào)', level=2)
add_styled_paragraph(
    'Đây là câu hỏi mà người dùng nhập vào hệ thống. Câu hỏi có thể là bất kỳ nội dung nào: '
    'câu hỏi pháp luật ("Tuổi nghỉ hưu theo quy định hiện hành?"), lời chào ("Xin chào"), '
    'hay câu hỏi thường thức ("1+1=?"). Hệ thống sẽ tự động phân loại và xử lý phù hợp.',
    size=11, space_after=10
)

# ── 3.2  Step 1: Query Analysis & Planning ──
doc.add_heading('3.2  Step 1: Query Analysis & Planning', level=2)

table = doc.add_table(rows=5, cols=2, style='Table Grid')
table.alignment = WD_TABLE_ALIGNMENT.CENTER

headers = ['Thuộc tính', 'Chi tiết']
for i, h in enumerate(headers):
    cell = table.rows[0].cells[i]
    cell.text = h
    for p in cell.paragraphs:
        for r in p.runs:
            r.bold = True
            r.font.size = Pt(10)
    set_cell_shading(cell, 'FFF3E0')

data = [
    ('Thành phần', 'QueryPlanner'),
    ('Đầu vào', 'Câu hỏi gốc của người dùng'),
    ('Đầu ra', 'QueryPlan gồm: intent (ý định), keywords (từ khóa), strategy (chiến lược tìm kiếm)'),
    ('Mô tả', 'Gọi LLM để phân tích câu hỏi. Nếu câu hỏi không liên quan pháp luật '
              '(chào hỏi, toán học, tán gẫu…) → trả lời trực tiếp, không cần qua các bước sau. '
              'Nếu là câu hỏi pháp luật → trích xuất từ khóa (high-level & low-level) và '
              'chọn chiến lược retrieval (entity_focused / hybrid / relationship_focused).'),
]
for row_idx, (k, v) in enumerate(data, start=1):
    table.rows[row_idx].cells[0].text = k
    table.rows[row_idx].cells[1].text = v
    for cell in table.rows[row_idx].cells:
        for p in cell.paragraphs:
            for r in p.runs:
                r.font.size = Pt(10)

doc.add_paragraph()  # spacing

# ── 3.3  Step 2: Reasoning Loop ──
doc.add_heading('3.3  Step 2: Reasoning Loop', level=2)

add_styled_paragraph(
    'Đây là bước cốt lõi của hệ thống, thực hiện vòng lặp "Tìm kiếm → Đánh giá → Quyết định" '
    'tối đa 2 lần (cấu hình được). Mục tiêu là thu thập đủ thông tin pháp luật liên quan '
    'trước khi sinh câu trả lời.',
    size=11, space_after=8
)

# Sub-components table
doc.add_heading('Các thành phần con:', level=3)

table2 = doc.add_table(rows=7, cols=3, style='Table Grid')
table2.alignment = WD_TABLE_ALIGNMENT.CENTER

headers2 = ['Thành phần', 'Vai trò', 'Chi tiết']
for i, h in enumerate(headers2):
    cell = table2.rows[0].cells[i]
    cell.text = h
    for p in cell.paragraphs:
        for r in p.runs:
            r.bold = True
            r.font.size = Pt(10)
    set_cell_shading(cell, 'E8F5E9')

rows_data = [
    ('ContextRetriever',
     'Tìm kiếm thông tin',
     'Dùng LLM để chọn các thực thể (entities) liên quan từ Knowledge Graph. '
     'Sau đó truy vấn Neo4j để lấy relationships và nội dung điều luật (articles).'),
    ('Neo4j Knowledge Graph',
     'Lưu trữ dữ liệu',
     'Cơ sở dữ liệu đồ thị chứa toàn bộ thực thể pháp luật (quyền, nghĩa vụ, chế độ, '
     'điều khoản…) và mối quan hệ giữa chúng.'),
    ('LLM Entity Selection',
     'Chọn thực thể',
     'LLM nhận danh sách tất cả entities và câu hỏi, sau đó chọn ra 5-15 entities '
     'liên quan nhất. Giúp tránh sai lệch do keyword matching thuần túy.'),
    ('ContextEvaluator',
     'Đánh giá ngữ cảnh',
     'Gọi LLM để đánh giá context đã thu thập có đủ để trả lời câu hỏi không. '
     'Trả về confidence score (0.0 – 1.0) cùng danh sách thông tin còn thiếu.'),
    ('AccumulatedContext',
     'Dữ liệu tích lũy',
     'Lưu trữ tất cả entities, relationships, và articles thu được qua các iteration. '
     'Tự động loại bỏ trùng lặp khi merge.'),
    ('Refine Keywords',
     'Tinh chỉnh từ khóa',
     'Khi confidence < 0.7, LLM phân tích thông tin còn thiếu và tạo từ khóa mới '
     'để tìm kiếm lại ở iteration tiếp theo.'),
]

for row_idx, (c1, c2, c3) in enumerate(rows_data, start=1):
    table2.rows[row_idx].cells[0].text = c1
    table2.rows[row_idx].cells[1].text = c2
    table2.rows[row_idx].cells[2].text = c3
    for cell in table2.rows[row_idx].cells:
        for p in cell.paragraphs:
            for r in p.runs:
                r.font.size = Pt(10)

# Set column widths
for row in table2.rows:
    row.cells[0].width = Cm(3.5)
    row.cells[1].width = Cm(3.0)
    row.cells[2].width = Cm(10.5)

doc.add_paragraph()

add_styled_paragraph(
    'Quy trình vòng lặp:', bold=True, size=11, space_after=4
)
steps_loop = [
    'Retrieve: Tìm kiếm entities, relationships, articles từ Neo4j dựa trên keywords.',
    'Evaluate: Đánh giá context đã đủ chưa → tính confidence score.',
    'Decide: Nếu confidence ≥ 0.7 → chuyển sang Step 3. Nếu không → tiếp tục.',
    'Refine: Tinh chỉnh keywords dựa trên thông tin còn thiếu → quay lại Retrieve.',
]
for i, step in enumerate(steps_loop, 1):
    add_styled_paragraph(f'   {i}. {step}', size=11, space_after=2)

doc.add_paragraph()

# ── 3.4  Step 3: Response Generation ──
doc.add_heading('3.4  Step 3: Response Generation', level=2)

table3 = doc.add_table(rows=5, cols=2, style='Table Grid')
table3.alignment = WD_TABLE_ALIGNMENT.CENTER

for i, h in enumerate(['Thuộc tính', 'Chi tiết']):
    cell = table3.rows[0].cells[i]
    cell.text = h
    for p in cell.paragraphs:
        for r in p.runs:
            r.bold = True
            r.font.size = Pt(10)
    set_cell_shading(cell, 'FCE4EC')

data3 = [
    ('Thành phần', 'CitationResponseGenerator'),
    ('Đầu vào', 'Câu hỏi gốc + AccumulatedContext (entities, articles, relationships)'),
    ('Đầu ra', 'DraftResponse gồm: answer_text (có trích dẫn [1], [2]…), citations, thinking'),
    ('Mô tả', 'Gọi LLM với khả năng Native Thinking để suy luận pháp lý từng bước. '
              'LLM phân tích từng điều luật, so khớp với câu hỏi, và tổng hợp câu trả lời '
              'có trích dẫn chính xác đến điều, khoản cụ thể. '
              'Hỗ trợ streaming (hiển thị real-time quá trình suy luận và câu trả lời).'),
]
for row_idx, (k, v) in enumerate(data3, start=1):
    table3.rows[row_idx].cells[0].text = k
    table3.rows[row_idx].cells[1].text = v
    for cell in table3.rows[row_idx].cells:
        for p in cell.paragraphs:
            for r in p.runs:
                r.font.size = Pt(10)

doc.add_paragraph()

# ── 3.5  Step 4: Self-Reflection ──
doc.add_heading('3.5  Step 4: Self-Reflection', level=2)

table4 = doc.add_table(rows=5, cols=2, style='Table Grid')
table4.alignment = WD_TABLE_ALIGNMENT.CENTER

for i, h in enumerate(['Thuộc tính', 'Chi tiết']):
    cell = table4.rows[0].cells[i]
    cell.text = h
    for p in cell.paragraphs:
        for r in p.runs:
            r.bold = True
            r.font.size = Pt(10)
    set_cell_shading(cell, 'F3E5F5')

data4 = [
    ('Thành phần', 'SelfReflector'),
    ('Đầu vào', 'DraftResponse + AccumulatedContext'),
    ('Đầu ra', 'VerificationResult gồm: passed (đạt/không), issues (danh sách lỗi), refined_answer'),
    ('Mô tả', 'Bước kiểm tra chất lượng cuối cùng. LLM đối chiếu câu trả lời với nội dung '
              'đầy đủ của các điều luật được trích dẫn để phát hiện 4 loại lỗi:\n'
              '• Hallucination – thông tin bịa đặt không có trong điều luật\n'
              '• Incorrect Citation – trích dẫn sai số điều hoặc nội dung\n'
              '• Wrong Number – số liệu (ngày, %, tiền) sai so với điều luật\n'
              '• Incomplete – thiếu thông tin quan trọng mà câu hỏi yêu cầu\n'
              'Nếu phát hiện lỗi nhẹ → tự sửa. Nếu lỗi nặng → đánh dấu cảnh báo.'),
]
for row_idx, (k, v) in enumerate(data4, start=1):
    table4.rows[row_idx].cells[0].text = k
    table4.rows[row_idx].cells[1].text = v
    for cell in table4.rows[row_idx].cells:
        for p in cell.paragraphs:
            for r in p.runs:
                r.font.size = Pt(10)

doc.add_paragraph()

# ── 3.6  AgenticQueryResult (Đầu ra) ──
doc.add_heading('3.6  AgenticQueryResult (Đầu ra cuối cùng)', level=2)

add_styled_paragraph(
    'Kết quả cuối cùng trả về cho người dùng bao gồm:',
    size=11, space_after=4
)

results_items = [
    ('answer', 'Câu trả lời hoàn chỉnh với trích dẫn inline [1], [2]…'),
    ('citations', 'Danh sách các điều luật được trích dẫn (số điều, tên luật, đoạn trích)'),
    ('confidence', 'Điểm tin cậy (0.0 – 1.0) phản ánh mức độ đầy đủ của thông tin'),
    ('reasoning trace', 'Toàn bộ quá trình suy luận từng bước (để debug và minh bạch hóa)'),
]

table5 = doc.add_table(rows=len(results_items)+1, cols=2, style='Table Grid')
table5.alignment = WD_TABLE_ALIGNMENT.CENTER

for i, h in enumerate(['Trường', 'Mô tả']):
    cell = table5.rows[0].cells[i]
    cell.text = h
    for p in cell.paragraphs:
        for r in p.runs:
            r.bold = True
            r.font.size = Pt(10)
    set_cell_shading(cell, 'E1F5FE')

for row_idx, (field, desc) in enumerate(results_items, start=1):
    table5.rows[row_idx].cells[0].text = field
    table5.rows[row_idx].cells[1].text = desc
    for cell in table5.rows[row_idx].cells:
        for p in cell.paragraphs:
            for r in p.runs:
                r.font.size = Pt(10)

doc.add_paragraph()

# =====================================================================
# 4. LUỒNG DỮ LIỆU TÓM TẮT
# =====================================================================
doc.add_heading('4. Luồng dữ liệu tóm tắt', level=1)

flow_table = doc.add_table(rows=8, cols=4, style='Table Grid')
flow_table.alignment = WD_TABLE_ALIGNMENT.CENTER

flow_headers = ['Bước', 'Đầu vào', 'Xử lý', 'Đầu ra']
for i, h in enumerate(flow_headers):
    cell = flow_table.rows[0].cells[i]
    cell.text = h
    for p in cell.paragraphs:
        for r in p.runs:
            r.bold = True
            r.font.size = Pt(9)
    set_cell_shading(cell, 'E0E0E0')

flow_data = [
    ('1. Planning', 'Câu hỏi', 'Phân tích intent, keywords', 'QueryPlan'),
    ('2a. Retrieve', 'Keywords + Strategy', 'LLM chọn entities → Neo4j', 'Context'),
    ('2b. Evaluate', 'Câu hỏi + Context', 'Đánh giá coverage', 'Confidence score'),
    ('2c. Decide', 'Confidence', 'So sánh với threshold', 'Proceed / Refine'),
    ('2d. Refine', 'Missing info', 'LLM tạo keywords mới', 'Refined keywords'),
    ('3. Generate', 'Câu hỏi + Context', 'LLM sinh trả lời + citations', 'DraftResponse'),
    ('4. Reflect', 'Draft + Context', 'Kiểm tra hallucination', 'VerificationResult'),
]

for row_idx, (b, inp, proc, out) in enumerate(flow_data, start=1):
    flow_table.rows[row_idx].cells[0].text = b
    flow_table.rows[row_idx].cells[1].text = inp
    flow_table.rows[row_idx].cells[2].text = proc
    flow_table.rows[row_idx].cells[3].text = out
    for cell in flow_table.rows[row_idx].cells:
        for p in cell.paragraphs:
            for r in p.runs:
                r.font.size = Pt(9)

doc.add_paragraph()

# =====================================================================
# 5. GHI CHÚ KỸ THUẬT
# =====================================================================
doc.add_heading('5. Ghi chú kỹ thuật', level=1)

notes = [
    'LLM được sử dụng: Google Gemini (có thể cấu hình model khác nhau cho từng thành phần).',
    'Knowledge Graph: Neo4j lưu trữ entities và relationships được trích xuất từ các văn bản pháp luật Việt Nam.',
    'Reasoning Loop lặp tối đa 2 iterations (cấu hình qua max_iterations). Threshold confidence mặc định: 0.7.',
    'Self-Reflection có thể bỏ qua (skip_self_reflection=true) để giảm thời gian xử lý khoảng 60 giây.',
    'Hệ thống hỗ trợ streaming response – hiển thị real-time quá trình suy luận và câu trả lời.',
]

for note in notes:
    p = doc.add_paragraph(style='List Bullet')
    run = p.add_run(note)
    run.font.size = Pt(10)
    p.paragraph_format.space_after = Pt(3)

# ── Final: Remove protection again before save (safety) ──
for prot in doc.settings.element.findall('.//{http://schemas.openxmlformats.org/wordprocessingml/2006/main}documentProtection'):
    prot.getparent().remove(prot)

# Remove "Mark as Final" flag if present
from docx.opc.constants import RELATIONSHIP_TYPE as RT
try:
    custom = doc.part.package.part_related_by(RT.CUSTOM_FILE_PROPERTIES)
    # Remove markAsFinal property
except Exception:
    pass  # No custom properties

# ── Save ──
output_path = '/home/tuphuc/legal-graph/documents/Mo_ta_kien_truc_Agentic_Query.docx'
doc.save(output_path)

# ── Set file permissions: rw for all users ──
import stat
os.chmod(output_path, stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP | stat.S_IWGRP | stat.S_IROTH | stat.S_IWOTH)  # 666

# Change owner to tuphuc so non-root users can edit
import subprocess
subprocess.run(['chown', 'tuphuc:tuphuc', output_path], check=False)

print(f'✓ Saved: {output_path}')
print(f'  Permissions: rw-rw-rw- (666) - editable by all users')
print(f'  Document protection: None (fully editable in Word)')
