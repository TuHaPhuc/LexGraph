"""
Build PDF Page Index
====================
Script để tạo mapping từ điều luật → trang PDF với RANH GIỚI chính xác.

Phân biệt:
- Điều BẮT ĐẦU: "Điều 169. Tuổi nghỉ hưu" (có tiêu đề)
- Điều THAM CHIẾU: "theo quy định tại Điều 169" (không có tiêu đề)

Chỉ index điều BẮT ĐẦU và tính start_page, end_page.

Output: data/pdf-page-index.json

Usage:
    python scripts/build_pdf_page_index.py
"""

import json
import re
import os
from pathlib import Path
from pypdf import PdfReader
from dotenv import load_dotenv

load_dotenv()

# Configuration
PDF_DIR = Path('data/raw-pdf')
OUTPUT_FILE = Path('data/pdf-page-index.json')

# Pattern để tìm điều BẮT ĐẦU (có tiêu đề viết hoa sau dấu chấm)
# Ví dụ: "Điều 169. Tuổi nghỉ hưu" hoặc "Điều 5. Quyền của người lao động"
ARTICLE_START_PATTERN = re.compile(
    r'Điều\s+(\d+)\.\s+([A-ZÀÁẢÃẠĂẮẰẲẴẶÂẤẦẨẪẬĐÈÉẺẼẸÊẾỀỂỄỆÌÍỈĨỊÒÓỎÕỌÔỐỒỔỖỘƠỚỜỞỠỢÙÚỦŨỤƯỨỪỬỮỰỲÝỶỸỴ][^\n]{2,80})',
    re.UNICODE
)

# Pattern backup: Điều X. (có dấu chấm) - dùng khi không match được tiêu đề
ARTICLE_START_BACKUP = re.compile(
    r'(?:^|\n)\s*Điều\s+(\d+)\.\s',
    re.UNICODE | re.MULTILINE
)


def extract_law_number_from_filename(filename: str) -> str:
    """
    Extract law_number từ tên file PDF.
    
    Ví dụ:
    - "Bộ-luật-45-2019-QH14-Lao-dong-2019.pdf" → "45/2019/QH14"
    - "Nghị-định-145-2020-NĐ-CP-Dieu-kien-lao-dong-quan-he-lao-dong-2020.pdf" → "145/2020/NĐ-CP"
    - "Luật-59-2020-QH14-Doanh-nghiep-2020.pdf" → "59/2020/QH14"
    """
    # Remove .pdf extension
    name = filename.replace('.pdf', '')
    
    # Pattern: {Type}-{Number}-{Year}-{Issuer}-{...}
    # Bộ-luật-45-2019-QH14-...
    # Luật-59-2020-QH14-...
    # Nghị-định-145-2020-NĐ-CP-...
    # Thông-tư-09-2020-TT-BLĐTBXH-...
    
    patterns = [
        # Bộ luật VBHN: Bộ-luật-125-VBHN-VPQH (đặt trước để match trước)
        r'Bộ-luật-(\d+)-(VBHN-VPQH)',
        # Bộ luật: Bộ-luật-45-2019-QH14
        r'Bộ-luật-(\d+)-(\d{4})-(QH\d*)',
        # Luật: Luật-59-2020-QH14 hoặc Luật 61-2020-QH14 hoặc Luật-113-2025-QH
        r'Luật[- ](\d+)-(\d{4})-(QH\d*)',
        # Nghị định: Nghị-định-145-2020-NĐ-CP
        r'Nghị-định-(\d+)-(\d{4})-(NĐ-CP)',
        # Thông tư: Thông-tư-09-2020-TT-BLĐTBXH
        r'Thông-tư-(\d+)-(\d{4})-(TT-[A-ZĐĂÂÊÔƠƯÀÁẢÃẠ]+)',
        # Văn bản hợp nhất: Văn-bản-hợp-nhất-125-VBHN-VPQH
        r'Văn-bản-hợp-nhất-(\d+)-(VBHN-VPQH)',
    ]
    
    for pattern in patterns:
        match = re.search(pattern, name, re.IGNORECASE | re.UNICODE)
        if match:
            groups = match.groups()
            if len(groups) == 3:
                return f"{groups[0]}/{groups[1]}/{groups[2]}"
            elif len(groups) == 2:
                # Văn bản hợp nhất không có năm trong pattern
                return f"{groups[0]}/{groups[1]}"
    
    print(f"  ⚠️ Could not extract law_number from: {filename}")
    return filename.replace('.pdf', '')


def get_law_name_from_filename(filename: str) -> str:
    """Extract tên luật từ filename."""
    name = filename.replace('.pdf', '').replace('-', ' ')
    # Capitalize first letter of each word
    return name


def extract_article_starts_from_page(text: str) -> list:
    """
    Tìm các điều luật BẮT ĐẦU (có tiêu đề) trong text của một trang.
    Không tìm các tham chiếu như "theo Điều 169".
    
    Returns:
        list: [(article_number, title), ...] - Danh sách (số điều, tiêu đề)
    """
    results = []
    
    # Tìm với pattern chính (có tiêu đề đầy đủ)
    for match in ARTICLE_START_PATTERN.finditer(text):
        article_num = match.group(1)
        title = match.group(2).strip()
        # Cắt title nếu quá dài (lấy đến dấu xuống dòng hoặc 60 ký tự)
        if '\n' in title:
            title = title.split('\n')[0].strip()
        if len(title) > 60:
            title = title[:60] + "..."
        results.append((f"Điều {article_num}", title))
    
    # Nếu không tìm được với pattern chính, thử backup
    if not results:
        for match in ARTICLE_START_BACKUP.finditer(text):
            article_num = match.group(1)
            results.append((f"Điều {article_num}", ""))
    
    return results


