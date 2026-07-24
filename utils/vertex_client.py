"""
Vertex AI Client Module for Legal Knowledge Graph
=================================================
Centralized Vertex AI client for all LLM operations.
Uses Application Default Credentials (ADC) for authentication.
"""

import os
import logging
from pathlib import Path
from typing import Optional, Dict, Any, List, Generator
from dataclasses import dataclass

logger = logging.getLogger(__name__)

# Set credentials path before importing google libraries
_CREDENTIALS_PATH = Path(__file__).parent.parent / "config" / "application_default_credentials.json"
if _CREDENTIALS_PATH.exists():
    os.environ.setdefault("GOOGLE_APPLICATION_CREDENTIALS", str(_CREDENTIALS_PATH))

# Import Google GenAI
try:
    from google import genai
    from google.genai import types
    VERTEX_AI_AVAILABLE = True
except ImportError:
    VERTEX_AI_AVAILABLE = False
    logger.warning("google-genai not available. Install with: pip install google-genai")


@dataclass
class VertexAIConfig:
    """Configuration for Vertex AI"""
    project_id: str = "project-cc522a37-361b-4c41-8c3"
    location: str = "us-central1"
    model_name: str = "gemini-2.5-flash"
    
    # Model parameters
    temperature: float = 0.1
    top_p: float = 0.95
    top_k: int = 40
    max_output_tokens: int = 8192  # Max output tokens
    
    # Batch settings
    batch_location: str = "us-east1"  # Match GCS bucket location
    gcs_bucket: str = "vertex-batch-storage-001"
    gcs_input_prefix: str = "input"
    gcs_output_prefix: str = "output"
    
    @classmethod
    def from_env(cls) -> "VertexAIConfig":
        """Create config from environment variables"""
        return cls(
            project_id=os.getenv("VERTEX_PROJECT_ID", "project-cc522a37-361b-4c41-8c3"),
            location=os.getenv("VERTEX_LOCATION", "us-central1"),
            model_name=os.getenv("VERTEX_MODEL_NAME", "gemini-2.5-flash"),
            temperature=float(os.getenv("VERTEX_TEMPERATURE", "0.1")),
            max_output_tokens=int(os.getenv("VERTEX_MAX_OUTPUT_TOKENS", "8192")),
            batch_location=os.getenv("VERTEX_BATCH_LOCATION", "us-east1"),
            gcs_bucket=os.getenv("VERTEX_GCS_BUCKET", "vertex-batch-storage-001"),
        )


