"""
Reference Extractor cho Legal Knowledge Graph
=============================================
Trích xuất các tham chiếu chéo giữa các điều/khoản/điểm trong văn bản pháp luật.
"""

import re
import logging
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional, Tuple
from enum import Enum

logger = logging.getLogger(__name__)


class ReferenceType(str, Enum):
    """Loại tham chiếu"""
    DAN_CHIEU = "DAN_CHIEU"          # Dẫn chiếu: "theo quy định tại Điều X"
    AP_DUNG = "AP_DUNG"              # Áp dụng: "áp dụng Điều X"
    NGOAI_TRU = "NGOAI_TRU"          # Ngoại trừ: "trừ trường hợp quy định tại"
    THAM_KHAO = "THAM_KHAO"          # Tham khảo: "nêu tại Điều X"
    HUONG_DAN = "HUONG_DAN"          # Hướng dẫn: "hướng dẫn tại"
    SUA_DOI = "SUA_DOI"              # Sửa đổi: "được sửa đổi bởi"
    THAY_THE = "THAY_THE"            # Thay thế: "thay thế cho"


@dataclass
class LegalReference:
    """Cấu trúc dữ liệu cho một tham chiếu pháp luật"""
    source_article: str          # Điều nguồn (điều chứa tham chiếu)
    source_law: str              # Văn bản nguồn
    target_article: str          # Điều/khoản/điểm đích
    target_law: Optional[str]    # Văn bản đích (nếu tham chiếu ngoài)
    reference_type: ReferenceType
    context: str                 # Ngữ cảnh của tham chiếu
    raw_text: str                # Text gốc chứa tham chiếu
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "source_article": self.source_article,
            "source_law": self.source_law,
            "target_article": self.target_article,
            "target_law": self.target_law,
            "reference_type": self.reference_type.value,
            "context": self.context,
            "raw_text": self.raw_text,
        }
    
    @property
    def is_internal(self) -> bool:
        """Check if reference is internal (same document)"""
        return self.target_law is None or self.target_law == self.source_law


