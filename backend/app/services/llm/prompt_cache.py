"""
Prompt Caching module

To support caching LLM(such as Anthropic Claude) provided Prompt Caching function.
Reduce duplication of processing by adding cache tags to system prompts and early conversations,
significantly reduced Token Consumption and response latency.

supported LLM:
- Anthropic Claude (claude-3-5-sonnet, claude-3-opus, claude-3-haiku)
- OpenAI (Partial model support)

caching strategy:
- short conversation (<10wheel): Only cache system prompt words
- Medium dialogue (10-30wheel): Search related knowledge + before5Security error: Path out of bounds
- long conversation (>30wheel): Multiple cache points, dynamic adjustment
"""

import logging
from typing import Dict, Any, List, Optional, Tuple
from dataclasses import dataclass, field
from enum import Enum

from .tokenizer import TokenEstimator

logger = logging.getLogger(__name__)


class CacheStrategy(str, Enum):
    """caching strategy"""
    NONE = "none"                    # Do not cache
    SYSTEM_ONLY = "system_only"      # Only cache system prompt words
    SYSTEM_AND_EARLY = "system_early"  # Caching system prompt words and early dialogue
    MULTI_POINT = "multi_point"      # Multiple cache points


@dataclass
class CacheConfig:
    """Cache configuration"""
    enabled: bool = True
    strategy: CacheStrategy = CacheStrategy.SYSTEM_AND_EARLY
    
    # cache threshold
    min_system_prompt_tokens: int = 1000  # System prompt word minimum token Enable caching
    early_messages_count: int = 5         # Number of cached messages from earlier conversations
    
    # Multiple cache point configuration
    multi_point_interval: int = 10        # Multi-cache point interval (number of messages)
    max_cache_points: int = 4             # Maximum number of cache points


@dataclass
class CacheStats:
    """cache statistics"""
    cache_hits: int = 0
    cache_misses: int = 0
    cached_tokens: int = 0
    total_tokens: int = 0
    
    @property
    def hit_rate(self) -> float:
        total = self.cache_hits + self.cache_misses
        return self.cache_hits / total if total > 0 else 0.0
    
    @property
    def token_savings(self) -> float:
        return self.cached_tokens / self.total_tokens if self.total_tokens > 0 else 0.0


