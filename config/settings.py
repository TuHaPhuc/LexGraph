"""
Settings và Configuration cho Legal Knowledge Graph Extraction
==============================================================
Cấu hình Gemini API, model settings, và các tham số hệ thống.
"""

import os
from dataclasses import dataclass, field
from typing import Optional, Dict, Any, List
from functools import lru_cache
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# ============================================================
# PROJECT PATHS - Cập nhật đường dẫn cho project độc lập
# ============================================================
PROJECT_ROOT = Path(__file__).parent.parent.absolute()

# Raw DOCX path - thư mục chứa file DOCX gốc
RAW_DOCX_PATH = str(PROJECT_ROOT / "data" / "raw")

# Input data path - thư mục chứa JSON văn bản pháp luật (sau khi convert từ DOCX)
INPUT_DATA_PATH = str(PROJECT_ROOT / "data" / "inputs")

# Output directory - thư mục lưu kết quả
OUTPUT_DIR = str(PROJECT_ROOT / "outputs")

# Ensure output directory exists
Path(OUTPUT_DIR).mkdir(parents=True, exist_ok=True)

# ============================================================
# EXTRACTION SETTINGS (for backward compatibility)
# ============================================================
EXTRACTION_SETTINGS = {
    "batch_size": 10,
    "max_article_length": 1500,
    "chunk_overlap": 500,
    "max_entities_per_article": 50,
    "enable_gleaning": True,
}

# Logging level
LOG_LEVEL = "INFO"


@dataclass
class GeminiSettings:
    """Cấu hình cho Gemini API (legacy - sử dụng VertexAISettings thay thế)"""
    api_key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY", ""))
    model_name: str = "gemini-2.5-flash"  # Sử dụng Gemini 2.5 Flash
    
    # Rate limiting
    requests_per_minute: int = 15  # RPM limit cho Flash
    tokens_per_minute: int = 1_000_000  # TPM limit
    
    # Model parameters
    temperature: float = 0.1  # Low temperature cho extraction chính xác
    top_p: float = 0.95
    top_k: int = 40
    max_output_tokens: int = 8192
    
    # Retry settings
    max_retries: int = 3
    retry_delay: float = 1.0  # seconds
    
    # Batch settings
    batch_size: int = 10  # Số điều luật xử lý mỗi batch


@dataclass
class VertexAISettings:
    """Cấu hình cho Vertex AI (recommended)"""
    # Project config
    project_id: str = field(default_factory=lambda: os.getenv("VERTEX_PROJECT_ID", "project-cc522a37-361b-4c41-8c3"))
    location: str = field(default_factory=lambda: os.getenv("VERTEX_LOCATION", "us-central1"))
    credentials_path: str = field(default_factory=lambda: os.getenv(
        "GOOGLE_APPLICATION_CREDENTIALS",
        str(Path(__file__).parent / "application_default_credentials.json")
    ))
    
    # Model config
    model_name: str = "gemini-2.5-flash"
    temperature: float = 0.1
    top_p: float = 0.95
    top_k: int = 40
    max_output_tokens: int = 8192  # Max output tokens
    
    # Batch settings
    batch_location: str = "us-east1"  # Match GCS bucket location
    gcs_bucket: str = "vertex-batch-storage-001"
    gcs_input_prefix: str = "input"
    gcs_output_prefix: str = "output"
    
    # Rate limiting
    requests_per_minute: int = 60
    tokens_per_minute: int = 4_000_000
    
    # Retry settings
    max_retries: int = 3
    retry_delay: float = 1.0
    
    @property
    def is_configured(self) -> bool:
        """Check if Vertex AI is properly configured"""
        return Path(self.credentials_path).exists()


@dataclass
class Neo4jSettings:
    """Cấu hình cho Neo4j database"""
    uri: str = field(default_factory=lambda: os.getenv("NEO4J_URI", "neo4j://localhost:7687"))
    username: str = field(default_factory=lambda: os.getenv("NEO4J_USERNAME", "neo4j"))
    password: str = field(default_factory=lambda: os.getenv("NEO4J_PASSWORD", ""))
    database: str = field(default_factory=lambda: os.getenv("NEO4J_DATABASE", "neo4j"))
    
    # Connection pool
    max_connection_pool_size: int = 50
    connection_timeout: float = 30.0


