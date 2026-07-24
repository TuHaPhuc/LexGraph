"""
Keyword Extractor for Legal Knowledge Graph
===========================================
Uses Gemini LLM to extract high-level and low-level keywords from queries
"""

import json
import logging
import re
from dataclasses import dataclass
from typing import List, Optional

import google.generativeai as genai

from .prompts import KEYWORD_EXTRACTION_PROMPT

logger = logging.getLogger(__name__)


@dataclass
class ExtractedKeywords:
    """Container for extracted keywords"""
    high_level: List[str]  # Concepts, themes (for GLOBAL mode)
    low_level: List[str]   # Specific entities (for LOCAL mode)
    
    def all_keywords(self) -> List[str]:
        """Get all keywords combined"""
        return self.high_level + self.low_level
    
    def to_dict(self) -> dict:
        return {
            "high_level_keywords": self.high_level,
            "low_level_keywords": self.low_level
        }


class KeywordExtractor:
    """
    Extract keywords from query using Gemini LLM.
    
    Separates keywords into:
    - high_level: Abstract concepts (used for GLOBAL mode)
    - low_level: Specific entities (used for LOCAL mode)
    """
    
    def __init__(
        self,
        api_key: Optional[str] = None,
        model_name: str = "gemini-2.5-flash",
        temperature: float = 0.1
    ):
        """
        Initialize keyword extractor.
        
        Args:
            api_key: Gemini API key (or use GEMINI_API_KEY env var)
            model_name: Gemini model to use
            temperature: Low temperature for consistent extraction
        """
        if api_key:
            genai.configure(api_key=api_key)
        
        self.model = genai.GenerativeModel(
            model_name=model_name,
            generation_config=genai.GenerationConfig(
                temperature=temperature,
                max_output_tokens=500
            )
        )
        
        logger.info(f"KeywordExtractor initialized with {model_name}")
    
    def extract(self, query: str) -> ExtractedKeywords:
        """
        Extract keywords from query.
        
        Args:
            query: User's question
            
        Returns:
            ExtractedKeywords with high_level and low_level lists
        """
        try:
            # Format prompt
            prompt = KEYWORD_EXTRACTION_PROMPT.format(query=query)
            
            # Call Gemini
            response = self.model.generate_content(prompt)
            response_text = response.text.strip()
            
            # Parse JSON response
            keywords = self._parse_response(response_text)
            
            logger.info(f"Extracted keywords - High: {keywords.high_level}, Low: {keywords.low_level}")
            return keywords
            
        except Exception as e:
            logger.error(f"Keyword extraction failed: {e}")
            # Fallback: use query words as low-level keywords
            return self._fallback_extraction(query)
    
    def _parse_response(self, response_text: str) -> ExtractedKeywords:
        """Parse JSON response from LLM"""
        try:
            # Extract JSON from response (handle markdown code blocks)
            json_match = re.search(r'```json\s*(.*?)\s*```', response_text, re.DOTALL)
            if json_match:
                json_str = json_match.group(1)
            else:
                # Try to find JSON object directly
                json_match = re.search(r'\{.*\}', response_text, re.DOTALL)
                if json_match:
                    json_str = json_match.group(0)
                else:
                    raise ValueError("No JSON found in response")
            
            data = json.loads(json_str)
            
            return ExtractedKeywords(
                high_level=data.get("high_level_keywords", []),
                low_level=data.get("low_level_keywords", [])
            )
            
        except (json.JSONDecodeError, ValueError) as e:
            logger.warning(f"Failed to parse keyword JSON: {e}")
            raise
    
    def _fallback_extraction(self, query: str) -> ExtractedKeywords:
        """
        Fallback extraction using simple heuristics.
        Uses when LLM extraction fails.
        """
        import re
        
        # Simple tokenization
        words = re.findall(r'\b\w+\b', query.lower())
        
        # Remove common Vietnamese stop words
        stop_words = {
            "là", "có", "được", "của", "và", "hoặc", "không", "như", "thế", "nào",
            "gì", "ai", "đâu", "khi", "nếu", "thì", "mà", "để", "với", "trong",
            "từ", "về", "cho", "bởi", "vì", "do", "theo", "những", "các", "một"
        }
        
        keywords = [w for w in words if w not in stop_words and len(w) > 1]
        
        # All go to low_level as fallback
        return ExtractedKeywords(
            high_level=[],
            low_level=keywords[:10]  # Limit to 10
        )
    
    def extract_for_mode(self, query: str, mode: str) -> List[str]:
        """
        Extract keywords for specific query mode.
        
        Args:
            query: User's question
            mode: "local", "global", or "hybrid"
            
        Returns:
            List of keywords appropriate for the mode
        """
        keywords = self.extract(query)
        
        if mode == "local":
            # LOCAL mode uses low-level (specific) keywords
            return keywords.low_level if keywords.low_level else keywords.high_level
        elif mode == "global":
            # GLOBAL mode uses high-level (concept) keywords  
            return keywords.high_level if keywords.high_level else keywords.low_level
        else:  # hybrid
            # HYBRID mode uses all keywords
            return keywords.all_keywords()
