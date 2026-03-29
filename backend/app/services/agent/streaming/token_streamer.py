"""
LLM Token Streaming output processor
Support multiple LLM Provider's streaming output
"""

import asyncio
import logging
from typing import Any, Dict, Optional, AsyncGenerator, Callable
from dataclasses import dataclass
from datetime import datetime, timezone

logger = logging.getLogger(__name__)


@dataclass
class TokenChunk:
    """Token block"""
    content: str
    token_count: int = 1
    finish_reason: Optional[str] = None
    model: Optional[str] = None
    
    # Statistics
    accumulated_content: str = ""
    total_tokens: int = 0


class TokenStreamer:
    """
    LLM Token Streaming output processor
    
    best practices:
    1. Use LiteLLM of streaming API
    2. Send each in real time Token
    3. Track cumulative content and Token Use
    4. Support interrupts and timeouts
    """
    
    def __init__(
        self,
        model: str,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        on_token: Optional[Callable[[TokenChunk], None]] = None,
    ):
        self.model = model
        self.api_key = api_key
        self.base_url = base_url
        self.on_token = on_token
        
        self._cancelled = False
        self._accumulated_content = ""
        self._total_tokens = 0
    
    def cancel(self):
        """Cancel streaming output"""
        self._cancelled = True
    
    async def stream_completion(
        self,
        messages: list[Dict[str, str]],
        temperature: float = 0.1,
        max_tokens: int = 4096,
    ) -> AsyncGenerator[TokenChunk, None]:
        """
        Streaming call LLM
        
        Args:
            messages: Message list
            temperature: temperature
            max_tokens: maximum Token number
            
        Yields:
            TokenChunk: Token block
        """
        try:
            import litellm
            
            response = await litellm.acompletion(
                model=self.model,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
                api_key=self.api_key,
                base_url=self.base_url,
                stream=True,  # Enable streaming output
            )
            
            async for chunk in response:
                if self._cancelled:
                    break
                
                # Extract content
                content = ""
                finish_reason = None
                
                if hasattr(chunk, "choices") and chunk.choices:
                    choice = chunk.choices[0]
                    if hasattr(choice, "delta") and choice.delta:
                        content = getattr(choice.delta, "content", "") or ""
                    finish_reason = getattr(choice, "finish_reason", None)
                
                if content:
                    self._accumulated_content += content
                    self._total_tokens += 1
                    
                    token_chunk = TokenChunk(
                        content=content,
                        token_count=1,
                        finish_reason=finish_reason,
                        model=self.model,
                        accumulated_content=self._accumulated_content,
                        total_tokens=self._total_tokens,
                    )
                    
                    # callback
                    if self.on_token:
                        self.on_token(token_chunk)
                    
                    yield token_chunk
                
                # Check if completed
                if finish_reason:
                    break
                    
        except asyncio.CancelledError:
            logger.info("Token streaming cancelled")
            raise
            
        except Exception as e:
            logger.error(f"Token streaming error: {e}")
            raise
    
    async def stream_with_tools(
        self,
        messages: list[Dict[str, str]],
        tools: list[Dict[str, Any]],
        temperature: float = 0.1,
        max_tokens: int = 4096,
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """
        Streaming output with tool calls
        
        Args:
            messages: Message list
            tools: tool definition list
            temperature: temperature
            max_tokens: maximum Token number
            
        Yields:
            contains token or tool_call dictionary
        """
        try:
            import litellm
            
            response = await litellm.acompletion(
                model=self.model,
                messages=messages,
                tools=tools,
                temperature=temperature,
                max_tokens=max_tokens,
                api_key=self.api_key,
                base_url=self.base_url,
                stream=True,
            )
            
            # tool call accumulator
            tool_calls_accumulator: Dict[int, Dict] = {}
            
            async for chunk in response:
                if self._cancelled:
                    break
                
                if not hasattr(chunk, "choices") or not chunk.choices:
                    continue
                
                choice = chunk.choices[0]
                delta = getattr(choice, "delta", None)
                finish_reason = getattr(choice, "finish_reason", None)
                
                if delta:
                    # Process text content
                    content = getattr(delta, "content", "") or ""
                    if content:
                        self._accumulated_content += content
                        self._total_tokens += 1
                        
                        yield {
                            "type": "token",
                            "content": content,
                            "accumulated": self._accumulated_content,
                            "total_tokens": self._total_tokens,
                        }
                    
                    # Handling tool calls
                    tool_calls = getattr(delta, "tool_calls", None) or []
                    for tool_call in tool_calls:
                        idx = tool_call.index
                        
                        if idx not in tool_calls_accumulator:
                            tool_calls_accumulator[idx] = {
                                "id": tool_call.id or "",
                                "name": "",
                                "arguments": "",
                            }
                        
                        if tool_call.function:
                            if tool_call.function.name:
                                tool_calls_accumulator[idx]["name"] = tool_call.function.name
                            if tool_call.function.arguments:
                                tool_calls_accumulator[idx]["arguments"] += tool_call.function.arguments
                        
                        yield {
                            "type": "tool_call_chunk",
                            "index": idx,
                            "tool_call": tool_calls_accumulator[idx],
                        }
                
                # Send final tool call on completion
                if finish_reason == "tool_calls":
                    for idx, tool_call in tool_calls_accumulator.items():
                        yield {
                            "type": "tool_call_complete",
                            "index": idx,
                            "tool_call": tool_call,
                        }
                
                if finish_reason:
                    yield {
                        "type": "finish",
                        "reason": finish_reason,
                        "accumulated": self._accumulated_content,
                        "total_tokens": self._total_tokens,
                    }
                    break
                    
        except asyncio.CancelledError:
            logger.info("Tool streaming cancelled")
            raise
            
        except Exception as e:
            logger.error(f"Tool streaming error: {e}")
            yield {
                "type": "error",
                "error": str(e),
            }
    
    def get_accumulated_content(self) -> str:
        """Get cumulative content"""
        return self._accumulated_content
    
    def get_total_tokens(self) -> int:
        """Get total Token number"""
        return self._total_tokens
    
    def reset(self):
        """reset state"""
        self._cancelled = False
        self._accumulated_content = ""
        self._total_tokens = 0

