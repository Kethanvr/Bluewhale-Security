"""
LLM service module

Provide a unified LLM Calling interface supports:
- Multi-provider support (OpenAI, Claude, Gemini, DeepSeek etc.)
- Prompt Caching(reduce Token consumption)
- Memory Compression(Conversation history compression)
- Streaming output
- Smart retry
"""

from .service import LLMService
from .types import (
    LLMConfig,
    LLMProvider,
    LLMMessage,
    LLMRequest,
    LLMResponse,
    LLMUsage,
    LLMError,
)
from .prompt_cache import (
    PromptCacheManager,
    CacheConfig,
    CacheStrategy,
    CacheStats,
    prompt_cache_manager,
    estimate_tokens,
)
from .memory_compressor import MemoryCompressor

__all__ = [
    # Service
    "LLMService",
    # Types
    "LLMConfig",
    "LLMProvider",
    "LLMMessage",
    "LLMRequest",
    "LLMResponse",
    "LLMUsage",
    "LLMError",
    # Prompt Cache
    "PromptCacheManager",
    "CacheConfig",
    "CacheStrategy",
    "CacheStats",
    "prompt_cache_manager",
    "estimate_tokens",
    # Memory Compression
    "MemoryCompressor",
]
