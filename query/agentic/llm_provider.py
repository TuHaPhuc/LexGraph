"""
LLM Provider Abstraction Layer
===============================
Unified interface for Gemini API and Ollama local models.
Each component uses a provider instead of directly calling the SDK.
"""

import os
import json
import logging
from typing import Optional, Tuple, Iterator, Callable
from abc import ABC, abstractmethod

logger = logging.getLogger(__name__)


class LLMProvider(ABC):
    """Abstract base class for LLM providers"""
    
    @abstractmethod
    def generate(
        self,
        prompt: str,
        temperature: float = 0.3,
        max_tokens: int = 16384,
    ) -> str:
        """Generate text from prompt. Returns response text."""
        pass
    
    @abstractmethod
    def generate_with_thinking(
        self,
        prompt: str,
        temperature: float = 0.3,
        max_tokens: int = 16384,
        thinking_level: str = "high",
        show_thinking: bool = True,
    ) -> Tuple[str, str]:
        """Generate text with thinking/reasoning trace.
        Returns (response_text, thinking_text)."""
        pass
    
    @abstractmethod
    def generate_stream(
        self,
        prompt: str,
        temperature: float = 0.3,
        max_tokens: int = 16384,
        thinking_level: str = "high",
        show_thinking: bool = True,
        on_thinking: Optional[Callable[[str], None]] = None,
        on_text: Optional[Callable[[str], None]] = None,
    ) -> Tuple[str, str]:
        """Stream generation with callbacks.
        Returns (full_response_text, full_thinking_text)."""
        pass
    
    @property
    @abstractmethod
    def model_name(self) -> str:
        pass
    
    @property
    @abstractmethod
    def provider_name(self) -> str:
        pass


class GeminiProvider(LLMProvider):
    """Google Gemini API provider (new API + legacy fallback)"""
    
    def __init__(self, model: str = "gemini-2.5-flash-lite", api_key: Optional[str] = None):
        self._model_name = model
        self.api_key = api_key or os.getenv("GEMINI_API_KEY")
        
        # Determine API version
        self._new_api_available = False
        self.client = None
        self.legacy_model = None
        
        try:
            from google import genai as new_genai
            from google.genai import types as genai_types
            self._new_genai = new_genai
            self._genai_types = genai_types
            self._new_api_available = True
        except ImportError:
            self._new_genai = None
            self._genai_types = None
        
        self.use_new_api = self._new_api_available and (
            "gemini-2.5" in model.lower() or "gemini-3" in model.lower()
        )
        
        if self.use_new_api:
            self.client = self._new_genai.Client(api_key=self.api_key)
        else:
            import google.generativeai as legacy_genai
            self._legacy_genai = legacy_genai
            if self.api_key:
                legacy_genai.configure(api_key=self.api_key)
            self.legacy_model = legacy_genai.GenerativeModel(model)
        
        # Check if model supports thinking
        self.supports_thinking = "gemini-3" in model.lower() or "gemini-2.5-pro" in model.lower()
        
        logger.info(f"GeminiProvider initialized: model={model}, new_api={self.use_new_api}, thinking={self.supports_thinking}")
    
    @property
    def model_name(self) -> str:
        return self._model_name
    
    @property
    def provider_name(self) -> str:
        return "gemini"
    
    def generate(self, prompt: str, temperature: float = 0.3, max_tokens: int = 16384) -> str:
        if self.use_new_api and self.client:
            response = self.client.models.generate_content(
                model=self._model_name,
                contents=prompt,
                config=self._genai_types.GenerateContentConfig(
                    temperature=temperature,
                    max_output_tokens=max_tokens,
                )
            )
            return response.text.strip() if response.text else ""
        else:
            response = self.legacy_model.generate_content(
                prompt,
                generation_config=self._legacy_genai.types.GenerationConfig(
                    temperature=temperature,
                    max_output_tokens=max_tokens,
                )
            )
            return response.text.strip() if response.text else ""
    
    def generate_with_thinking(
        self, prompt: str, temperature: float = 0.3, max_tokens: int = 16384,
        thinking_level: str = "high", show_thinking: bool = True,
    ) -> Tuple[str, str]:
        if not self.supports_thinking or not self.use_new_api:
            return self.generate(prompt, temperature, max_tokens), ""
        
        is_gemini_3 = "gemini-3" in self._model_name.lower()
        if is_gemini_3:
            thinking_config = self._genai_types.ThinkingConfig(
                thinking_level=thinking_level,
                include_thoughts=show_thinking,
            )
        else:
            thinking_config = self._genai_types.ThinkingConfig(include_thoughts=True)
        
        response = self.client.models.generate_content(
            model=self._model_name,
            contents=prompt,
            config=self._genai_types.GenerateContentConfig(
                temperature=temperature,
                max_output_tokens=max_tokens,
                thinking_config=thinking_config,
            )
        )
        
        response_text = ""
        thinking_text = ""
        if response.candidates and response.candidates[0].content and response.candidates[0].content.parts:
            for part in response.candidates[0].content.parts:
                if not part.text:
                    continue
                try:
                    if part.thought:
                        thinking_text += part.text
                    else:
                        response_text += part.text
                except AttributeError:
                    response_text += part.text
        
        return response_text, thinking_text
    
    def generate_stream(
        self, prompt: str, temperature: float = 0.3, max_tokens: int = 16384,
        thinking_level: str = "high", show_thinking: bool = True,
        on_thinking: Optional[Callable] = None, on_text: Optional[Callable] = None,
    ) -> Tuple[str, str]:
        if not self.supports_thinking or not self.use_new_api:
            text = self.generate(prompt, temperature, max_tokens)
            if on_text:
                on_text(text)
            return text, ""
        
        is_gemini_3 = "gemini-3" in self._model_name.lower()
        if is_gemini_3:
            thinking_config = self._genai_types.ThinkingConfig(
                thinking_level=thinking_level,
                include_thoughts=show_thinking,
            )
        else:
            thinking_config = self._genai_types.ThinkingConfig(include_thoughts=True)
        
        response_stream = self.client.models.generate_content_stream(
            model=self._model_name,
            contents=prompt,
            config=self._genai_types.GenerateContentConfig(
                temperature=temperature,
                max_output_tokens=max_tokens,
                thinking_config=thinking_config,
            )
        )
        
        full_text = ""
        thinking_text = ""
        
        for chunk in response_stream:
            if chunk.candidates and chunk.candidates[0].content and chunk.candidates[0].content.parts:
                for part in chunk.candidates[0].content.parts:
                    if not part.text:
                        continue
                    try:
                        if part.thought:
                            thinking_text += part.text
                            if on_thinking and show_thinking:
                                on_thinking(part.text)
                        else:
                            full_text += part.text
                            if on_text:
                                on_text(part.text)
                    except AttributeError:
                        full_text += part.text
                        if on_text:
                            on_text(part.text)
        
        return full_text, thinking_text