@dataclass
class ChromaDBSettings:
    """Cấu hình cho ChromaDB Cloud"""
    api_key: str = field(default_factory=lambda: os.getenv("CHROMA_API_KEY", ""))
    tenant: str = field(default_factory=lambda: os.getenv("CHROMA_TENANT", ""))
    database: str = field(default_factory=lambda: os.getenv("CHROMA_DATABASE", "Dev"))
    
    # Embedding settings
    embedding_dim: int = 768  # text-embedding-004 default
    similarity_metric: str = "cosine"
    
    @property
    def is_configured(self) -> bool:
        """Check if ChromaDB is properly configured"""
        return bool(self.api_key and self.tenant)


@dataclass
class SummarizationSettings:
    """Cấu hình cho LLM Summarization"""
    enabled: bool = True
    force_llm_summary_on_merge: int = 3  # Call LLM when entity has >= N descriptions
    max_summary_length: int = 500  # Max chars for summary
    model_name: str = "gemini-2.5-flash"  # Model for summarization
    temperature: float = 0.3


@dataclass 
class ExtractionSettings:
    """Cấu hình cho quá trình extraction"""
    # Chunking
    max_article_length: int = 1500  # Ký tự tối đa mỗi điều trước khi chunk
    chunk_overlap: int = 500  # Ký tự overlap giữa các chunks
    
    # Entity extraction
    max_entities_per_article: int = 50  # Giới hạn entities mỗi điều
    min_entity_length: int = 2  # Độ dài tối thiểu entity
    max_entity_length: int = 200  # Độ dài tối đa entity
    
    # Relationship extraction  
    max_relationships_per_article: int = 30  # Giới hạn relationships mỗi điều
    
    # Deduplication
    entity_similarity_threshold: float = 0.85  # Ngưỡng để merge entities tương tự
    
    # Gleaning (extraction bổ sung)
    enable_gleaning: bool = True
    max_gleaning_rounds: int = 1


@dataclass
class StorageSettings:
    """Cấu hình cho storage"""
    # Working directory
    working_dir: Path = field(default_factory=lambda: Path("./data/legal_kg"))
    
    # Cache
    enable_cache: bool = True
    cache_dir: Path = field(default_factory=lambda: Path("./data/cache"))
    
    # Output formats
    export_graphml: bool = True
    export_json: bool = True
    export_neo4j: bool = True
    
    # NetworkX settings (for development)
    use_networkx: bool = True
    networkx_file: str = "legal_knowledge_graph.graphml"


