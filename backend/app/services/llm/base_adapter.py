"""
LLMAdapter base class
"""

import asyncio
from abc import ABC, abstractmethod
from typing import Dict, Any, Optional
import httpx

from .types import LLMConfig, LLMRequest, LLMResponse, LLMProvider, LLMError


class BaseLLMAdapter(ABC):
    """LLMAdapter base class"""
    
    def __init__(self, config: LLMConfig):
        self.config = config
        self._client: Optional[httpx.AsyncClient] = None
    
    @property
    def client(self) -> httpx.AsyncClient:
        """getHTTPclient"""
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=self.config.timeout)
        return self._client
    
    @abstractmethod
    async def complete(self, request: LLMRequest) -> LLMResponse:
        """Send a request and get a response"""
        pass
    
    def get_provider(self) -> LLMProvider:
        """Get provider name"""
        return self.config.provider
    
    def get_model(self) -> str:
        """Get model name"""
        return self.config.model
    
    async def validate_config(self) -> bool:
        """Verify that the configuration is valid"""
        if not self.config.api_key:
            raise LLMError(
                "API KeyNot configured",
                self.config.provider
            )
        return True
    
    async def with_timeout(self, coro, timeout_seconds: Optional[int] = None) -> Any:
        """Processing timeout"""
        timeout = timeout_seconds or self.config.timeout
        try:
            return await asyncio.wait_for(coro, timeout=timeout)
        except asyncio.TimeoutError:
            raise LLMError(
                f"Request timeout ({timeout}s)",
                self.config.provider
            )
    
    def handle_error(self, error: Any, context: str = "", api_response: str = None) -> None:
        """ProcessAPIError

        Args:
            error: original exception
            context: Error context description
            api_response: API The original response information returned by the server
        """
        message = str(error)
        status_code = getattr(error, 'status_code', None)

        # If the error itself already has api_response, take priority
        if api_response is None:
            api_response = getattr(error, 'api_response', None)

        # Provide more detailed information for different error types
        if "timeout" in message or "timeout" in message.lower():
            message = f"Request timeout ({self.config.timeout}s). Suggestions:\n" \
                     f"1. Check whether the network connection is normal\n" \
                     f"2. Try increasing the timeout\n" \
                     f"3. VerifyAPIIs the endpoint correct?"
        elif any(keyword in message for keyword in ["Insufficient balance", "Resource pack", "Recharge", "quota", "insufficient", "balance"]):
            message = f"The account balance is insufficient or the quota has been exhausted. Please recharge and try again."
            status_code = status_code or 402
        elif status_code == 401 or status_code == 403:
            message = f"APIAuthentication failed. Suggestions:\n" \
                     f"1. CheckAPI KeyIs it configured correctly?\n" \
                     f"2. ConfirmAPI KeyIs it valid and not expired?\n" \
                     f"3. VerifyAPI KeyAre the permissions sufficient?"
        elif status_code == 429:
            message = f"APIThe calling frequency exceeds the limit. Suggestions:\n" \
                     f"1. Wait for some time and try again\n" \
                     f"2. Reduce concurrency\n" \
                     f"3. Increase request interval"
        elif status_code and status_code >= 500:
            message = f"APIService exception ({status_code}). Suggestions:\n" \
                     f"1. Try again later\n" \
                     f"2. Check provider status page\n" \
                     f"3. Try switching to anotherLLMprovider"

        full_message = f"{context}: {message}" if context else message

        raise LLMError(
            full_message,
            self.config.provider,
            status_code,
            error,
            api_response=api_response
        )
    
    async def retry(self, fn, max_attempts: int = 3, delay: float = 1.0) -> Any:
        """Retry logic"""
        last_error = None
        
        for attempt in range(max_attempts):
            try:
                return await fn()
            except Exception as error:
                last_error = error
                status_code = getattr(error, 'status_code', None)
                
                # if yes4xxError (client error), do not retry
                if status_code and 400 <= status_code < 500:
                    raise error
                
                # Don't wait on last try
                if attempt < max_attempts - 1:
                    # exponential backoff
                    await asyncio.sleep(delay * (2 ** attempt))
        
        raise last_error
    
    def build_headers(self, additional_headers: Dict[str, str] = None) -> Dict[str, str]:
        """Build request headers"""
        headers = {
            "Content-Type": "application/json",
        }
        if additional_headers:
            headers.update(additional_headers)
        if self.config.custom_headers:
            headers.update(self.config.custom_headers)
        return headers
    
    async def close(self):
        """Close client"""
        if self._client:
            await self._client.aclose()
            self._client = None






