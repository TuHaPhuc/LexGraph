"""
Gemini API Wrappers for Legal Knowledge Graph
==============================================
Wrappers cho Gemini Embedding và LLM functions.
Dùng cho ChromaDB vector storage và LLM Summarization.
Supports both Vertex AI (preferred) and Gemini API (legacy).
"""

import os
import asyncio
import logging
from typing import List, Optional, Callable
from pathlib import Path

logger = logging.getLogger(__name__)

# Set credentials path before importing google libraries
_CREDENTIALS_PATH = Path(__file__).parent.parent / "config" / "application_default_credentials.json"
if _CREDENTIALS_PATH.exists():
    os.environ.setdefault("GOOGLE_APPLICATION_CREDENTIALS", str(_CREDENTIALS_PATH))

# Import Google Generative AI (legacy)
try:
    import google.generativeai as genai
    from google.generativeai import types
    GENAI_AVAILABLE = True
except ImportError:
    GENAI_AVAILABLE = False
    logger.warning("google-generativeai not available. Install with: pip install google-generativeai")

# Import Vertex AI client
try:
    from utils.vertex_client import VertexAIClient, VertexAIConfig
    VERTEX_AVAILABLE = True
except ImportError:
    VERTEX_AVAILABLE = False

try:
    import numpy as np
    NUMPY_AVAILABLE = True
except ImportError:
    NUMPY_AVAILABLE = False