class ReferenceExtractor:
    """
    Trích xuất tham chiếu chéo từ văn bản pháp luật.
    Sử dụng regex patterns để tìm các tham chiếu.
    """
    
    # Regex patterns cho các loại tham chiếu
    PATTERNS = {
        # Pattern cho "Điều X" hoặc "điều X"
        "article": r"[Đđ]iều\s+(\d+[a-z]?)",
        
        # Pattern cho "khoản X"
        "clause": r"[Kk]hoản\s+(\d+[a-z]?)",
        
        # Pattern cho "điểm X" (thường là chữ cái)
        "point": r"[Đđ]iểm\s+([a-zđ])",
        
        # Pattern cho tham chiếu đầy đủ "khoản X Điều Y"
        "clause_article": r"[Kk]hoản\s+(\d+[a-z]?)\s+[Đđ]iều\s+(\d+[a-z]?)",
        
        # Pattern cho "điểm X khoản Y Điều Z"
        "full_reference": r"[Đđ]iểm\s+([a-zđ])\s+[Kk]hoản\s+(\d+[a-z]?)\s+[Đđ]iều\s+(\d+[a-z]?)",
        
        # Pattern cho văn bản khác: "Luật X", "Nghị định X", "Thông tư X"
        "external_law": r"(Luật|Nghị định|Thông tư|Bộ luật|Pháp lệnh|Quyết định)\s+([^,\.;\n]+?)(?:\s+số\s+[\d/\-]+)?",
        
        # Pattern cho số hiệu văn bản: "số 100/2019/NĐ-CP"
        "law_number": r"số\s+([\d]+[/\-][\d]+[/\-]?[\w\-]*)",
    }
    
    # Các cụm từ chỉ loại tham chiếu
    REFERENCE_INDICATORS = {
        ReferenceType.DAN_CHIEU: [
            "theo quy định tại",
            "quy định tại",
            "theo Điều",
            "căn cứ",
            "được quy định tại",
            "nêu tại",
        ],
        ReferenceType.AP_DUNG: [
            "áp dụng",
            "áp dụng theo",
            "thực hiện theo",
            "tuân theo",
        ],
        ReferenceType.NGOAI_TRU: [
            "trừ trường hợp",
            "ngoại trừ",
            "không áp dụng",
            "trừ khi",
        ],
        ReferenceType.HUONG_DAN: [
            "hướng dẫn tại",
            "hướng dẫn chi tiết tại",
            "theo hướng dẫn",
        ],
        ReferenceType.SUA_DOI: [
            "sửa đổi bởi",
            "được sửa đổi",
            "sửa đổi tại",
        ],
        ReferenceType.THAY_THE: [
            "thay thế",
            "thay thế bởi",
            "thay thế cho",
        ],
    }
    
    def __init__(self):
        # Compile regex patterns
        self.compiled_patterns = {
            name: re.compile(pattern, re.IGNORECASE | re.UNICODE)
            for name, pattern in self.PATTERNS.items()
        }
    
    def extract_references(
        self,
        article_content: str,
        article_number: str,
        law_name: str
    ) -> List[LegalReference]:
        """
        Extract all legal references from article content.
        
        Args:
            article_content: Content of the article
            article_number: Number of the source article (e.g., "Điều 5")
            law_name: Name of the source law
        
        Returns:
            List of LegalReference objects
        """
        references = []
        
        # Split content into sentences for context
        sentences = self._split_into_sentences(article_content)
        
        for sentence in sentences:
            # Extract references from each sentence
            refs = self._extract_from_sentence(sentence, article_number, law_name)
            references.extend(refs)
        
        # Remove duplicates
        references = self._deduplicate_references(references)
        
        return references
    
    def _split_into_sentences(self, text: str) -> List[str]:
        """Split text into sentences"""
        # Vietnamese sentence splitting
        # Split by common sentence endings, but be careful with abbreviations
        sentences = re.split(r'(?<=[.;:])\s+(?=[A-ZĐÀÁẢÃẠĂẰẮẲẴẶÂẦẤẨẪẬ])', text)
        return [s.strip() for s in sentences if s.strip()]
    
    def _extract_from_sentence(
        self,
        sentence: str,
        source_article: str,
        source_law: str
    ) -> List[LegalReference]:
        """Extract references from a single sentence"""
        references = []
        
        # Determine reference type from context
        ref_type = self._detect_reference_type(sentence)
        
        # Find full references first (điểm X khoản Y Điều Z)
        for match in self.compiled_patterns["full_reference"].finditer(sentence):
            point, clause, article = match.groups()
            target = f"điểm {point} khoản {clause} Điều {article}"
            
            # Check for external law reference
            target_law = self._find_external_law(sentence, match.end())
            
            references.append(LegalReference(
                source_article=source_article,
                source_law=source_law,
                target_article=target,
                target_law=target_law,
                reference_type=ref_type,
                context=sentence[:200],
                raw_text=match.group(),
            ))
        
        # Find clause-article references (khoản X Điều Y)
        for match in self.compiled_patterns["clause_article"].finditer(sentence):
            clause, article = match.groups()
            target = f"khoản {clause} Điều {article}"
            
            # Skip if this is part of a full reference
            if any(target in ref.target_article for ref in references):
                continue
            
            target_law = self._find_external_law(sentence, match.end())
            
            references.append(LegalReference(
                source_article=source_article,
                source_law=source_law,
                target_article=target,
                target_law=target_law,
                reference_type=ref_type,
                context=sentence[:200],
                raw_text=match.group(),
            ))
        
        # Find standalone article references (Điều X)
        for match in self.compiled_patterns["article"].finditer(sentence):
            article_num = match.group(1)
            target = f"Điều {article_num}"
            
            # Skip if this is part of a more specific reference
            if any(target in ref.target_article for ref in references):
                continue
            
            # Skip self-reference (reference to same article)
            if target == source_article:
                continue
            
            target_law = self._find_external_law(sentence, match.end())
            
            references.append(LegalReference(
                source_article=source_article,
                source_law=source_law,
                target_article=target,
                target_law=target_law,
                reference_type=ref_type,
                context=sentence[:200],
                raw_text=match.group(),
            ))
        
        return references
    
    def _detect_reference_type(self, sentence: str) -> ReferenceType:
        """Detect the type of reference from sentence context"""
        sentence_lower = sentence.lower()
        
        for ref_type, indicators in self.REFERENCE_INDICATORS.items():
            for indicator in indicators:
                if indicator in sentence_lower:
                    return ref_type
        
        # Default to DAN_CHIEU
        return ReferenceType.DAN_CHIEU
    
    def _find_external_law(self, sentence: str, start_pos: int) -> Optional[str]:
        """Find external law reference after a citation position"""
        # Look for law reference after the citation
        remaining = sentence[start_pos:]
        
        # Check for law type pattern
        match = self.compiled_patterns["external_law"].search(remaining)
        if match:
            law_type = match.group(1)
            law_name = match.group(2).strip()
            
            # Look for law number
            number_match = self.compiled_patterns["law_number"].search(remaining)
            if number_match:
                law_number = number_match.group(1)
                return f"{law_type} {law_name} số {law_number}".strip()
            
            return f"{law_type} {law_name}".strip()
        
        return None
    
    def _deduplicate_references(
        self,
        references: List[LegalReference]
    ) -> List[LegalReference]:
        """Remove duplicate references"""
        seen = set()
        unique = []
        
        for ref in references:
            key = (
                ref.source_article,
                ref.target_article,
                ref.target_law or "",
                ref.reference_type.value,
            )
            
            if key not in seen:
                seen.add(key)
                unique.append(ref)
        
        return unique
    
    def extract_from_law_document(
        self,
        law_document: Dict[str, Any]
    ) -> List[LegalReference]:
        """
        Extract all references from a law document.
        
        Args:
            law_document: Parsed law document with chapters and articles
        
        Returns:
            List of all LegalReference objects
        """
        all_references = []
        law_name = law_document.get("law_metadata", {}).get("law_name", "Unknown")
        
        for chapter in law_document.get("chapters", []):
            for article in chapter.get("articles", []):
                article_number = article.get("article_number", "")
                article_content = article.get("full_content", "")
                
                refs = self.extract_references(
                    article_content,
                    article_number,
                    law_name
                )
                
                all_references.extend(refs)
        
        logger.info(f"Extracted {len(all_references)} references from {law_name}")
        
        return all_references
    
    def build_reference_graph(
        self,
        references: List[LegalReference]
    ) -> Dict[str, List[str]]:
        """
        Build a graph of references (adjacency list).
        
        Returns:
            Dict mapping source articles to list of target articles
        """
        graph = {}
        
        for ref in references:
            source = f"{ref.source_law}:{ref.source_article}"
            
            if ref.is_internal:
                target = f"{ref.source_law}:{ref.target_article}"
            else:
                target = f"{ref.target_law}:{ref.target_article}"
            
            if source not in graph:
                graph[source] = []
            
            if target not in graph[source]:
                graph[source].append(target)
        
        return graph
    
    def get_reference_statistics(
        self,
        references: List[LegalReference]
    ) -> Dict[str, Any]:
        """Get statistics about extracted references"""
        stats = {
            "total_references": len(references),
            "internal_references": sum(1 for r in references if r.is_internal),
            "external_references": sum(1 for r in references if not r.is_internal),
            "by_type": {},
            "most_referenced_articles": {},
        }
        
        # Count by type
        for ref in references:
            ref_type = ref.reference_type.value
            stats["by_type"][ref_type] = stats["by_type"].get(ref_type, 0) + 1
        
        # Count most referenced articles
        target_counts = {}
        for ref in references:
            target = ref.target_article
            target_counts[target] = target_counts.get(target, 0) + 1
        
        # Top 10 most referenced
        sorted_targets = sorted(
            target_counts.items(),
            key=lambda x: x[1],
            reverse=True
        )[:10]
        stats["most_referenced_articles"] = dict(sorted_targets)
        
        return stats
    
    def extract(
        self,
        article_content: str,
        law_name: str,
        article_number: str = ""
    ) -> List[LegalReference]:
        """
        Alias for extract_references for compatibility.
        
        Args:
            article_content: Content of the article
            law_name: Name of the source law (used as doc_number context)
            article_number: Number of the source article
        
        Returns:
            List of LegalReference objects
        """
        return self.extract_references(
            article_content=article_content,
            article_number=article_number,
            law_name=law_name
        )


