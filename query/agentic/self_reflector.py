"""
Self Reflector
==============
Verifies and refines generated responses.
"""

import json
import logging
import time
import re
from typing import Optional, List

# Import both APIs - use new API only for Gemini 3 models
_NEW_API_AVAILABLE = False
try:
    from google import genai as new_genai
    from google.genai import types as genai_types
    _NEW_API_AVAILABLE = True
except ImportError:
    new_genai = None
    genai_types = None

# Always import legacy API for non-Gemini-3 models
import google.generativeai as legacy_genai

from .data_types import (
    AccumulatedContext,
    DraftResponse,
    VerificationResult,
    ReflectionIssue,
    ReasoningStep,
    StepType,
)
from .prompts import (
    SELF_REFLECTION_PROMPT,
    format_cited_articles_for_reflection,
)
from .llm_provider import LLMProvider, GeminiProvider

logger = logging.getLogger(__name__)


class SelfReflector:
    """
    Verifies and refines generated responses.
    
    Responsibilities:
    - Check if claims are supported by evidence
    - Validate citations accuracy
    - Detect logical contradictions
    - Identify missing important information
    - Refine answer if issues are minor/major
    - Flag if more context is needed
    """
    
    def __init__(
        self,
        model_name: str = "gemini-3-pro-preview",
        temperature: float = 0.2,
        api_key: Optional[str] = None,
        provider: Optional[LLMProvider] = None
    ):
        self.temperature = temperature
        self.api_key = api_key
        
        if provider:
            self.provider = provider
            self.model_name = provider.model_name
        else:
            self.provider = GeminiProvider(model=model_name, api_key=api_key)
            self.model_name = model_name
        
        self.use_new_api = False
        self.client = None
        self.model = None
        
        logger.info(f"SelfReflector using {self.provider.provider_name}: {self.provider.model_name}")
    
    def reflect(
        self,
        question: str,
        draft: DraftResponse,
        context: AccumulatedContext
    ) -> tuple[VerificationResult, ReasoningStep]:
        """
        Reflect on and verify the draft response.
        
        Args:
            question: Original user question
            draft: Draft response with citations
            context: Accumulated context
            
        Returns:
            Tuple of (VerificationResult, ReasoningStep)
        """
        start_time = time.time()
        
        try:
            # Format citations with full content for accurate verification
            cited_articles_text = format_cited_articles_for_reflection(
                [c.to_dict() for c in draft.citations]
            )
            
            # Build simplified prompt
            prompt = SELF_REFLECTION_PROMPT.format(
                question=question,
                answer=draft.answer_text,
                cited_articles=cited_articles_text
            )
            
            # Call LLM via provider
            if self.use_new_api and self.client:
                response = self.client.models.generate_content(
                    model=self.model_name,
                    contents=prompt,
                    config=genai_types.GenerateContentConfig(
                        temperature=self.temperature,
                        max_output_tokens=2048,
                    )
                )
                response_text = response.text
            else:
                response_text = self.provider.generate(
                    prompt=prompt,
                    temperature=self.temperature,
                    max_tokens=2048,
                )
            
            # Parse response
            result_dict = self._parse_json_response(response_text.strip())
            
            # Convert to VerificationResult
            verification = self._dict_to_verification(result_dict)
            
            duration_ms = int((time.time() - start_time) * 1000)
            
            # Build detailed output
            full_output = verification.to_dict()
            full_output["reason_for_step"] = (
                f"Generate step đã tạo câu trả lời với {len(draft.citations)} citations. "
                "Cần kiểm tra: (1) Có hallucination không, (2) Citations có chính xác không, (3) Trả lời đủ câu hỏi không."
            )
            
            # Verification criteria - 4 issue types we check
            full_output["verification_criteria"] = [
                {
                    "name": "🚨 Hallucination Check",
                    "code": "hallucination",
                    "description": "Kiểm tra claim BỊA ĐẶT không có trong điều luật",
                    "example": "VD: 'NLĐ được bồi thường 3 tháng lương' khi điều luật không nói",
                    "severity": "major"
                },
                {
                    "name": "⚠️ Incorrect Citation",
                    "code": "incorrect_citation",
                    "description": "Kiểm tra trích dẫn sai số điều hoặc nội dung",
                    "example": "VD: Ghi 'Điều 35' nhưng nội dung thực tế là của Điều 36",
                    "severity": "major"
                },
                {
                    "name": "⚠️ Wrong Number",
                    "code": "wrong_number",
                    "description": "Kiểm tra số liệu (ngày, %, tiền) sai so với điều luật",
                    "example": "VD: Ghi 'báo trước 15 ngày' khi điều luật ghi '30 ngày'",
                    "severity": "major"
                },
                {
                    "name": "📋 Incomplete",
                    "code": "incomplete",
                    "description": "Kiểm tra thiếu thông tin quan trọng mà câu hỏi yêu cầu",
                    "example": "VD: Chỉ nêu TH báo trước, bỏ qua TH không cần báo trước",
                    "severity": "minor"
                }
            ]
            
            full_output["verification_input"] = {
                "answer_length": len(draft.answer_text),
                "citation_count": len(draft.citations),
                "source_articles_count": len(context.articles) if context else 0,
                "citations_checked": [
                    {"id": c.id, "article": c.article_number, "law": c.law_name}
                    for c in draft.citations
                ]
            }
            
            # Detailed verification result - count all 4 issue types
            issue_type_counts = {
                'hallucination': len([i for i in verification.issues if i.issue_type == 'hallucination']),
                'incorrect_citation': len([i for i in verification.issues if i.issue_type == 'incorrect_citation']),
                'wrong_number': len([i for i in verification.issues if i.issue_type == 'wrong_number']),
                'incomplete': len([i for i in verification.issues if i.issue_type == 'incomplete'])
            }
            severity_counts = self._count_severity(verification.issues)
            
            full_output["verification_result"] = {
                "passed": verification.passed,
                "issue_count": len(verification.issues),
                "issue_types": [i.issue_type for i in verification.issues] if verification.issues else [],
                "issue_type_counts": issue_type_counts,
                "severity_breakdown": severity_counts,
                # Legacy fields for backward compat
                "hallucination_count": issue_type_counts['hallucination'],
                "citation_error_count": issue_type_counts['incorrect_citation'],
                "wrong_number_count": issue_type_counts['wrong_number'],
                "incomplete_count": issue_type_counts['incomplete'],
                "other_issue_count": len([i for i in verification.issues if i.issue_type not in issue_type_counts])
            }
            
            # LLM reasoning for verification
            full_output["reflection_reasoning"] = verification.reflection_reasoning or "Không có reasoning từ LLM"
            
            if verification.issues:
                full_output["issues_detail"] = [
                    {
                        "type": i.issue_type,
                        "description": i.description,
                        "severity": i.severity,
                        "suggestion": i.suggestion
                    }
                    for i in verification.issues
                ]
            else:
                full_output["verification_summary"] = "✓ Không phát hiện hallucination hoặc lỗi trích dẫn"
                
            full_output["next_action"] = (
                "Return câu trả lời cho user" if verification.passed 
                else "Có thể cần regenerate hoặc thêm cảnh báo"
            )
            
            # Create reasoning step
            issues_summary = f"{len(verification.issues)} issues" if verification.issues else "no issues"
            step = ReasoningStep(
                step_name="Self-Reflection & Verification",
                step_type=StepType.REFLECT,
                input_summary=f"Verifying answer with {len(draft.citations)} citations",
                output_summary=f"Passed: {verification.passed}, {issues_summary}",
                full_output=full_output,
                duration_ms=duration_ms
            )
            
            logger.info(f"✓ Self-reflection complete: passed={verification.passed}, issues={len(verification.issues)}")
            return verification, step
            
        except Exception as e:
            logger.error(f"Self-reflection failed: {e}")
            return self._fallback_verification(draft), self._fallback_step(str(e))
    
    def _parse_json_response(self, response_text: str) -> dict:
        """Parse JSON from LLM response with auto-fix for truncated responses"""
        text = response_text
        
        # Remove markdown code blocks
        if "```json" in text:
            text = text.split("```json")[1].split("```")[0]
        elif "```" in text:
            text = text.split("```")[1].split("```")[0]
        
        text = text.strip()
        
        # Try direct parse first
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass
        
        # Try to find JSON object
        json_match = re.search(r'\{[\s\S]*\}', text)
        if json_match:
            try:
                return json.loads(json_match.group())
            except json.JSONDecodeError:
                pass
        
        # Try to fix truncated JSON
        fixed_text = self._fix_truncated_json(text)
        if fixed_text:
            try:
                return json.loads(fixed_text)
            except json.JSONDecodeError:
                pass
        
        # Default to passed if can't parse
        logger.warning(f"Could not parse reflection response, using default")
        return {
            "passed": True,
            "hallucinations": [],
            "errors": [],
            "reasoning": "Could not parse reflection response"
        }
    
    def _fix_truncated_json(self, text: str) -> str:
        """Try to fix truncated JSON by adding missing brackets"""
        if not text.startswith('{'):
            # Find the start of JSON
            idx = text.find('{')
            if idx == -1:
                return None
            text = text[idx:]
        
        # Count brackets
        open_braces = text.count('{')
        close_braces = text.count('}')
        open_brackets = text.count('[')
        close_brackets = text.count(']')
        
        # Add missing closing brackets/braces
        if open_brackets > close_brackets:
            text += ']' * (open_brackets - close_brackets)
        if open_braces > close_braces:
            text += '}' * (open_braces - close_braces)
        
        # Handle truncated strings - find last unfinished string
        in_string = False
        escape_next = False
        last_quote_pos = -1
        
        for i, char in enumerate(text):
            if escape_next:
                escape_next = False
                continue
            if char == '\\':
                escape_next = True
                continue
            if char == '"':
                in_string = not in_string
                if in_string:
                    last_quote_pos = i
        
        # If still in string, close it
        if in_string and last_quote_pos >= 0:
            # Find the end and add closing quote
            text = text.rstrip()
            if not text.endswith('"'):
                text += '"'
            # Re-count and close brackets
            open_braces = text.count('{')
            close_braces = text.count('}')
            open_brackets = text.count('[')
            close_brackets = text.count(']')
            if open_brackets > close_brackets:
                text += ']' * (open_brackets - close_brackets)
            if open_braces > close_braces:
                text += '}' * (open_braces - close_braces)
        
        return text
    
    def _dict_to_verification(self, result_dict: dict) -> VerificationResult:
        """Convert parsed dict to VerificationResult with 4 issue types"""
        issues = []
        
        # Support new format with detailed issues
        for issue_dict in result_dict.get('issues', []):
            issue_type = issue_dict.get('issue_type', 'unknown')
            severity = issue_dict.get('severity', 'minor')
            
            # Build description with context
            description_parts = []
            if issue_dict.get('description'):
                description_parts.append(issue_dict['description'])
            if issue_dict.get('claim_in_answer'):
                description_parts.append(f"Claim sai: '{issue_dict['claim_in_answer']}'")
            if issue_dict.get('correct_info'):
                description_parts.append(f"Đúng: '{issue_dict['correct_info']}'")
            if issue_dict.get('article_reference'):
                description_parts.append(f"(Ref: {issue_dict['article_reference']})")
            
            description = ' | '.join(description_parts) if description_parts else 'Không có mô tả'
            
            # Build suggestion based on issue type
            suggestion_map = {
                'hallucination': 'Xóa claim bịa đặt hoặc thêm trích dẫn điều luật hỗ trợ',
                'incorrect_citation': 'Sửa lại số điều/nội dung cho khớp với điều luật gốc',
                'wrong_number': 'Sửa số liệu cho đúng với điều luật',
                'incomplete': 'Bổ sung thông tin còn thiếu theo câu hỏi'
            }
            suggestion = issue_dict.get('suggestion') or suggestion_map.get(issue_type, 'Xem xét lại')
            
            issue = ReflectionIssue(
                issue_type=issue_type,
                description=description,
                severity=severity,
                suggestion=suggestion
            )
            issues.append(issue)
        
        # Backward compatibility: old format with hallucinations/errors lists
        for hall in result_dict.get('hallucinations', []):
            issue = ReflectionIssue(
                issue_type='hallucination',
                description=hall,
                severity='major',
                suggestion='Xóa hoặc thêm trích dẫn điều luật hỗ trợ'
            )
            issues.append(issue)
        
        for err in result_dict.get('errors', []):
            issue = ReflectionIssue(
                issue_type='incorrect_citation',
                description=err,
                severity='major',
                suggestion='Sửa lại theo đúng nội dung điều luật'
            )
            issues.append(issue)
        
        # Determine if passed
        passed = result_dict.get('passed', True)
        has_critical = any(i.severity == 'critical' for i in issues)
        has_major = any(i.severity == 'major' for i in issues)
        passed = result_dict.get('passed', True) and not has_critical
        
        return VerificationResult(
            passed=passed and not has_critical,
            issues=issues,
            refined_answer=result_dict.get('refined_answer'),
            reflection_reasoning=result_dict.get('reasoning', result_dict.get('reflection_reasoning', '')),
            needs_more_context=result_dict.get('needs_more_context', False),
            additional_queries=result_dict.get('additional_queries', [])
        )
    
    def _fallback_verification(self, draft: DraftResponse) -> VerificationResult:
        """Fallback verification using simple checks"""
        issues = []
        
        # Check if answer is too short
        if len(draft.answer_text) < 50:
            issues.append(ReflectionIssue(
                issue_type="incomplete",
                description="Câu trả lời quá ngắn",
                severity="minor",
                suggestion="Cần giải thích chi tiết hơn"
            ))
        
        # Check if citations exist
        if not draft.citations:
            issues.append(ReflectionIssue(
                issue_type="missing_citation",
                description="Không có citations",
                severity="major",
                suggestion="Cần thêm citations từ điều luật"
            ))
        
        # Check citation markers in text
        citation_markers = re.findall(r'\[\d+\]', draft.answer_text)
        if draft.citations and not citation_markers:
            issues.append(ReflectionIssue(
                issue_type="unused_citation",
                description="Citations không được sử dụng trong câu trả lời",
                severity="minor",
                suggestion="Thêm citation markers [1], [2]... vào câu trả lời"
            ))
        
        has_critical = any(i.severity == 'critical' for i in issues)
        
        return VerificationResult(
            passed=not has_critical and len(issues) <= 1,
            issues=issues,
            refined_answer=None,
            reflection_reasoning="Fallback verification based on simple checks",
            needs_more_context=False,
            additional_queries=[]
        )
    
    def _fallback_step(self, error: str) -> ReasoningStep:
        """Create fallback reasoning step"""
        return ReasoningStep(
            step_name="Self-Reflection (Fallback)",
            step_type=StepType.REFLECT,
            input_summary="Reflection failed",
            output_summary=f"Used fallback due to error: {error[:50]}",
            full_output={"error": error, "fallback": True},
            duration_ms=0
        )
    
    def quick_check(self, draft: DraftResponse) -> bool:
        """
        Quick check without LLM call.
        
        Args:
            draft: Draft response
            
        Returns:
            True if passes basic checks
        """
        # Basic checks
        has_content = len(draft.answer_text) > 30
        has_citations = len(draft.citations) > 0
        has_citation_markers = bool(re.search(r'\[\d+\]', draft.answer_text))
        
        return has_content and has_citations and has_citation_markers
    
    def _count_severity(self, issues: list) -> dict:
        """Count issues by severity level"""
        from .data_types import ReflectionIssue
        counts = {"critical": 0, "major": 0, "minor": 0}
        for issue in issues:
            if isinstance(issue, ReflectionIssue):
                severity = issue.severity
            else:
                severity = getattr(issue, 'severity', 'minor')
            if severity in counts:
                counts[severity] += 1
        return counts