# ==========================================================================
# EMBEDDING CLASS DISABLED - NOT USED IN CURRENT GRAPH BUILDING/QUERY FLOW
# The knowledge graph is built and queried using Neo4j directly.
# Vector search via ChromaDB embeddings is not used.
# ==========================================================================
# class GeminiEmbeddingFunc:
#     """
#     Gemini embedding function compatible with ChromaDB/NanoVec.
#     Supports both Vertex AI (preferred) and Gemini API (legacy).
#     
#     Usage:
#         embedding_func = GeminiEmbeddingFunc()  # Uses Vertex AI by default
#         embeddings = embedding_func(["text1", "text2"])
#     """
#     
#     def __init__(
#         self,
#         api_key: Optional[str] = None,
#         model: str = "text-embedding-004",
#         embedding_dim: int = 768,
#         task_type: str = "RETRIEVAL_DOCUMENT",
#         max_batch_size: int = 100,
#         use_vertex: bool = True
#     ):
#         """
#         Initialize Gemini embedding function.
#         
#         Args:
#             api_key: Gemini API key (only needed if use_vertex=False)
#             model: Embedding model name
#             embedding_dim: Output dimension (768 for text-embedding-004)
#             task_type: Task type for embedding optimization
#             max_batch_size: Maximum texts per batch
#             use_vertex: Whether to use Vertex AI (default: True)
#         """
#         self.model = model
#         self.embedding_dim = embedding_dim
#         self.task_type = task_type
#         self.max_batch_size = max_batch_size
#         self.use_vertex = use_vertex and VERTEX_AVAILABLE
#         
#         if self.use_vertex:
#             # Use Vertex AI client
#             from utils.vertex_client import VertexAIClient, VertexAIConfig
#             config = VertexAIConfig()
#             self.vertex_client = VertexAIClient.get_instance(config)
#             logger.info(f"Initialized GeminiEmbeddingFunc with Vertex AI: model={model}, dim={embedding_dim}")
#         else:
#             # Use legacy Gemini API
#             if not GENAI_AVAILABLE:
#                 raise ImportError("google-generativeai required. Install with: pip install google-generativeai")
#             
#             self.api_key = api_key or os.getenv("GEMINI_API_KEY")
#             if not self.api_key:
#                 raise ValueError("GEMINI_API_KEY required when use_vertex=False")
#             
#             genai.configure(api_key=self.api_key)
#             logger.info(f"Initialized GeminiEmbeddingFunc with Gemini API: model={model}, dim={embedding_dim}")
#     
#     def __call__(self, texts: List[str]) -> List[List[float]]:
#         """
#         Generate embeddings for texts (sync version).
#         
#         Args:
#             texts: List of texts to embed
#             
#         Returns:
#             List of embedding vectors
#         """
#         if not texts:
#             return []
#         
#         # Process in batches
#         all_embeddings = []
#         for i in range(0, len(texts), self.max_batch_size):
#             batch = texts[i:i + self.max_batch_size]
#             batch_embeddings = self._embed_batch(batch)
#             all_embeddings.extend(batch_embeddings)
#         
#         return all_embeddings
#     
#     async def acall(self, texts: List[str]) -> List[List[float]]:
#         """
#         Generate embeddings for texts (async version).
#         
#         Args:
#             texts: List of texts to embed
#             
#         Returns:
#             List of embedding vectors
#         """
#         if not texts:
#             return []
#         
#         # Process in batches
#         all_embeddings = []
#         for i in range(0, len(texts), self.max_batch_size):
#             batch = texts[i:i + self.max_batch_size]
#             batch_embeddings = await asyncio.to_thread(self._embed_batch, batch)
#             all_embeddings.extend(batch_embeddings)
#         
#         return all_embeddings
#     
#     def _embed_batch(self, texts: List[str]) -> List[List[float]]:
#         """Generate embeddings for a batch of texts"""
#         try:
#             if self.use_vertex:
#                 # Use Vertex AI
#                 return self.vertex_client.embed(texts)
#             
#             # Use legacy Gemini API
#             response = genai.embed_content(
#                 model=f"models/{self.model}",
#                 content=texts,
#                 task_type=self.task_type,
#                 output_dimensionality=self.embedding_dim
#             )
#             
#             # Extract embeddings - handle both object and dict response
#             # When content is a list, response['embedding'] is already List[List[float]]
#             embeddings = []
#             if isinstance(response, dict):
#                 # Dict response
#                 if 'embedding' in response:
#                     emb = response['embedding']
#                     # Check if already nested (list of texts returns [[...], [...], ...])
#                     if emb and isinstance(emb[0], list):
#                         embeddings = emb  # Already [[...], [...], ...]
#                     else:
#                         embeddings = [emb]  # Single text: [...] -> [[...]]
#                 elif 'embeddings' in response:
#                     embeddings = response['embeddings']
#                 else:
#                     raise ValueError(f"Unexpected dict response keys: {response.keys()}")
#             elif hasattr(response, 'embedding'):
#                 emb = response.embedding
#                 if emb and isinstance(emb[0], list):
#                     embeddings = emb
#                 else:
#                     embeddings = [emb]
#             elif hasattr(response, 'embeddings'):
#                 # Multiple texts return list
#                 embeddings = [e for e in response.embeddings]
#             else:
#                 raise ValueError(f"Unexpected response format: {type(response)}")
#             
#             # Normalize embeddings
#             if NUMPY_AVAILABLE:
#                 embeddings_np = np.array(embeddings, dtype=np.float32)
#                 norms = np.linalg.norm(embeddings_np, axis=1, keepdims=True)
#                 norms = np.where(norms == 0, 1, norms)
#                 embeddings = (embeddings_np / norms).tolist()
#             
#             return embeddings
#             
#         except Exception as e:
#             logger.error(f"Error generating embeddings: {e}")
#             # Return zero embeddings on error
#             return [[0.0] * self.embedding_dim for _ in texts]
# ==========================================================================
# END OF DISABLED EMBEDDING CLASS
# ==========================================================================


