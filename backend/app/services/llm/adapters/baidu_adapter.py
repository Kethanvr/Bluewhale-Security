"""
Baidu Wenxin Yiyan Adapter
"""

import httpx
from typing import Optional
from ..base_adapter import BaseLLMAdapter
from ..types import LLMConfig, LLMRequest, LLMResponse, LLMError, LLMProvider, LLMUsage


class BaiduAdapter(BaseLLMAdapter):
    """Baidu Wenxin YiyanAPIadapter"""
    
    # model name toAPIendpoint mapping
    MODEL_ENDPOINTS = {
        "ERNIE-4.0": "completions_pro",
        "ERNIE-3.5-8K": "completions",
        "ERNIE-3.5-128K": "ernie-3.5-128k",
        "ERNIE-Speed": "ernie_speed",
        "ERNIE-Lite": "ernie-lite-8k",
    }
    
    def __init__(self, config: LLMConfig):
        super().__init__(config)
        self._access_token: Optional[str] = None
        self._base_url = config.base_url or "https://aip.baidubce.com"
    
    async def _get_access_token(self) -> str:
        """Get BaiduAPIofaccess_token
        
        Note: BaiduAPIUseAPI KeyandSecret Keyto getaccess_token
        It is assumed hereapi_keyThe format is: "api_key:secret_key"
        """
        if self._access_token:
            return self._access_token
        
        # parseAPI KeyandSecret Key
        if ":" not in self.config.api_key:
            raise LLMError(
                "BaiduAPINeed to be provided at the same timeAPI KeyandSecret Key, format:api_key:secret_key",
                provider="baidu"
            )
        
        api_key, secret_key = self.config.api_key.split(":", 1)
        
        url = f"{self._base_url}/oauth/2.0/token"
        params = {
            "grant_type": "client_credentials",
            "client_id": api_key,
            "client_secret": secret_key,
        }
        
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(url, params=params)
            if response.status_code != 200:
                raise LLMError(
                    f"Get Baiduaccess_tokenfailed: {response.text}",
                    provider="baidu",
                    status_code=response.status_code
                )
            
            data = response.json()
            self._access_token = data.get("access_token")
            if not self._access_token:
                raise LLMError(
                    f"BaiduAPIreturnedaccess_tokenis empty: {response.text}",
                    provider="baidu"
                )
            
            return self._access_token
    
    async def complete(self, request: LLMRequest) -> LLMResponse:
        """perform actualAPIcall"""
        try:
            await self.validate_config()
            return await self.retry(lambda: self._send_request(request))
        except Exception as error:
            api_response = getattr(error, 'api_response', None)
            self.handle_error(error, "Baidu Wenxin Yiyan APIcall failed", api_response=api_response)
    
    async def _send_request(self, request: LLMRequest) -> LLMResponse:
        """Send request"""
        access_token = await self._get_access_token()
        
        # Get the corresponding modelAPIendpoint
        model = self.config.model or "ERNIE-3.5-8K"
        endpoint = self.MODEL_ENDPOINTS.get(model, "completions")
        
        url = f"{self._base_url}/rpc/2.0/ai_custom/v1/wenxinworkshop/chat/{endpoint}?access_token={access_token}"
        
        messages = [{"role": m.role, "content": m.content} for m in request.messages]
        
        payload = {
            "messages": messages,
            "temperature": request.temperature if request.temperature is not None else self.config.temperature,
            "top_p": request.top_p if request.top_p is not None else self.config.top_p,
        }
        
        if request.max_tokens or self.config.max_tokens:
            payload["max_output_tokens"] = request.max_tokens or self.config.max_tokens
        
        response = await self.client.post(
            url,
            headers=self.build_headers(),
            json=payload
        )
        
        if response.status_code != 200:
            error_data = response.json() if response.text else {}
            error_msg = error_data.get("error_msg", f"HTTP {response.status_code}")
            error_code = error_data.get("error_code", "")
            api_response = f"[{error_code}] {error_msg}" if error_code else error_msg
            err = LLMError(error_msg, self.config.provider, response.status_code, api_response=api_response)
            raise err

        data = response.json()

        if "error_code" in data:
            error_msg = data.get('error_msg', 'unknown error')
            error_code = data.get('error_code', '')
            api_response = f"[{error_code}] {error_msg}"
            err = LLMError(f"BaiduAPIError: {error_msg}", self.config.provider, api_response=api_response)
            raise err
        
        usage = None
        if "usage" in data:
            usage = LLMUsage(
                prompt_tokens=data["usage"].get("prompt_tokens", 0),
                completion_tokens=data["usage"].get("completion_tokens", 0),
                total_tokens=data["usage"].get("total_tokens", 0)
            )
        
        return LLMResponse(
            content=data.get("result", ""),
            model=model,
            usage=usage,
            finish_reason=data.get("finish_reason")
        )
    
    async def validate_config(self) -> bool:
        """Verify that the configuration is valid"""
        if not self.config.api_key:
            raise LLMError(
                "API KeyNot configured",
                provider=LLMProvider.BAIDU
            )
        if ":" not in self.config.api_key:
            raise LLMError(
                "BaiduAPINeed to be provided at the same timeAPI KeyandSecret Key, format:api_key:secret_key",
                provider=LLMProvider.BAIDU
            )
        return True