class OllamaProvider(LLMProvider):
    """Ollama local model provider"""
    
    def __init__(self, model: str = "qwen3:8b", host: str = "http://localhost:11434"):
        self._model_name = model
        self.host = host
        
        try:
            import ollama
            self._ollama = ollama
            self._client = ollama.Client(host=host)
            logger.info(f"OllamaProvider initialized: model={model}, host={host}")
        except ImportError:
            raise ImportError("ollama package not installed. Run: pip install ollama")
    
    @property
    def model_name(self) -> str:
        return self._model_name
    
    @property
    def provider_name(self) -> str:
        return "ollama"
    
    def generate(self, prompt: str, temperature: float = 0.3, max_tokens: int = 16384) -> str:
        response = self._client.chat(
            model=self._model_name,
            messages=[{"role": "user", "content": prompt}],
            options={"temperature": temperature, "num_predict": max_tokens},
            think=False,  # No thinking for simple generation
        )
        return response.message.content.strip() if response.message.content else ""
    
    def generate_with_thinking(
        self, prompt: str, temperature: float = 0.3, max_tokens: int = 16384,
        thinking_level: str = "high", show_thinking: bool = True,
    ) -> Tuple[str, str]:
        response = self._client.chat(
            model=self._model_name,
            messages=[
                {"role": "system", "content": "Bạn là trợ lý pháp luật Việt Nam. Hãy suy nghĩ và phân tích bằng tiếng Việt. Luôn trả lời bằng tiếng Việt."},
                {"role": "user", "content": prompt}
            ],
            options={"temperature": temperature, "num_predict": max_tokens},
            think=True,
        )
        text = response.message.content.strip() if response.message.content else ""
        thinking = ""
        if show_thinking and hasattr(response.message, 'thinking') and response.message.thinking:
            thinking = response.message.thinking
        return text, thinking
    
    def generate_stream(
        self, prompt: str, temperature: float = 0.3, max_tokens: int = 16384,
        thinking_level: str = "high", show_thinking: bool = True,
        on_thinking: Optional[Callable] = None, on_text: Optional[Callable] = None,
    ) -> Tuple[str, str]:
        stream = self._client.chat(
            model=self._model_name,
            messages=[
                {"role": "system", "content": "Bạn là trợ lý pháp luật Việt Nam. Hãy suy nghĩ và phân tích bằng tiếng Việt. Luôn trả lời bằng tiếng Việt."},
                {"role": "user", "content": prompt}
            ],
            options={"temperature": temperature, "num_predict": max_tokens},
            think=True,
            stream=True,
        )
        
        full_text = ""
        thinking_text = ""
        
        for chunk in stream:
            msg = chunk.message
            # Thinking content
            if hasattr(msg, 'thinking') and msg.thinking:
                thinking_text += msg.thinking
                if on_thinking and show_thinking:
                    on_thinking(msg.thinking)
            # Regular content
            if msg.content:
                full_text += msg.content
                if on_text:
                    on_text(msg.content)
        
        return full_text, thinking_text


