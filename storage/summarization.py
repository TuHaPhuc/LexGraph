"""
LLM-based Summarization for Entity and Relationship Descriptions
=================================================================
Implement map-reduce summarization để merge descriptions từ nhiều sources.
"""

import asyncio
import logging
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class SummarizerConfig:
    """Configuration cho summarization"""
    # Token limits
    summary_context_size: int = 4096  # Max tokens cho 1 lần summarize
    summary_max_tokens: int = 8192   # Max total tokens trước khi force summarize
    
    # Control parameters
    force_llm_summary_on_merge: int = 3  # Min số descriptions để trigger LLM
    max_summary_length: int = 500        # Max length của summary (words)
    
    # Prompts
    entity_summary_prompt_template: str = """Tóm tắt các mô tả sau về thực thể "{entity_name}" thành một mô tả ngắn gọn, đầy đủ:

{descriptions}

Yêu cầu:
- Tối đa {max_length} từ
- Giữ lại tất cả thông tin quan trọng
- Loại bỏ thông tin trùng lặp
- Dùng ngôn ngữ pháp lý chuyên nghiệp

Mô tả tổng hợp:"""
    
    relationship_summary_prompt_template: str = """Tóm tắt các mô tả sau về mối quan hệ giữa "{source}" và "{target}" thành một mô tả ngắn gọn:

{descriptions}

Yêu cầu:
- Tối đa {max_length} từ
- Làm rõ bản chất mối quan hệ
- Loại bỏ thông tin trùng lặp
- Dùng ngôn ngữ pháp lý chuyên nghiệp

Mô tả tổng hợp:"""


class LLMSummarizer:
    """
    LLM-based summarizer với map-reduce approach.
    Tương tự như LightRAG's _handle_entity_relation_summary.
    """
    
    def __init__(
        self,
        llm_func: callable,
        tokenizer_func: callable,
        config: Optional[SummarizerConfig] = None
    ):
        """
        Args:
            llm_func: Async function để call LLM (e.g., Gemini)
                      Signature: async def llm_func(prompt: str) -> str
            tokenizer_func: Function để đếm tokens
                           Signature: def tokenizer_func(text: str) -> int
            config: Summarizer configuration
        """
        self.llm_func = llm_func
        self.tokenizer_func = tokenizer_func
        self.config = config or SummarizerConfig()
        
        self.stats = {
            "total_summaries": 0,
            "llm_calls": 0,
            "no_summary_needed": 0,
        }
    
    async def summarize_entity_descriptions(
        self,
        entity_name: str,
        descriptions: List[str],
        separator: str = "\n"
    ) -> Tuple[str, bool]:
        """
        Summarize entity descriptions using map-reduce.
        
        Args:
            entity_name: Name of entity
            descriptions: List of description strings
            separator: Separator for joining descriptions (if no LLM needed)
        
        Returns:
            (summarized_description, llm_was_used)
        """
        return await self._handle_summary(
            "entity",
            entity_name,
            descriptions,
            separator,
            source_target=None
        )
    
    async def summarize_relationship_descriptions(
        self,
        source_entity: str,
        target_entity: str,
        descriptions: List[str],
        separator: str = "\n"
    ) -> Tuple[str, bool]:
        """
        Summarize relationship descriptions using map-reduce.
        
        Args:
            source_entity: Source entity name
            target_entity: Target entity name
            descriptions: List of description strings
            separator: Separator for joining descriptions (if no LLM needed)
        
        Returns:
            (summarized_description, llm_was_used)
        """
        return await self._handle_summary(
            "relationship",
            f"{source_entity} -> {target_entity}",
            descriptions,
            separator,
            source_target=(source_entity, target_entity)
        )
    
    async def _handle_summary(
        self,
        summary_type: str,  # "entity" or "relationship"
        name: str,
        description_list: List[str],
        separator: str,
        source_target: Optional[Tuple[str, str]] = None
    ) -> Tuple[str, bool]:
        """
        Core map-reduce summarization logic.
        Tương tự LightRAG's _handle_entity_relation_summary.
        """
        # Handle empty input
        if not description_list:
            return "", False
        
        # Single description - no summary needed
        if len(description_list) == 1:
            self.stats["no_summary_needed"] += 1
            return description_list[0], False
        
        current_list = description_list[:]
        llm_was_used = False
        
        # Iterative map-reduce process
        while True:
            # Calculate total tokens
            total_tokens = sum(
                self.tokenizer_func(desc) for desc in current_list
            )
            
            # Check if we can stop
            if total_tokens <= self.config.summary_context_size or len(current_list) <= 2:
                # Check if LLM is needed
                if (len(current_list) < self.config.force_llm_summary_on_merge 
                    and total_tokens < self.config.summary_max_tokens):
                    # No LLM needed - just join
                    final_desc = separator.join(current_list)
                    self.stats["no_summary_needed"] += 1
                    return final_desc if final_desc else "", llm_was_used
                else:
                    # Final summarization with LLM
                    if total_tokens > self.config.summary_context_size and len(current_list) <= 2:
                        logger.warning(
                            f"Summarizing {name}: Oversize description found ({total_tokens} tokens)"
                        )
                    
                    final_summary = await self._summarize_with_llm(
                        summary_type,
                        name,
                        current_list,
                        source_target
                    )
                    self.stats["total_summaries"] += 1
                    return final_summary, True
            
            # Need to split into chunks - MAP phase
            chunks = self._split_into_chunks(current_list, total_tokens)
            
            logger.info(
                f"Summarizing {name}: Map {len(current_list)} descriptions "
                f"into {len(chunks)} groups"
            )
            
            # REDUCE phase: Summarize each chunk
            new_summaries = []
            for chunk in chunks:
                if len(chunk) == 1:
                    # Single description - no summary needed
                    new_summaries.append(chunk[0])
                else:
                    # Summarize chunk with LLM
                    summary = await self._summarize_with_llm(
                        summary_type,
                        name,
                        chunk,
                        source_target
                    )
                    new_summaries.append(summary)
                    llm_was_used = True
            
            # Continue with summaries as new input
            current_list = new_summaries
    
    def _split_into_chunks(
        self,
        descriptions: List[str],
        total_tokens: int
    ) -> List[List[str]]:
        """
        Split descriptions into chunks that fit within token limits.
        Ensure each chunk has at least 2 descriptions (to guarantee progress).
        """
        chunks = []
        current_chunk = []
        current_tokens = 0
        
        for desc in descriptions:
            desc_tokens = self.tokenizer_func(desc)
            
            # Check if adding would exceed limit
            if current_tokens + desc_tokens > self.config.summary_context_size and current_chunk:
                # Finalize current chunk
                if len(current_chunk) == 1:
                    # Force add one more to ensure minimum 2 per chunk
                    current_chunk.append(desc)
                    chunks.append(current_chunk)
                    logger.warning(
                        f"Oversize description found when chunking ({desc_tokens} tokens)"
                    )
                    current_chunk = []
                    current_tokens = 0
                else:
                    # Chunk is ready
                    chunks.append(current_chunk)
                    current_chunk = [desc]
                    current_tokens = desc_tokens
            else:
                current_chunk.append(desc)
                current_tokens += desc_tokens
        
        # Add last chunk
        if current_chunk:
            chunks.append(current_chunk)
        
        return chunks
    
    async def _summarize_with_llm(
        self,
        summary_type: str,
        name: str,
        descriptions: List[str],
        source_target: Optional[Tuple[str, str]] = None
    ) -> str:
        """
        Call LLM to summarize descriptions.
        """
        # Prepare prompt
        descriptions_text = "\n\n".join(
            f"{i+1}. {desc}" for i, desc in enumerate(descriptions)
        )
        
        if summary_type == "entity":
            prompt = self.config.entity_summary_prompt_template.format(
                entity_name=name,
                descriptions=descriptions_text,
                max_length=self.config.max_summary_length
            )
        else:  # relationship
            source, target = source_target if source_target else ("", "")
            prompt = self.config.relationship_summary_prompt_template.format(
                source=source,
                target=target,
                descriptions=descriptions_text,
                max_length=self.config.max_summary_length
            )
        
        # Call LLM
        try:
            self.stats["llm_calls"] += 1
            summary = await self.llm_func(prompt)
            return summary.strip()
        except Exception as e:
            logger.error(f"Error calling LLM for summarization: {e}")
            # Fallback: just join descriptions
            return "\n".join(descriptions)
    
    def get_stats(self) -> Dict[str, Any]:
        """Get summarizer statistics"""
        return {**self.stats}


