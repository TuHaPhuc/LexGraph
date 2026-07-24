# Prompts module for Legal Knowledge Graph Extraction
from .legal_extraction_prompts import (
    get_entity_extraction_system_prompt,
    get_entity_extraction_user_prompt,
    get_relationship_extraction_prompt,
    TUPLE_DELIMITER,
    COMPLETION_DELIMITER,
)

__all__ = [
    "get_entity_extraction_system_prompt",
    "get_entity_extraction_user_prompt",
    "get_relationship_extraction_prompt",
    "TUPLE_DELIMITER",
    "COMPLETION_DELIMITER",
]