class GeminiLLMFunc:
    """
    Gemini LLM function compatible with LLMSummarizer.
    Supports both Vertex AI (preferred) and Gemini API (legacy).
    
    Usage:
        llm_func = GeminiLLMFunc()  # Uses Vertex AI by default
        result = await llm_func("Summarize this text...")
    """
    
    def __init__(
        self,
        api_key: Optional[str] = None,
        model_name: str = "gemini-2.5-flash",
        temperature: float = 0.3,
        max_tokens: int = 8192,
        use_vertex: bool = True,
    ):
        """
        Initialize Gemini LLM function.
        
        Args:
            api_key: Gemini API key (only needed if use_vertex=False)
            model_name: Model to use
            temperature: Generation temperature
            max_tokens: Maximum output tokens
            use_vertex: Whether to use Vertex AI (default: True)
        """
        if not GENAI_AVAILABLE and not VERTEX_AVAILABLE:
            raise ImportError("google-generativeai or google-genai required")
        
        self.model_name = model_name
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.use_vertex = use_vertex and VERTEX_AVAILABLE
        
        if self.use_vertex:
            # Use Vertex AI
            config = VertexAIConfig(
                model_name=model_name,
                temperature=temperature,
                max_output_tokens=max_tokens,
            )
            self.vertex_client = VertexAIClient.get_instance(config)
            logger.info(f"Initialized GeminiLLMFunc with Vertex AI: model={model_name}")
        else:
            # Use legacy Gemini API
            self.api_key = api_key or os.getenv("GEMINI_API_KEY")
            if not self.api_key:
                raise ValueError("GEMINI_API_KEY required when use_vertex=False")
            
            genai.configure(api_key=self.api_key)
            self.model = genai.GenerativeModel(
                model_name=model_name,
                generation_config=genai.GenerationConfig(
                    temperature=temperature,
                    max_output_tokens=max_tokens
                )
            )
            logger.info(f"Initialized GeminiLLMFunc with Gemini API: model={model_name}")
    
    def __call__(self, prompt: str) -> str:
        """
        Generate completion for prompt (sync version).
        
        Args:
            prompt: Input prompt
            
        Returns:
            Generated text
        """
        try:
            if self.use_vertex:
                # Use Vertex AI (sync)
                response = self.vertex_client.generate(prompt)
                return response.strip()
            else:
                # Use legacy Gemini API (sync)
                response = self.model.generate_content(prompt)
                return response.text.strip()
        except Exception as e:
            logger.error(f"Error generating completion: {e}")
            return ""
    
    async def acall(self, prompt: str) -> str:
        """
        Generate completion for prompt (async version).
        
        Args:
            prompt: Input prompt
            
        Returns:
            Generated text
        """
        try:
            if self.use_vertex:
                # Use Vertex AI
                response = await asyncio.to_thread(
                    self.vertex_client.generate,
                    prompt,
                )
                return response.strip()
            else:
                # Use legacy Gemini API
                response = await asyncio.to_thread(
                    self.model.generate_content,
                    prompt
                )
                return response.text.strip()
        except Exception as e:
            logger.error(f"Error generating completion: {e}")
            return ""


def simple_vietnamese_tokenizer(text: str) -> int:
    """
    Simple Vietnamese tokenizer - approximates token count.
    Vietnamese averages ~1.3 tokens per word due to diacritics.
    
    Args:
        text: Input text
        
    Returns:
        Estimated token count
    """
    if not text:
        return 0
    words = text.split()
    return int(len(words) * 1.3)


# Factory functions
# ==========================================================================
# create_embedding_func DISABLED - NOT USED IN CURRENT FLOW
# ==========================================================================
# def create_embedding_func(
#     api_key: Optional[str] = None,
#     embedding_dim: int = 768,
#     use_vertex: bool = True,
# ) -> GeminiEmbeddingFunc:
#     """Create Gemini embedding function from environment or param"""
#     return GeminiEmbeddingFunc(
#         api_key=api_key,
#         embedding_dim=embedding_dim,
#         use_vertex=use_vertex,
#     )


def create_llm_func(
    api_key: Optional[str] = None,
    model_name: str = "gemini-2.5-flash",
    temperature: float = 0.3,
    use_vertex: bool = True,
) -> GeminiLLMFunc:
    """Create Gemini LLM function from environment or param"""
    return GeminiLLMFunc(
        api_key=api_key,
        model_name=model_name,
        temperature=temperature,
        use_vertex=use_vertex,
    )


if __name__ == "__main__":
    # Test LLM function only (embedding disabled)
    
    def test():
        # Embedding tests disabled
        # print("Testing GeminiEmbeddingFunc...")
        # try:
        #     embed_func = GeminiEmbeddingFunc()
        #     texts = ["Người lao động là công dân Việt Nam", "Bộ luật Lao động"]
        #     embeddings = embed_func(texts)
        #     print(f"Generated {len(embeddings)} embeddings, dim={len(embeddings[0])}")
        # except Exception as e:
        #     print(f"Error: {e}")
        
        print("Testing GeminiLLMFunc with Vertex AI...")
        try:
            llm_func = GeminiLLMFunc(use_vertex=True)
            result = llm_func("Xin chào, bạn là ai?")  # sync call
            print(f"Response: {result[:100]}...")
        except Exception as e:
            print(f"Error: {e}")
        
        print("\nTesting tokenizer...")
        text = "Người lao động có quyền làm việc và được bảo vệ quyền lợi"
        tokens = simple_vietnamese_tokenizer(text)
        print(f"Text: {text}")
        print(f"Estimated tokens: {tokens}")
    
    test()