# Simple tokenizer for Vietnamese text (approximation)
def simple_tokenizer(text: str) -> int:
    """
    Simple tokenizer - đếm số từ và ước lượng tokens.
    Trong production, nên dùng proper tokenizer như tiktoken.
    
    Vietnamese: ~1.3 tokens per word (average)
    """
    words = text.split()
    return int(len(words) * 1.3)


# Example usage
async def _test_summarizer():
    """Test summarization"""
    
    # Mock LLM function
    async def mock_llm(prompt: str) -> str:
        # Simulate LLM summarization
        await asyncio.sleep(0.1)
        return "Tóm tắt: " + prompt[:100] + "..."
    
    summarizer = LLMSummarizer(
        llm_func=mock_llm,
        tokenizer_func=simple_tokenizer,
        config=SummarizerConfig(
            force_llm_summary_on_merge=3,
            summary_context_size=100,  # Small for testing
        )
    )
    
    # Test 1: Few descriptions (no LLM needed)
    descriptions = [
        "Mô tả 1",
        "Mô tả 2"
    ]
    summary, llm_used = await summarizer.summarize_entity_descriptions(
        "Test Entity",
        descriptions
    )
    print(f"Test 1 - LLM used: {llm_used}, Result: {summary[:50]}")
    
    # Test 2: Many descriptions (needs LLM)
    descriptions = [f"Mô tả dài số {i} " * 20 for i in range(5)]
    summary, llm_used = await summarizer.summarize_entity_descriptions(
        "Test Entity",
        descriptions
    )
    print(f"Test 2 - LLM used: {llm_used}, Result: {summary[:50]}")
    
    # Print stats
    print(f"\nStats: {summarizer.get_stats()}")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(_test_summarizer())
