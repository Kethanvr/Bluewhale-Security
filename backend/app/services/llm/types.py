"""
LLMService type definition
"""

from enum import Enum
from typing import Optional, Dict, Any, List
from dataclasses import dataclass, field


class LLMProvider(str, Enum):
    """supportedLLMProvider type"""
    GEMINI = "gemini"        # Google Gemini
    OPENAI = "openai"        # OpenAI (GPTSeries)
    CLAUDE = "claude"        # Anthropic Claude
    QWEN = "qwen"            # Alibaba Cloud Tongyi Qianwen
    DEEPSEEK = "deepseek"    # DeepSeek
    ZHIPU = "zhipu"          # Wisdom spectrumAI (GLMSeries)
    MOONSHOT = "moonshot"    # dark side of the moon Kimi
    BAIDU = "baidu"          # Baidu Wenxin Yiyan
    MINIMAX = "minimax"      # MiniMax
    DOUBAO = "doubao"        # Byte bean bag
    OLLAMA = "ollama"        # Ollama local large model


@dataclass
class LLMConfig:
    """LLMConfiguration"""
    provider: LLMProvider
    api_key: str
    model: str
    base_url: Optional[str] = None
    timeout: int = 300
    temperature: float = 0.2
    max_tokens: int = 4096
    top_p: float = 1.0
    frequency_penalty: float = 0
    presence_penalty: float = 0
    custom_headers: Dict[str, str] = field(default_factory=dict)


@dataclass
class LLMMessage:
    """LLMrequest message"""
    role: str  # 'system', 'user', 'assistant'
    content: str


@dataclass
class LLMRequest:
    """LLMRequest parameters"""
    messages: List[LLMMessage]
    temperature: Optional[float] = None
    max_tokens: Optional[int] = None
    top_p: Optional[float] = None
    stream: bool = False


@dataclass
class LLMUsage:
    """Tokenusage statistics"""
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int


@dataclass
class LLMResponse:
    """LLMresponse"""
    content: str
    model: Optional[str] = None
    usage: Optional[LLMUsage] = None
    finish_reason: Optional[str] = None


class LLMError(Exception):
    """LLMError"""
    def __init__(
        self,
        message: str,
        provider: Optional[LLMProvider] = None,
        status_code: Optional[int] = None,
        original_error: Optional[Any] = None,
        api_response: Optional[str] = None
    ):
        super().__init__(message)
        self.provider = provider
        self.status_code = status_code
        self.original_error = original_error
        self.api_response = api_response  # API The original error message returned by the server


# Default model for each platform (2025Latest recommendation of the year)
DEFAULT_MODELS: Dict[LLMProvider, str] = {
    LLMProvider.GEMINI: "gemini-3-pro",
    LLMProvider.OPENAI: "gpt-5",
    LLMProvider.CLAUDE: "claude-sonnet-4.5",
    LLMProvider.QWEN: "qwen3-max-instruct",
    LLMProvider.DEEPSEEK: "deepseek-v3.1-terminus",
    LLMProvider.ZHIPU: "glm-4.6",
    LLMProvider.MOONSHOT: "kimi-k2",
    LLMProvider.BAIDU: "ernie-4.5",
    LLMProvider.MINIMAX: "minimax-m2",
    LLMProvider.DOUBAO: "doubao-1.6-pro",
    LLMProvider.OLLAMA: "gemma3n:latest",
}


# Each platformAPIendpoint
DEFAULT_BASE_URLS: Dict[LLMProvider, str] = {
    LLMProvider.OPENAI: "https://api.openai.com/v1",
    LLMProvider.QWEN: "https://dashscope.aliyuncs.com/compatible-mode/v1",
    LLMProvider.DEEPSEEK: "https://api.deepseek.com",
    LLMProvider.ZHIPU: "https://open.bigmodel.cn/api/paas/v4",
    LLMProvider.MOONSHOT: "https://api.moonshot.cn/v1",
    LLMProvider.BAIDU: "https://aip.baidubce.com/rpc/2.0/ai_custom/v1",
    LLMProvider.MINIMAX: "https://api.minimax.chat/v1",
    LLMProvider.DOUBAO: "https://ark.cn-beijing.volces.com/api/v3",
    LLMProvider.OLLAMA: "http://localhost:11434/v1",
    LLMProvider.GEMINI: "https://generativelanguage.googleapis.com/v1beta",
    LLMProvider.CLAUDE: "https://api.anthropic.com/v1",
}