@dataclass
class Settings:
    """Main Settings class"""
    # Sub-settings
    gemini: GeminiSettings = field(default_factory=GeminiSettings)
    vertex_ai: VertexAISettings = field(default_factory=VertexAISettings)
    neo4j: Neo4jSettings = field(default_factory=Neo4jSettings)
    chromadb: ChromaDBSettings = field(default_factory=ChromaDBSettings)
    summarization: SummarizationSettings = field(default_factory=SummarizationSettings)
    extraction: ExtractionSettings = field(default_factory=ExtractionSettings)
    storage: StorageSettings = field(default_factory=StorageSettings)
    
    # Use Vertex AI by default (instead of Gemini API key)
    use_vertex_ai: bool = True
    
    # Logging
    log_level: str = "INFO"
    log_file: Optional[str] = None
    
    # Processing
    num_workers: int = 4  # Concurrent workers
    progress_bar: bool = True
    
    def __post_init__(self):
        """Validate settings after initialization"""
        self._validate()
        self._create_directories()
    
    def _validate(self):
        """Validate settings"""
        if self.use_vertex_ai:
            if not self.vertex_ai.is_configured:
                print("⚠️  Warning: Vertex AI credentials not found. Check GOOGLE_APPLICATION_CREDENTIALS.")
        else:
            if not self.gemini.api_key:
                print("⚠️  Warning: GEMINI_API_KEY not set. Set it via environment variable or .env file.")
        
        if self.extraction.max_article_length < 100:
            raise ValueError("max_article_length must be at least 100")
        
        if self.extraction.entity_similarity_threshold < 0 or self.extraction.entity_similarity_threshold > 1:
            raise ValueError("entity_similarity_threshold must be between 0 and 1")
    
    def _create_directories(self):
        """Create necessary directories"""
        self.storage.working_dir.mkdir(parents=True, exist_ok=True)
        self.storage.cache_dir.mkdir(parents=True, exist_ok=True)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert settings to dictionary"""
        return {
            "use_vertex_ai": self.use_vertex_ai,
            "vertex_ai": {
                "project_id": self.vertex_ai.project_id,
                "location": self.vertex_ai.location,
                "model_name": self.vertex_ai.model_name,
                "temperature": self.vertex_ai.temperature,
                "max_output_tokens": self.vertex_ai.max_output_tokens,
                "is_configured": self.vertex_ai.is_configured,
            },
            "gemini": {
                "model_name": self.gemini.model_name,
                "temperature": self.gemini.temperature,
                "max_output_tokens": self.gemini.max_output_tokens,
                "batch_size": self.gemini.batch_size,
            },
            "extraction": {
                "max_article_length": self.extraction.max_article_length,
                "max_entities_per_article": self.extraction.max_entities_per_article,
                "enable_gleaning": self.extraction.enable_gleaning,
            },
            "storage": {
                "working_dir": str(self.storage.working_dir),
                "use_networkx": self.storage.use_networkx,
            }
        }
    
    @classmethod
    def from_dict(cls, config: Dict[str, Any]) -> "Settings":
        """Create Settings from dictionary"""
        settings = cls()
        
        if "gemini" in config:
            for key, value in config["gemini"].items():
                if hasattr(settings.gemini, key):
                    setattr(settings.gemini, key, value)
        
        if "extraction" in config:
            for key, value in config["extraction"].items():
                if hasattr(settings.extraction, key):
                    setattr(settings.extraction, key, value)
        
        if "storage" in config:
            for key, value in config["storage"].items():
                if hasattr(settings.storage, key):
                    if key.endswith("_dir"):
                        setattr(settings.storage, key, Path(value))
                    else:
                        setattr(settings.storage, key, value)
        
        return settings


@lru_cache()
def get_settings() -> Settings:
    """
    Get singleton Settings instance.
    Use environment variables and .env file for configuration.
    """
    return Settings()


# Convenience function to update settings
def update_settings(**kwargs) -> Settings:
    """
    Update settings with new values.
    Clears the cache and creates new Settings instance.
    """
    get_settings.cache_clear()
    
    settings = Settings()
    for key, value in kwargs.items():
        if "." in key:
            # Handle nested settings like "gemini.temperature"
            parts = key.split(".")
            obj = settings
            for part in parts[:-1]:
                obj = getattr(obj, part)
            setattr(obj, parts[-1], value)
        elif hasattr(settings, key):
            setattr(settings, key, value)
    
    return settings


# Environment variable template
ENV_TEMPLATE = """
# Legal Knowledge Graph Extraction Settings
# ==========================================

# Gemini API
GEMINI_API_KEY=your_api_key_here

# Neo4j Database (optional - for production)
NEO4J_URI=neo4j://localhost:7687
NEO4J_USERNAME=neo4j
NEO4J_PASSWORD=your_password
NEO4J_DATABASE=neo4j
"""


def create_env_template(path: str = ".env.example"):
    """Create .env template file"""
    with open(path, "w", encoding="utf-8") as f:
        f.write(ENV_TEMPLATE.strip())
    print(f"Created {path}")


if __name__ == "__main__":
    # Test settings
    settings = get_settings()
    print("=" * 60)
    print("LEGAL KG EXTRACTION SETTINGS")
    print("=" * 60)
    print(f"Gemini Model: {settings.gemini.model_name}")
    print(f"Temperature: {settings.gemini.temperature}")
    print(f"Batch Size: {settings.gemini.batch_size}")
    print(f"Working Dir: {settings.storage.working_dir}")
    print(f"Use NetworkX: {settings.storage.use_networkx}")
    print()
    print("Settings dict:")
    import json
    print(json.dumps(settings.to_dict(), indent=2, ensure_ascii=False))
