"""
LLMFactory class - Unified creation and managementLLMadapter

Use LiteLLM As the primary adapter, supports most LLM provider.
for API Format-specific providers (Baidu,MiniMax, bean bag), use the native adapter.
"""

from typing import Dict, List
from .types import LLMConfig, LLMProvider, DEFAULT_MODELS
from .base_adapter import BaseLLMAdapter
from .adapters import (
    LiteLLMAdapter,
    BaiduAdapter,
    MinimaxAdapter,
    DoubaoAdapter,
)


# The provider of the native adapter must be used (API special format)
NATIVE_ONLY_PROVIDERS = {
    LLMProvider.BAIDU,
    LLMProvider.MINIMAX,
    LLMProvider.DOUBAO,
}


class LLMFactory:
    """LLMFactory class"""

    _adapters: Dict[str, BaseLLMAdapter] = {}

    @classmethod
    def create_adapter(cls, config: LLMConfig) -> BaseLLMAdapter:
        """createLLMadapter instance"""
        cache_key = cls._get_cache_key(config)

        # Get from cache
        if cache_key in cls._adapters:
            return cls._adapters[cache_key]

        # Create a new adapter instance
        adapter = cls._instantiate_adapter(config)

        # cache instance
        cls._adapters[cache_key] = adapter

        return adapter

    @classmethod
    def _instantiate_adapter(cls, config: LLMConfig) -> BaseLLMAdapter:
        """Instantiate adapter based on provider type"""
        # If no model is specified, the default model is used
        if not config.model:
            config.model = DEFAULT_MODELS.get(config.provider, "gpt-4o-mini")

        # For providers who must use native adapters
        if config.provider in NATIVE_ONLY_PROVIDERS:
            return cls._create_native_adapter(config)

        # Other providers use LiteLLM
        if LiteLLMAdapter.supports_provider(config.provider):
            return LiteLLMAdapter(config)

        # Unsupported provider
        raise ValueError(f"Not supportedLLMprovider: {config.provider}")

    @classmethod
    def _create_native_adapter(cls, config: LLMConfig) -> BaseLLMAdapter:
        """Create native adapter (only for API Format-specific providers)"""
        native_adapter_map = {
            LLMProvider.BAIDU: BaiduAdapter,
            LLMProvider.MINIMAX: MinimaxAdapter,
            LLMProvider.DOUBAO: DoubaoAdapter,
        }

        adapter_class = native_adapter_map.get(config.provider)
        if not adapter_class:
            raise ValueError(f"Unsupported native adapter provider: {config.provider}")

        return adapter_class(config)

    @classmethod
    def _get_cache_key(cls, config: LLMConfig) -> str:
        """Generate cache key"""
        api_key_prefix = config.api_key[:8] if config.api_key else "no-key"
        return f"{config.provider.value}:{config.model}:{api_key_prefix}"

    @classmethod
    def clear_cache(cls) -> None:
        """clear cache"""
        cls._adapters.clear()

    @classmethod
    def get_supported_providers(cls) -> List[LLMProvider]:
        """Get a list of supported providers"""
        return list(LLMProvider)

    @classmethod
    def get_default_model(cls, provider: LLMProvider) -> str:
        """Get the provider's default model"""
        return DEFAULT_MODELS.get(provider, "gpt-4o-mini")

    @classmethod
    def get_available_models(cls, provider: LLMProvider) -> List[str]:
        """Get a list of available models from a provider (2025latest in year)"""
        models = {
            LLMProvider.GEMINI: [
                "gemini-3-pro",
                "gemini-3.0-deep-think",
                "gemini-2.5-flash",
                "gemini-2.5-pro",
                "gemini-2.5-flash-lite",
                "gemini-2.5-flash-live-api",
                "veo-3.1",
                "veo-3.1-fast",
            ],
            LLMProvider.OPENAI: [
                "gpt-5",
                "gpt-5.1",
                "gpt-5.1-instant",
                "gpt-5.1-codex-max",
                "gpt-4o",
                "gpt-4o-mini",
                "gpt-4.5",
                "o4-mini",
                "o3",
                "o3-mini",
                "gpt-oss-120b",
                "gpt-oss-20b",
            ],
            LLMProvider.CLAUDE: [
                "claude-opus-4.5",
                "claude-sonnet-4.5",
                "claude-haiku-4.5",
                "claude-sonnet-4",
                "claude-opus-4",
                "claude-3.7-sonnet",
                "claude-3.5-sonnet",
                "claude-3.5-haiku",
                "claude-3-opus",
            ],
            LLMProvider.QWEN: [
                "qwen3-max-instruct",
                "qwen3-235b-a22b",
                "qwen3-turbo",
                "qwen3-32b",
                "qwen3-4b",
                "qwen3-embedding-8b",
                "qwen-image",
                "qwen-vl",
                "qwen-audio",
            ],
            LLMProvider.DEEPSEEK: [
                "deepseek-v3.1-terminus",
                "deepseek-r1-70b",
                "deepseek-r1-zero",
                "deepseek-v3.2-exp",
                "deepseek-chat",
                "deepseek-reasoner",
                "deepseek-ocr",
            ],
            LLMProvider.ZHIPU: [
                "glm-4.6",
                "glm-4.6-reap-218b",
                "glm-4.5",
                "glm-4.5v",
                "glm-4.5-air-106b",
                "glm-4-flash",
                "glm-4v-flash",
                "glm-4.1v-thinking",
            ],
            LLMProvider.MOONSHOT: [
                "kimi-k2",
                "kimi-k2-thinking",
                "kimi-k2-instruct-0905",
                "kimi-k1.5",
                "kimi-vl",
                "kimi-dev-72b",
                "kimi-researcher",
                "kimi-linear",
            ],
            LLMProvider.BAIDU: [
                "ernie-4.5",
                "ernie-4.5-21b-a3b-thinking",
                "ernie-4.0-8k",
                "ernie-3.5-8k",
                "ernie-vl",
            ],
            LLMProvider.MINIMAX: [
                "minimax-m2",
                "minimax-01-text",
                "minimax-01-vl",
                "minimax-m1",
                "speech-2.6",
                "hailuo-02",
                "music-1.5",
            ],
            LLMProvider.DOUBAO: [
                "doubao-1.6-pro",
                "doubao-1.5-pro",
                "doubao-seed-code",
                "doubao-seed-1.6",
                "doubao-vision-language",
            ],
            LLMProvider.OLLAMA: [
                "gemma3n:latest",
                "llama3.3-70b",
                "qwen3-8b",
                "gemma3-27b",
                "dolphin-3.0-llama3.1-8b",
                "cogito-v1",
                "deepseek-r1",
                "gpt-oss-120b",
                "llama3.1-405b",
                "mistral-nemo",
                "phi-3",
            ],
        }
        return models.get(provider, [])
