# Config module for Legal Knowledge Graph Extraction
from .entity_types import LEGAL_ENTITY_TYPES, EntityType
from .relationship_types import LEGAL_RELATIONSHIP_TYPES, RelationshipType
from .settings import Settings, get_settings

__all__ = [
    "LEGAL_ENTITY_TYPES",
    "EntityType",
    "LEGAL_RELATIONSHIP_TYPES", 
    "RelationshipType",
    "Settings",
    "get_settings",
]