class OpenAIProvider(LLMProvider):
    """OpenAI Chat Completions provider (e.g. gpt-4o-mini). No native thinking trace."""

    _SYSTEM = ("Bạn là trợ lý pháp luật Việt Nam. Hãy phân tích và luôn trả lời bằng tiếng Việt, "
               "chính xác và có trích dẫn điều luật khi phù hợp.")

    def __init__(self, model: str = "gpt-4o-mini", api_key: Optional[str] = None):
        self._model_name = model
        self.api_key = api_key or os.getenv("OPENAI_API_KEY")
        try:
            from openai import OpenAI
        except ImportError:
            raise ImportError("openai package not installed. Run: pip install openai")
        self.client = OpenAI(api_key=self.api_key)
        logger.info(f"OpenAIProvider initialized: model={model}")

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def provider_name(self) -> str:
        return "openai"

    def _is_reasoning(self) -> bool:
        # gpt-5 family and o-series are reasoning models: no custom temperature,
        # and they use max_completion_tokens instead of max_tokens.
        m = self._model_name.lower()
        return m.startswith(("gpt-5", "o1", "o3", "o4"))

    def _create(self, prompt: str, temperature: float, max_tokens: int, stream: bool = False):
        kwargs = dict(
            model=self._model_name,
            messages=[
                {"role": "system", "content": self._SYSTEM},
                {"role": "user", "content": prompt},
            ],
            stream=stream,
        )
        if self._is_reasoning():
            # Reasoning models: only default temperature (1); reasoning tokens count
            # toward the completion budget, so give it generous room.
            kwargs["max_completion_tokens"] = max(max_tokens, 16384)
        else:
            kwargs["temperature"] = temperature
            kwargs["max_tokens"] = max_tokens
        return self.client.chat.completions.create(**kwargs)

    def generate(self, prompt: str, temperature: float = 0.3, max_tokens: int = 16384) -> str:
        resp = self._create(prompt, temperature, max_tokens)
        content = resp.choices[0].message.content
        return content.strip() if content else ""

    def generate_with_thinking(
        self, prompt: str, temperature: float = 0.3, max_tokens: int = 16384,
        thinking_level: str = "high", show_thinking: bool = True,
    ) -> Tuple[str, str]:
        # gpt-4o-mini has no separate thinking trace
        return self.generate(prompt, temperature, max_tokens), ""

    def generate_stream(
        self, prompt: str, temperature: float = 0.3, max_tokens: int = 16384,
        thinking_level: str = "high", show_thinking: bool = True,
        on_thinking: Optional[Callable] = None, on_text: Optional[Callable] = None,
    ) -> Tuple[str, str]:
        stream = self._create(prompt, temperature, max_tokens, stream=True)
        full_text = ""
        for chunk in stream:
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta
            piece = getattr(delta, "content", None)
            if piece:
                full_text += piece
                if on_text:
                    on_text(piece)
        return full_text, ""


def _looks_like_openai(model: str) -> bool:
    m = (model or "").lower()
    return m.startswith(("gpt", "chatgpt", "o1", "o3", "o4", "openai")) or "gpt-" in m


def create_provider(config: dict, api_key: Optional[str] = None, ollama_host: Optional[str] = None) -> LLMProvider:
    """
    Factory function to create an LLM provider from config dict.

    Args:
        config: {"provider": "gemini"|"openai"|"ollama", "model": "model-name"}
        api_key: Optional API key (Gemini). OpenAI reads OPENAI_API_KEY from env.
        ollama_host: Override Ollama host URL (default from config or env OLLAMA_HOST)

    Returns:
        LLMProvider instance

    Note: the model name takes priority — a "gpt-*"/o-series model routes to OpenAI
    even if the caller passed provider="gemini" (engine hardcodes that default).
    """
    provider_type = config.get("provider", "gemini")
    model = config.get("model", "gemini-2.5-flash-lite")

    # Model name overrides an inaccurate provider hint.
    if _looks_like_openai(model):
        provider_type = "openai"

    if provider_type == "ollama":
        host = ollama_host or config.get("host") or os.getenv("OLLAMA_HOST", "http://localhost:11434")
        return OllamaProvider(model=model, host=host)
    elif provider_type == "openai":
        return OpenAIProvider(model=model, api_key=os.getenv("OPENAI_API_KEY"))
    else:
        return GeminiProvider(model=model, api_key=api_key)
