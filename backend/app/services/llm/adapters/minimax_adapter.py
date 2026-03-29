"""
MiniMaxadapter
"""

from ..base_adapter import BaseLLMAdapter
from ..types import LLMConfig, LLMRequest, LLMResponse, LLMError, LLMProvider, LLMUsage


class MinimaxAdapter(BaseLLMAdapter):
    """MiniMax APIadapter"""
    
    def __init__(self, config: LLMConfig):
        super().__init__(config)
        self._base_url = config.base_url or "https://api.minimax.chat/v1"
    
    async def complete(self, request: LLMRequest) -> LLMResponse:
        """perform actualAPIcall"""
        try:
            await self.validate_config()
            return await self.retry(lambda: self._send_request(request))
        except Exception as error:
            api_response = getattr(error, 'api_response', None)
            self.handle_error(error, "MiniMax APIcall failed", api_response=api_response)
    
    async def _send_request(self, request: LLMRequest) -> LLMResponse:
        """Send request"""
        url = f"{self._base_url}/text/chatcompletion_v2"
        
        messages = [{"role": m.role, "content": m.content} for m in request.messages]
        
        payload = {
            "model": self.config.model or "abab6.5-chat",
            "messages": messages,
            "temperature": request.temperature if request.temperature is not None else self.config.temperature,
            "max_tokens": request.max_tokens if request.max_tokens is not None else self.config.max_tokens,
            "top_p": request.top_p if request.top_p is not None else self.config.top_p,
        }
        
        headers = {
            "Authorization": f"Bearer {self.config.api_key}",
        }
        
        response = await self.client.post(
            url,
            headers=self.build_headers(headers),
            json=payload
        )
        
        if response.status_code != 200:
            error_data = response.json() if response.text else {}
            base_resp = error_data.get("base_resp", {})
            error_msg = base_resp.get("status_msg", f"HTTP {response.status_code}")
            error_code = base_resp.get("status_code", "")
            api_response = f"[{error_code}] {error_msg}" if error_code else error_msg
            err = LLMError(error_msg, self.config.provider, response.status_code, api_response=api_response)
            raise err

        data = response.json()

        # MiniMax special error handling
        base_resp = data.get("base_resp", {})
        if base_resp.get("status_code") != 0:
            error_msg = base_resp.get("status_msg", "unknown error")
            error_code = base_resp.get("status_code", "")
            api_response = f"[{error_code}] {error_msg}"
            err = LLMError(f"MiniMax APIError: {error_msg}", self.config.provider, api_response=api_response)
            raise err
        
        choice = data.get("choices", [{}])[0]
        
        if not choice:
            raise Exception("APIResponse format exception: missingchoicesField")
        
        usage = None
        if "usage" in data:
            usage = LLMUsage(
                prompt_tokens=data["usage"].get("prompt_tokens", 0),
                completion_tokens=data["usage"].get("completion_tokens", 0),
                total_tokens=data["usage"].get("total_tokens", 0)
            )
        
        return LLMResponse(
            content=choice.get("message", {}).get("content", ""),
            model=data.get("model"),
            usage=usage,
            finish_reason=choice.get("finish_reason")
        )
    
    async def validate_config(self) -> bool:
        """Verify that the configuration is valid"""
        await super().validate_config()
        if not self.config.model:
            raise LLMError("unspecifiedMiniMaxmodel", provider=LLMProvider.MINIMAX)
        return True






