"""
LiteLLM unified adapter
Support through LiteLLM call multiple LLM provider, using unified OpenAI Compatible formats

Enhanced functionality:
- Prompt Caching: for supported LLM(such as Claude) add cache tag
- Smart retry: Exponential backoff retry strategy
- Streaming output: Support one by one token Return
"""

import logging
from typing import Dict, Any, Optional, List
from ..base_adapter import BaseLLMAdapter
from ..types import (
    LLMConfig,
    LLMRequest,
    LLMResponse,
    LLMUsage,
    LLMProvider,
    LLMError,
    DEFAULT_BASE_URLS,
)
from ..prompt_cache import prompt_cache_manager, estimate_tokens

logger = logging.getLogger(__name__)


class LiteLLMAdapter(BaseLLMAdapter):
    """
    LiteLLM unified adapter
    
    Supported providers:
    - OpenAI (openai/gpt-4o-mini)
    - Claude (anthropic/claude-3-5-sonnet-20241022)
    - Gemini (gemini/gemini-1.5-flash)
    - DeepSeek (deepseek/deepseek-chat)
    - Qwen (qwen/qwen-turbo) - Pass OpenAI Compatibility mode
    - Zhipu (zhipu/glm-4-flash) - Pass OpenAI Compatibility mode
    - Moonshot (moonshot/moonshot-v1-8k) - Pass OpenAI Compatibility mode
    - Ollama (ollama/llama3)
    """

    # LiteLLM Model prefix mapping
    PROVIDER_PREFIX_MAP = {
        LLMProvider.OPENAI: "openai",
        LLMProvider.CLAUDE: "anthropic",
        LLMProvider.GEMINI: "gemini",
        LLMProvider.DEEPSEEK: "deepseek",
        LLMProvider.QWEN: "openai",  # Use OpenAI Compatibility mode
        LLMProvider.ZHIPU: "openai",  # Use OpenAI Compatibility mode
        LLMProvider.MOONSHOT: "openai",  # Use OpenAI Compatibility mode
        LLMProvider.OLLAMA: "ollama",
    }

    # Need to customize base_url provider of
    CUSTOM_BASE_URL_PROVIDERS = {
        LLMProvider.QWEN,
        LLMProvider.ZHIPU,
        LLMProvider.MOONSHOT,
        LLMProvider.DEEPSEEK,
    }

    def __init__(self, config: LLMConfig):
        super().__init__(config)
        self._litellm_model = self._get_litellm_model()
        self._api_base = self._get_api_base()

    def _get_litellm_model(self) -> str:
        """get LiteLLM Format model name
        
        For use of third parties OpenAI Compatible API(such as SiliconFlow) situation:
        - If the user sets a custom base_url, and the model name contains / (Such as Qwen/Qwen3-8B)
        - Need to convert it to openai/Qwen/Qwen3-8B Try a smaller scope of operations
        - because LiteLLM only know openai as a valid prefix
        """
        provider = self.config.provider
        model = self.config.model

        # Check if the model name already contains the prefix
        if "/" in model:
            # Extract the first part as possible provider prefix
            prefix_part = model.split("/")[0].lower()
            
            # LiteLLM Effective understanding provider prefix list
            valid_litellm_prefixes = [
                "openai", "anthropic", "gemini", "deepseek", "ollama",
                "azure", "huggingface", "together", "groq", "mistral",
                "anyscale", "replicate", "bedrock", "vertex_ai", "cohere",
                "sagemaker", "palm", "ai21", "nlp_cloud", "aleph_alpha",
                "petals", "baseten", "vllm", "cloudflare", "xinference"
            ]
            
            # If the prefix is LiteLLM If you know me, please return directly.
            if prefix_part in valid_litellm_prefixes:
                return model
            
            # If the user sets a custom base_url, treat it as OpenAI Compatible API
            # For example SiliconFlow Use model name "Qwen/Qwen3-8B"
            if self.config.base_url:
                logger.debug(f"Use custom base_url, convert the model {model} regarded as OpenAI Compatible formats")
                return f"openai/{model}"
            
            # For no customization base_url case, try using provider prefix
            prefix = self.PROVIDER_PREFIX_MAP.get(provider, "openai")
            return f"{prefix}/{model}"

        # get provider prefix
        prefix = self.PROVIDER_PREFIX_MAP.get(provider, "openai")
        
        return f"{prefix}/{model}"

    def _extract_api_response(self, error: Exception) -> Optional[str]:
        """Extract from exception API The original response information returned by the server"""
        error_str = str(error)

        # Try to extract JSON format error message
        import re
        import json

        # match {'error': {...}} or {"error": {...}} Try a smaller scope of operations
        json_pattern = r"\{['\"]error['\"]:\s*\{[^}]+\}\}"
        match = re.search(json_pattern, error_str)
        if match:
            try:
                # Replace single quotes with double quotes so JSON parse
                json_str = match.group().replace("'", '"')
                error_obj = json.loads(json_str)
                if 'error' in error_obj:
                    err = error_obj['error']
                    code = err.get('code', '')
                    message = err.get('message', '')
                    return f"[{code}] {message}" if code else message
            except:
                pass

        # Try to extract message Field
        message_pattern = r"['\"]message['\"]:\s*['\"]([^'\"]+)['\"]"
        match = re.search(message_pattern, error_str)
        if match:
            return match.group(1)

        # try to start from litellm Get the original message in the exception
        if hasattr(error, 'message'):
            return error.message
        if hasattr(error, 'llm_provider'):
            # litellm Exceptions usually contain the original error message
            return error_str.split(' - ')[-1] if ' - ' in error_str else None

        return None

    def _get_api_base(self) -> Optional[str]:
        """get API Basics URL"""
        # If user switches from ollama to gemini, the old llmBaseUrl might falsely remain saved in the DB
        if self.config.provider == LLMProvider.GEMINI and self.config.base_url and '11434' in self.config.base_url:
            return None

        # Prioritize user configuration base_url
        if self.config.base_url:
            return self.config.base_url

        # For those who need to customize base_url provider, use default
        if self.config.provider in self.CUSTOM_BASE_URL_PROVIDERS:
            return DEFAULT_BASE_URLS.get(self.config.provider)

        # Ollama Use local address
        if self.config.provider == LLMProvider.OLLAMA:
            return DEFAULT_BASE_URLS.get(LLMProvider.OLLAMA, "http://localhost:11434")

        return None

    async def complete(self, request: LLMRequest) -> LLMResponse:
        """Use LiteLLM Send request"""
        try:
            await self.validate_config()
            return await self.retry(lambda: self._send_request(request))
        except Exception as error:
            self.handle_error(error, f"LiteLLM ({self.config.provider.value}) APIcall failed")

    async def _send_request(self, request: LLMRequest) -> LLMResponse:
        """Send request to LiteLLM"""
        import litellm
        
        # enable LiteLLM Debug mode for more detailed error information
        # Comment out the next line to turn off debug mode
        # litellm._turn_on_debug()
        
        # Disable LiteLLM cache to ensure that it is actually called every time API
        litellm.cache = None
        
        # Disable LiteLLM automatically added reasoning_effort parameters
        # This prevents the model name from being incorrectly parsed as effort parameters
        litellm.drop_params = True
        
        # Build message
        messages = [{"role": msg.role, "content": msg.content} for msg in request.messages]
        
        #  Prompt Caching: for supported LLM Add cache tag
        cache_enabled = False
        if self.config.provider == LLMProvider.CLAUDE:
            # Estimate system prompt words token number
            system_tokens = 0
            for msg in messages:
                if msg.get("role") == "system":
                    system_tokens += estimate_tokens(msg.get("content", ""))
            
            messages, cache_enabled = prompt_cache_manager.process_messages(
                messages=messages,
                model=self.config.model,
                provider=self.config.provider.value,
                system_prompt_tokens=system_tokens,
            )
            
            if cache_enabled:
                logger.debug(f" Prompt Caching enabled for {self.config.model}")

        # Build request parameters
        kwargs: Dict[str, Any] = {
            "model": self._litellm_model,
            "messages": messages,
            "temperature": request.temperature if request.temperature is not None else self.config.temperature,
            "max_tokens": request.max_tokens if request.max_tokens is not None else self.config.max_tokens,
        }

        # Claude Simultaneous transmission is not allowed temperature and top_p
        if self.config.provider != LLMProvider.CLAUDE:
            kwargs["top_p"] = request.top_p if request.top_p is not None else self.config.top_p

        # settings API Key
        if self.config.api_key and self.config.api_key != "ollama":
            kwargs["api_key"] = self.config.api_key

        # settings API Base URL
        if self._api_base:
            kwargs["api_base"] = self._api_base
            logger.debug(f" Use custom API Base: {self._api_base}")

        # Set timeout
        kwargs["timeout"] = self.config.timeout

        # for OpenAI Provider, add extra parameters
        if self.config.provider == LLMProvider.OPENAI:
            kwargs["frequency_penalty"] = self.config.frequency_penalty
            kwargs["presence_penalty"] = self.config.presence_penalty

        try:
            # call LiteLLM
            response = await litellm.acompletion(**kwargs)
        except litellm.exceptions.AuthenticationError as e:
            api_response = self._extract_api_response(e)
            raise LLMError(f"API Key Invalid or expired", self.config.provider, 401, api_response=api_response)
        except litellm.exceptions.RateLimitError as e:
            error_msg = str(e)
            api_response = self._extract_api_response(e)
            # distinguish"Insufficient balance"and"Frequency exceeds limit"
            if any(keyword in error_msg for keyword in ["Insufficient balance", "Resource pack", "Recharge", "quota", "insufficient", "balance"]):
                raise LLMError(f"The account balance is insufficient or the quota has been exhausted. Please recharge and try again.", self.config.provider, 402, api_response=api_response)
            raise LLMError(f"API The calling frequency exceeds the limit, please try again later.", self.config.provider, 429, api_response=api_response)
        except litellm.exceptions.APIConnectionError as e:
            api_response = self._extract_api_response(e)
            raise LLMError(f"Unable to connect to API service", self.config.provider, api_response=api_response)
        except litellm.exceptions.APIError as e:
            api_response = self._extract_api_response(e)
            raise LLMError(f"API Error", self.config.provider, getattr(e, 'status_code', None), api_response=api_response)
        except Exception as e:
            # Catch other exceptions and rethrow
            error_msg = str(e)
            api_response = self._extract_api_response(e)
            if "invalid_api_key" in error_msg.lower() or "incorrect api key" in error_msg.lower():
                raise LLMError(f"API Key Invalid", self.config.provider, 401, api_response=api_response)
            elif "authentication" in error_msg.lower():
                raise LLMError(f"Authentication failed", self.config.provider, 401, api_response=api_response)
            elif any(keyword in error_msg for keyword in ["Insufficient balance", "Resource pack", "Recharge", "quota", "insufficient", "balance"]):
                raise LLMError(f"Insufficient account balance or exhausted quota", self.config.provider, 402, api_response=api_response)
            raise

        # Parse response
        if not response:
            raise LLMError("API Return empty response", self.config.provider)
            
        choice = response.choices[0] if response.choices else None
        if not choice:
            raise LLMError("APIResponse format exception: missingchoicesField", self.config.provider)

        usage = None
        if hasattr(response, "usage") and response.usage:
            usage = LLMUsage(
                prompt_tokens=response.usage.prompt_tokens or 0,
                completion_tokens=response.usage.completion_tokens or 0,
                total_tokens=response.usage.total_tokens or 0,
            )
            
            #  update Prompt Cache statistics
            if cache_enabled and hasattr(response.usage, "cache_creation_input_tokens"):
                prompt_cache_manager.update_stats(
                    cache_creation_input_tokens=getattr(response.usage, "cache_creation_input_tokens", 0),
                    cache_read_input_tokens=getattr(response.usage, "cache_read_input_tokens", 0),
                    total_input_tokens=response.usage.prompt_tokens or 0,
                )

        return LLMResponse(
            content=choice.message.content or "",
            model=response.model,
            usage=usage,
            finish_reason=choice.finish_reason,
        )

    async def stream_complete(self, request: LLMRequest):
        """
        Streaming call LLM, one by one token Return

        Yields:
            dict: {"type": "token", "content": str} or {"type": "done", "content": str, "usage": dict}
        """
        import litellm

        await self.validate_config()

        litellm.cache = None
        litellm.drop_params = True

        messages = [{"role": msg.role, "content": msg.content} for msg in request.messages]

        #  Estimate input token Quantity (used when the actual usage Estimated at time)
        input_tokens_estimate = sum(
            estimate_tokens(msg["content"], self.config.model) for msg in messages
        )

        kwargs = {
            "model": self._litellm_model,
            "messages": messages,
            "temperature": request.temperature if request.temperature is not None else self.config.temperature,
            "max_tokens": request.max_tokens if request.max_tokens is not None else self.config.max_tokens,
            "stream": True,  # Enable streaming output
        }

        # Claude Simultaneous transmission is not allowed temperature and top_p
        if self.config.provider != LLMProvider.CLAUDE:
            kwargs["top_p"] = request.top_p if request.top_p is not None else self.config.top_p

        #  For supported models, requests are included in the streaming output usage information
        # OpenAI API support stream_options
        if self.config.provider in [LLMProvider.OPENAI, LLMProvider.DEEPSEEK]:
            kwargs["stream_options"] = {"include_usage": True}

        if self.config.api_key and self.config.api_key != "ollama":
            kwargs["api_key"] = self.config.api_key

        if self._api_base:
            kwargs["api_base"] = self._api_base

        kwargs["timeout"] = self.config.timeout

        accumulated_content = ""
        final_usage = None  #  store final usage information
        chunk_count = 0  #  Track chunk Quantity

        try:
            response = await litellm.acompletion(**kwargs)

            async for chunk in response:
                chunk_count += 1

                #  Check if there is usage information (some API Will be at the end chunk included)
                if hasattr(chunk, "usage") and chunk.usage:
                    final_usage = {
                        "prompt_tokens": chunk.usage.prompt_tokens or 0,
                        "completion_tokens": chunk.usage.completion_tokens or 0,
                        "total_tokens": chunk.usage.total_tokens or 0,
                    }
                    logger.debug(f"Got usage from chunk: {final_usage}")

                if not chunk.choices:
                    #  Some models may be sent without choices of chunk(like heartbeat)
                    continue

                delta = chunk.choices[0].delta
                content = getattr(delta, "content", "") or ""
                finish_reason = chunk.choices[0].finish_reason

                if content:
                    accumulated_content += content
                    yield {
                        "type": "token",
                        "content": content,
                        "accumulated": accumulated_content,
                    }
                #  ENHANCED: Processing no content but no finish_reason situation
                # Some models (such as intelligence spectrum GLM) may be in some chunk No content is returned in

                if finish_reason:
                    # Streaming completed
                    #  If not from chunk Get usage, to estimate
                    if not final_usage:
                        output_tokens_estimate = estimate_tokens(
                            accumulated_content, self.config.model
                        )
                        final_usage = {
                            "prompt_tokens": input_tokens_estimate,
                            "completion_tokens": output_tokens_estimate,
                            "total_tokens": input_tokens_estimate + output_tokens_estimate,
                        }
                        logger.debug(f"Estimated usage: {final_usage}")

                    #  ENHANCED: If the cumulative content is empty but has finish_reason, record warning
                    if not accumulated_content:
                        logger.warning(f"Stream completed with no content after {chunk_count} chunks, finish_reason={finish_reason}")

                    yield {
                        "type": "done",
                        "content": accumulated_content,
                        "usage": final_usage,
                        "finish_reason": finish_reason,
                    }
                    break

            #  ENHANCED: If the loop ends without receiving finish_reason, also need to return done
            if accumulated_content:
                logger.warning(f"Stream ended without finish_reason, returning accumulated content ({len(accumulated_content)} chars)")
                if not final_usage:
                    output_tokens_estimate = estimate_tokens(
                        accumulated_content, self.config.model
                    )
                    final_usage = {
                        "prompt_tokens": input_tokens_estimate,
                        "completion_tokens": output_tokens_estimate,
                        "total_tokens": input_tokens_estimate + output_tokens_estimate,
                    }
                yield {
                    "type": "done",
                    "content": accumulated_content,
                    "usage": final_usage,
                    "finish_reason": "complete",
                }

        except litellm.exceptions.RateLimitError as e:
            # rate limit error - Requires special handling
            logger.error(f"Stream rate limit error: {e}")
            error_msg = str(e)
            # distinguish"Insufficient balance"and"Frequency exceeds limit"
            if any(keyword in error_msg.lower() for keyword in ["Insufficient balance", "Resource pack", "Recharge", "quota", "exceeded", "billing"]):
                error_type = "quota_exceeded"
                user_message = "API Quota exhausted, please check account balance or upgrade plan"
            else:
                error_type = "rate_limit"
                # Try to extract the retry time from the error message
                import re
                retry_match = re.search(r"retry\s*(?:in|after)\s*(\d+(?:\.\d+)?)\s*s", error_msg, re.IGNORECASE)
                retry_seconds = float(retry_match.group(1)) if retry_match else 60
                user_message = f"API The calling frequency exceeds the limit. It is recommended to wait. {int(retry_seconds)} Try again in seconds"

            output_tokens_estimate = estimate_tokens(
                accumulated_content, self.config.model
            ) if accumulated_content else 0
            yield {
                "type": "error",
                "error_type": error_type,
                "error": error_msg,
                "user_message": user_message,
                "accumulated": accumulated_content,
                "usage": {
                    "prompt_tokens": input_tokens_estimate,
                    "completion_tokens": output_tokens_estimate,
                    "total_tokens": input_tokens_estimate + output_tokens_estimate,
                } if accumulated_content else None,
            }

        except litellm.exceptions.AuthenticationError as e:
            # Authentication error - API Key Invalid
            logger.error(f"Stream authentication error: {e}")
            yield {
                "type": "error",
                "error_type": "authentication",
                "error": str(e),
                "user_message": "API Key Invalid or expired, please check configuration",
                "accumulated": accumulated_content,
                "usage": None,
            }

        except litellm.exceptions.APIConnectionError as e:
            # Connection error - network problems
            logger.error(f"Stream connection error: {e}")
            yield {
                "type": "error",
                "error_type": "connection",
                "error": str(e),
                "user_message": "Unable to connect to API service, please check network connection",
                "accumulated": accumulated_content,
                "usage": None,
            }

        except Exception as e:
            # Other errors - Check if it is a packaged rate limiting error
            error_msg = str(e)
            logger.error(f"Stream error: {e}")

            # Check if it is a rate limiting error of the package (e.g. ServiceUnavailableError packaging RateLimitError)
            is_rate_limit = any(keyword in error_msg.lower() for keyword in [
                "ratelimiterror", "rate limit", "429", "resource_exhausted",
                "quota exceeded", "too many requests"
            ])

            if is_rate_limit:
                # Rate limiting error handling
                import re
                # Check if quota is exhausted
                if any(keyword in error_msg.lower() for keyword in ["quota", "exceeded", "billing"]):
                    error_type = "quota_exceeded"
                    user_message = "API Quota exhausted, please check account balance or upgrade plan"
                else:
                    error_type = "rate_limit"
                    retry_match = re.search(r"retry\s*(?:in|after)\s*(\d+(?:\.\d+)?)\s*s", error_msg, re.IGNORECASE)
                    retry_seconds = float(retry_match.group(1)) if retry_match else 60
                    user_message = f"API The calling frequency exceeds the limit. It is recommended to wait. {int(retry_seconds)} Try again in seconds"
            else:
                error_type = "unknown"
                user_message = "LLM An error occurred while calling, please try again"

            output_tokens_estimate = estimate_tokens(
                accumulated_content, self.config.model
            ) if accumulated_content else 0
            yield {
                "type": "error",
                "error_type": error_type,
                "error": error_msg,
                "user_message": user_message,
                "accumulated": accumulated_content,
                "usage": {
                    "prompt_tokens": input_tokens_estimate,
                    "completion_tokens": output_tokens_estimate,
                    "total_tokens": input_tokens_estimate + output_tokens_estimate,
                } if accumulated_content else None,
            }

    async def validate_config(self) -> bool:
        """Verify configuration"""
        # Ollama No need API Key
        if self.config.provider == LLMProvider.OLLAMA:
            if not self.config.model:
                raise LLMError("unspecified Ollama model", LLMProvider.OLLAMA)
            return True

        # Other providers require API Key
        import logging
        logger = logging.getLogger(__name__)
        logger.info(f"==> validate_config: provider={self.config.provider.value}, api_key_present={bool(self.config.api_key)}")
        if not self.config.api_key:
            raise LLMError(
                f"API KeyNot configured ({self.config.provider.value})",
                self.config.provider,
            )

        # check for placeholder keys
        if "sk-your-" in self.config.api_key or "***" in self.config.api_key:
             raise LLMError(
                f"Invalid API Key (placeholder used): {self.config.api_key[:10]}...",
                self.config.provider,
                401
            )

        if not self.config.model:
            raise LLMError(
                f"No model specified ({self.config.provider.value})",
                self.config.provider,
            )

        return True

    @classmethod
    def supports_provider(cls, provider: LLMProvider) -> bool:
        """Check if the specified provider is supported"""
        return provider in cls.PROVIDER_PREFIX_MAP