class PromptCacheManager:
    """
    Prompt cache manager
    
    responsible:
    1. Detection LLM Whether to support caching
    2. Choose caching strategy based on conversation length
    3. Add cache tag to message
    4. Statistics caching effect
    """
    
    # Cached models
    CACHEABLE_MODELS = {
        # Anthropic Claude
        "claude-3-5-sonnet": True,
        "claude-3-5-sonnet-20241022": True,
        "claude-3-opus": True,
        "claude-3-opus-20240229": True,
        "claude-3-haiku": True,
        "claude-3-haiku-20240307": True,
        "claude-3-sonnet": True,
        "claude-3-sonnet-20240229": True,
        # OpenAI (Partially supported)
        "gpt-4-turbo": False,  # Not supported yet
        "gpt-4o": False,
        "gpt-4o-mini": False,
    }
    
    # Anthropic cache tag
    ANTHROPIC_CACHE_CONTROL = {"type": "ephemeral"}
    
    def __init__(self, config: Optional[CacheConfig] = None):
        self.config = config or CacheConfig()
        self.stats = CacheStats()
        self._cache_enabled_for_session = True
    
    def supports_caching(self, model: str, provider: str) -> bool:
        """
        Check if the model supports caching
        
        Args:
            model: Model name
            provider: Provider name
            
        Returns:
            Whether to support caching
        """
        if not self.config.enabled:
            return False
        
        # Anthropic Claude Support caching
        if provider.lower() in ["anthropic", "claude"]:
            # Check model name
            for cacheable_model in self.CACHEABLE_MODELS:
                if cacheable_model in model.lower():
                    return self.CACHEABLE_MODELS.get(cacheable_model, False)
        
        return False
    
    def determine_strategy(
        self,
        messages: List[Dict[str, Any]],
        system_prompt_tokens: int = 0,
    ) -> CacheStrategy:
        """
        Determine caching strategy based on conversation state
        
        Args:
            messages: Message list
            system_prompt_tokens: system prompt word token number
            
        Returns:
            caching strategy
        """
        if not self.config.enabled:
            return CacheStrategy.NONE
        
        # System prompt word is too short and not worth caching
        if system_prompt_tokens < self.config.min_system_prompt_tokens:
            return CacheStrategy.NONE
        
        message_count = len(messages)
        
        # Short dialogue: only cache system prompt words
        if message_count < 10:
            return CacheStrategy.SYSTEM_ONLY
        
        # Medium dialogue: Caching system prompt words and early dialogue
        if message_count < 30:
            return CacheStrategy.SYSTEM_AND_EARLY
        
        # Long conversations: multiple cache points
        return CacheStrategy.MULTI_POINT
    
    def add_cache_markers_anthropic(
        self,
        messages: List[Dict[str, Any]],
        strategy: CacheStrategy,
    ) -> List[Dict[str, Any]]:
        """
        for Anthropic Claude Add cache tag to message
        
        Anthropic cache format:
        - in content used in cache_control Field
        - support text type content block
        
        Args:
            messages: Original message list
            strategy: caching strategy
            
        Returns:
            List of messages with cache tag added
        """
        if strategy == CacheStrategy.NONE:
            return messages
        
        cached_messages = []
        
        for i, msg in enumerate(messages):
            new_msg = msg.copy()
            
            # System prompt word cache
            if msg.get("role") == "system":
                new_msg = self._add_cache_to_message(new_msg)
                cached_messages.append(new_msg)
                continue
            
            # Early conversation caching
            if strategy in [CacheStrategy.SYSTEM_AND_EARLY, CacheStrategy.MULTI_POINT]:
                if i <= self.config.early_messages_count:
                    new_msg = self._add_cache_to_message(new_msg)
            
            # Multiple cache points
            if strategy == CacheStrategy.MULTI_POINT:
                if i > 0 and i % self.config.multi_point_interval == 0:
                    cache_point_count = i // self.config.multi_point_interval
                    if cache_point_count <= self.config.max_cache_points:
                        new_msg = self._add_cache_to_message(new_msg)
            
            cached_messages.append(new_msg)
        
        return cached_messages
    
    def _add_cache_to_message(self, msg: Dict[str, Any]) -> Dict[str, Any]:
        """
        Add a cache tag to a single message
        
        Args:
            msg: original message
            
        Returns:
            Messages with cache tag added
        """
        content = msg.get("content", "")
        
        # if content is a string, converted to content block Try a smaller scope of operations
        if isinstance(content, str):
            msg["content"] = [
                {
                    "type": "text",
                    "text": content,
                    "cache_control": self.ANTHROPIC_CACHE_CONTROL,
                }
            ]
        elif isinstance(content, list):
            # Already content block Format, for the last block Add cache
            if content:
                last_block = content[-1]
                if isinstance(last_block, dict):
                    last_block["cache_control"] = self.ANTHROPIC_CACHE_CONTROL
        
        return msg
    
    def process_messages(
        self,
        messages: List[Dict[str, Any]],
        model: str,
        provider: str,
        system_prompt_tokens: int = 0,
    ) -> Tuple[List[Dict[str, Any]], bool]:
        """
        Process messages and add cache tags
        
        Args:
            messages: Original message list
            model: Model name
            provider: Provider name
            system_prompt_tokens: System prompt word token number
            
        Returns:
            (Processed message list, Whether caching is enabled)
        """
        if not self.supports_caching(model, provider):
            return messages, False
        
        strategy = self.determine_strategy(messages, system_prompt_tokens)
        
        if strategy == CacheStrategy.NONE:
            return messages, False
        
        # Choose caching method based on provider
        if provider.lower() in ["anthropic", "claude"]:
            cached_messages = self.add_cache_markers_anthropic(messages, strategy)
            logger.debug(f"Applied {strategy.value} caching strategy for Anthropic")
            return cached_messages, True
        
        return messages, False
    
    def update_stats(
        self,
        cache_creation_input_tokens: int = 0,
        cache_read_input_tokens: int = 0,
        total_input_tokens: int = 0,
    ):
        """
        Update cache statistics
        
        Args:
            cache_creation_input_tokens: Cache created token number
            cache_read_input_tokens: Cache read token number
            total_input_tokens: total input token number
        """
        if cache_read_input_tokens > 0:
            self.stats.cache_hits += 1
            self.stats.cached_tokens += cache_read_input_tokens
        else:
            self.stats.cache_misses += 1
        
        self.stats.total_tokens += total_input_tokens
    
    def get_stats_summary(self) -> Dict[str, Any]:
        """Get cache statistics summary"""
        return {
            "cache_hits": self.stats.cache_hits,
            "cache_misses": self.stats.cache_misses,
            "hit_rate": f"{self.stats.hit_rate:.2%}",
            "cached_tokens": self.stats.cached_tokens,
            "total_tokens": self.stats.total_tokens,
            "token_savings": f"{self.stats.token_savings:.2%}",
        }


# Global cache manager instance
prompt_cache_manager = PromptCacheManager()


def estimate_tokens(text: str, model: str = "gpt-4") -> int:
    """
    Estimated text token Quantity

    UseTokenEstimatorMake an accurate count (tiktoken) or improved heuristic estimation.

    Args:
        text: text content
        model: Model name

    Returns:
        TokenQuantity
    """
    return TokenEstimator.count_tokens(text, model)
