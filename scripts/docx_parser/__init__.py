"""
DOCX Parser Module for Vietnamese Legal Documents
==================================================
Extract structured data from DOCX files of Vietnamese laws and codes.
"""

from .parser import LegalDocumentParser
from .patterns import PatternMatcher
from .extractors import MetadataExtractor, StructureExtractor

__all__ = [
    'LegalDocumentParser',
    'PatternMatcher',
    'MetadataExtractor',
    'StructureExtractor',
]