def build_index_for_pdf(pdf_path: Path) -> dict:
    """
    Build index cho một file PDF với RANH GIỚI chính xác cho mỗi điều.
    
    Returns:
        dict: {
            "pdf_file": filename,
            "total_pages": int,
            "articles": {
                "Điều 1": {"start_page": 1, "end_page": 1, "title": "Phạm vi điều chỉnh"},
                ...
            }
        }
    """
    print(f"\n📄 Processing: {pdf_path.name}")
    
    try:
        reader = PdfReader(pdf_path)
        total_pages = len(reader.pages)
        print(f"   Total pages: {total_pages}")
        
        # Bước 1: Thu thập tất cả điều BẮT ĐẦU và trang của chúng
        article_starts = []  # [(article_name, page_num, title), ...]
        
        for page_num in range(total_pages):
            try:
                page = reader.pages[page_num]
                text = page.extract_text() or ""
                
                # Tìm các điều BẮT ĐẦU trên trang này
                found_articles = extract_article_starts_from_page(text)
                
                for article_name, title in found_articles:
                    # Chỉ thêm nếu chưa có (lấy lần xuất hiện đầu tiên)
                    existing = [a for a in article_starts if a[0] == article_name]
                    if not existing:
                        article_starts.append((article_name, page_num + 1, title))
                        
            except Exception as e:
                print(f"   ⚠️ Error reading page {page_num}: {e}")
                continue
        
        # Sắp xếp theo số điều
        def sort_key(item):
            match = re.search(r'Điều\s+(\d+)', item[0])
            return int(match.group(1)) if match else 0
        
        article_starts.sort(key=sort_key)
        
        # Bước 2: Tính end_page cho mỗi điều
        # end_page = start_page của điều tiếp theo (cùng trang nếu cùng trang, hoặc trang trước)
        articles = {}
        
        for i, (article_name, start_page, title) in enumerate(article_starts):
            # end_page là trang trước start_page của điều kế tiếp
            # Nếu không có điều kế tiếp, end_page = total_pages
            if i + 1 < len(article_starts):
                next_start = article_starts[i + 1][1]
                # Nếu điều kế tiếp cùng trang hoặc trang kế tiếp
                if next_start == start_page:
                    end_page = start_page
                else:
                    end_page = next_start  # Lấy cả trang có điều kế tiếp (có thể điều này tràn sang)
            else:
                # Điều cuối cùng: end = total_pages
                end_page = total_pages
            
            articles[article_name] = {
                "start_page": start_page,
                "end_page": end_page,
                "title": title
            }
        
        print(f"   Found {len(articles)} articles (with boundaries)")
        
        return {
            "pdf_file": pdf_path.name,
            "total_pages": total_pages,
            "articles": articles
        }
        
    except Exception as e:
        print(f"   ❌ Error processing {pdf_path.name}: {e}")
        return None


def main():
    """Main function to build the complete index."""
    print("=" * 60)
    print("📚 Building PDF Page Index (with Article Boundaries)")
    print("=" * 60)
    print(f"PDF Directory: {PDF_DIR.absolute()}")
    print(f"Output File: {OUTPUT_FILE.absolute()}")
    
    # Get all PDF files
    pdf_files = sorted(PDF_DIR.glob("*.pdf"))
    print(f"\nFound {len(pdf_files)} PDF files")
    
    if not pdf_files:
        print("❌ No PDF files found!")
        return
    
    # Build index
    index = {}
    
    for pdf_path in pdf_files:
        law_number = extract_law_number_from_filename(pdf_path.name)
        result = build_index_for_pdf(pdf_path)
        
        if result:
            index[law_number] = result
    
    # Save to JSON
    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    
    with open(OUTPUT_FILE, 'w', encoding='utf-8') as f:
        json.dump(index, f, ensure_ascii=False, indent=2)
    
    print("\n" + "=" * 60)
    print("✅ Index built successfully!")
    print(f"   Total laws indexed: {len(index)}")
    print(f"   Output: {OUTPUT_FILE}")
    
    # Print summary
    total_articles = sum(len(data["articles"]) for data in index.values())
    print(f"   Total articles found: {total_articles}")
    
    # Print sample
    print("\n📋 Sample entries:")
    for i, (law_num, data) in enumerate(list(index.items())[:3]):
        print(f"   {law_num}:")
        print(f"      PDF: {data['pdf_file']}")
        print(f"      Pages: {data['total_pages']}")
        print(f"      Articles: {len(data['articles'])}")
        sample_articles = list(data['articles'].items())[:3]
        for art, info in sample_articles:
            title = info.get('title', '')[:40]
            print(f"         {art}: pages {info['start_page']}-{info['end_page']} | {title}")


if __name__ == "__main__":
    main()