class VertexAIClient:
    """
    Singleton Vertex AI client for all LLM operations.
    
    Usage:
        client = VertexAIClient.get_instance()
        response = client.generate("Your prompt here")
    """
    
    _instance: Optional["VertexAIClient"] = None
    
    def __init__(self, config: Optional[VertexAIConfig] = None):
        """Initialize Vertex AI client"""
        if not VERTEX_AI_AVAILABLE:
            raise ImportError(
                "google-genai required. Install with: pip install google-genai"
            )
        
        self.config = config or VertexAIConfig.from_env()
        
        # Initialize client
        self._client = genai.Client(
            vertexai=True,
            project=self.config.project_id,
            location=self.config.location,
        )
        
        logger.info(
            f"Initialized VertexAIClient: project={self.config.project_id}, "
            f"location={self.config.location}, model={self.config.model_name}"
        )
    
    @classmethod
    def get_instance(cls, config: Optional[VertexAIConfig] = None) -> "VertexAIClient":
        """Get singleton instance of VertexAIClient"""
        if cls._instance is None:
            cls._instance = cls(config)
        return cls._instance
    
    @classmethod
    def reset_instance(cls):
        """Reset singleton instance"""
        cls._instance = None
    
    @property
    def client(self):
        """Get underlying genai client"""
        return self._client
    
    def generate(
        self,
        prompt: str,
        system_instruction: Optional[str] = None,
        temperature: Optional[float] = None,
        max_output_tokens: Optional[int] = None,
        response_mime_type: Optional[str] = None,
    ) -> str:
        """
        Generate content using Vertex AI.
        
        Args:
            prompt: User prompt text
            system_instruction: Optional system instruction
            temperature: Override default temperature
            max_output_tokens: Override default max tokens
            response_mime_type: e.g., "application/json" for JSON output
            
        Returns:
            Generated text response
        """
        config = types.GenerateContentConfig(
            temperature=temperature or self.config.temperature,
            top_p=self.config.top_p,
            top_k=self.config.top_k,
            max_output_tokens=max_output_tokens or self.config.max_output_tokens,
        )
        
        if system_instruction:
            config.system_instruction = system_instruction
        
        if response_mime_type:
            config.response_mime_type = response_mime_type
        
        response = self._client.models.generate_content(
            model=self.config.model_name,
            contents=prompt,
            config=config,
        )
        
        return response.text
    
    def generate_with_metadata(
        self,
        prompt: str,
        system_instruction: Optional[str] = None,
        temperature: Optional[float] = None,
        max_output_tokens: Optional[int] = None,
        response_mime_type: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Generate content and return response with metadata.
        
        Returns:
            Dict with 'text', 'usage', and 'finish_reason'
        """
        config = types.GenerateContentConfig(
            temperature=temperature or self.config.temperature,
            top_p=self.config.top_p,
            top_k=self.config.top_k,
            max_output_tokens=max_output_tokens or self.config.max_output_tokens,
        )
        
        if system_instruction:
            config.system_instruction = system_instruction
        
        if response_mime_type:
            config.response_mime_type = response_mime_type
        
        response = self._client.models.generate_content(
            model=self.config.model_name,
            contents=prompt,
            config=config,
        )
        
        result = {
            "text": response.text,
            "finish_reason": None,
            "usage": {},
        }
        
        # Extract usage metadata
        if hasattr(response, 'usage_metadata') and response.usage_metadata:
            usage = response.usage_metadata
            result["usage"] = {
                "prompt_tokens": getattr(usage, 'prompt_token_count', 0),
                "completion_tokens": getattr(usage, 'candidates_token_count', 0),
                "total_tokens": getattr(usage, 'total_token_count', 0),
            }
        
        # Extract finish reason
        if response.candidates and len(response.candidates) > 0:
            result["finish_reason"] = str(response.candidates[0].finish_reason)
        
        return result
    
    def generate_stream(
        self,
        prompt: str,
        system_instruction: Optional[str] = None,
        temperature: Optional[float] = None,
        max_output_tokens: Optional[int] = None,
    ) -> Generator[str, None, None]:
        """
        Generate content with streaming.
        
        Yields:
            Text chunks as they are generated
        """
        config = types.GenerateContentConfig(
            temperature=temperature or self.config.temperature,
            top_p=self.config.top_p,
            top_k=self.config.top_k,
            max_output_tokens=max_output_tokens or self.config.max_output_tokens,
        )
        
        if system_instruction:
            config.system_instruction = system_instruction
        
        response = self._client.models.generate_content_stream(
            model=self.config.model_name,
            contents=prompt,
            config=config,
        )
        
        for chunk in response:
            if chunk.text:
                yield chunk.text
    
    # ==========================================================================
    # EMBEDDING METHOD DISABLED - NOT USED IN CURRENT GRAPH BUILDING/QUERY FLOW
    # ==========================================================================
    # def embed(
    #     self,
    #     texts: List[str],
    #     model: str = "text-embedding-004",
    #     task_type: str = "RETRIEVAL_DOCUMENT",
    #     output_dimensionality: int = 768,
    # ) -> List[List[float]]:
    #     """
    #     Generate embeddings for texts using Vertex AI.
    #     
    #     Args:
    #         texts: List of texts to embed
    #         model: Embedding model name
    #         task_type: Task type for optimization
    #         output_dimensionality: Output dimension
    #         
    #     Returns:
    #         List of embedding vectors
    #     """
    #     if not texts:
    #         return []
    #     
    #     try:
    #         # Use genai client's models.embed_content
    #         embeddings = []
    #         for text in texts:
    #             response = self.client.models.embed_content(
    #                 model=model,
    #                 contents=text,
    #                 config={
    #                     "task_type": task_type,
    #                     "output_dimensionality": output_dimensionality,
    #                 }
    #             )
    #             # Extract embedding from response
    #             if hasattr(response, 'embeddings') and response.embeddings:
    #                 embeddings.append(list(response.embeddings[0].values))
    #             elif hasattr(response, 'embedding'):
    #                 embeddings.append(list(response.embedding.values))
    #             else:
    #                 logger.warning(f"Unexpected embedding response: {response}")
    #                 embeddings.append([0.0] * output_dimensionality)
    #         
    #         return embeddings
    #     except Exception as e:
    #         logger.error(f"Error generating embeddings: {e}")
    #         return [[0.0] * output_dimensionality for _ in texts]


# Convenience function for quick generation
def generate(
    prompt: str,
    system_instruction: Optional[str] = None,
    temperature: Optional[float] = None,
    max_output_tokens: Optional[int] = None,
    response_mime_type: Optional[str] = None,
) -> str:
    """
    Quick generation using default Vertex AI client.
    
    Example:
        from utils.vertex_client import generate
        response = generate("Explain AI in 3 sentences")
    """
    client = VertexAIClient.get_instance()
    return client.generate(
        prompt=prompt,
        system_instruction=system_instruction,
        temperature=temperature,
        max_output_tokens=max_output_tokens,
        response_mime_type=response_mime_type,
    )


# Convenience function for streaming
def generate_stream(
    prompt: str,
    system_instruction: Optional[str] = None,
    temperature: Optional[float] = None,
    max_output_tokens: Optional[int] = None,
) -> Generator[str, None, None]:
    """
    Quick streaming generation using default Vertex AI client.
    
    Example:
        from utils.vertex_client import generate_stream
        for chunk in generate_stream("Write a poem"):
            print(chunk, end="")
    """
    client = VertexAIClient.get_instance()
    return client.generate_stream(
        prompt=prompt,
        system_instruction=system_instruction,
        temperature=temperature,
        max_output_tokens=max_output_tokens,
    )


if __name__ == "__main__":
    # Test the client
    print("Testing VertexAIClient...")
    
    client = VertexAIClient.get_instance()
    
    # Test simple generation
    response = client.generate("Hello, what is 2+2?")
    print(f"Response: {response}")
    
    # Test with metadata
    result = client.generate_with_metadata("Explain AI in 2 sentences.")
    print(f"Text: {result['text']}")
    print(f"Usage: {result['usage']}")