# Convenience function
def extract_cross_references(
    law_document: Dict[str, Any]
) -> List[LegalReference]:
    """
    Extract cross-references from a law document.
    
    Args:
        law_document: Parsed law document
    
    Returns:
        List of legal references
    """
    extractor = ReferenceExtractor()
    return extractor.extract_from_law_document(law_document)


if __name__ == "__main__":
    # Test
    extractor = ReferenceExtractor()
    
    test_content = """
    Phạt tiền từ 4.000.000 đồng đến 6.000.000 đồng đối với người điều khiển xe 
    thực hiện một trong các hành vi vi phạm sau đây:
    a) Không chấp hành hiệu lệnh của đèn tín hiệu giao thông, trừ trường hợp 
    quy định tại điểm c khoản 3 Điều 5 Nghị định này;
    b) Không chấp hành hiệu lệnh, hướng dẫn của người điều khiển giao thông 
    hoặc người kiểm soát giao thông theo quy định tại Điều 10 Luật Giao thông đường bộ.
    """
    
    refs = extractor.extract_references(
        test_content,
        "Điều 6",
        "Nghị định 100/2019/NĐ-CP"
    )
    
    print("=" * 60)
    print("EXTRACTED REFERENCES")
    print("=" * 60)
    for ref in refs:
        print(f"- {ref.source_article} -> {ref.target_article}")
        print(f"  Type: {ref.reference_type.value}")
        print(f"  Target Law: {ref.target_law or '(internal)'}")
        print()
