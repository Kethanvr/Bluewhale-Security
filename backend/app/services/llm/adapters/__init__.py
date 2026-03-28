"""
LLMadapter module

Adapters are divided into two categories:
1. LiteLLM unified adapter - support OpenAI, Claude, Gemini, DeepSeek, Qwen, Zhipu, Moonshot, Ollama
2. native adapter - used for API format-specific providers: Baidu, MiniMax, Doubao
"""

# LiteLLM unified adapter
from .litellm_adapter import LiteLLMAdapter

# native adapter (used for API format-specific providers)
from .baidu_adapter import BaiduAdapter
from .minimax_adapter import MinimaxAdapter
from .doubao_adapter import DoubaoAdapter

__all__ = [
    "LiteLLMAdapter",
    "BaiduAdapter",
    "MinimaxAdapter",
    "DoubaoAdapter",
]
