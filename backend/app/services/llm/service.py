"""
LLMservice - Code analysis core services
Support bilingual output in Chinese and English
"""

import json
import re
import logging
from typing import Dict, Any, Optional, List, Set, Tuple
from .types import LLMConfig, LLMProvider, LLMMessage, LLMRequest, DEFAULT_MODELS
from .factory import LLMFactory, NATIVE_ONLY_PROVIDERS
from app.core.config import settings

# json-repair library for repairing broken JSON
try:
    from json_repair import repair_json
    JSON_REPAIR_AVAILABLE = True
except ImportError:
    JSON_REPAIR_AVAILABLE = False

logger = logging.getLogger(__name__)


class LLMService:
    """LLMService category"""

    def __init__(self, user_config: Optional[Dict[str, Any]] = None):
        """
        initializationLLMservice

        Args:
            user_config: User configuration dictionary, containingllmConfigField
        """
        self._config: Optional[LLMConfig] = None
        self._user_config = user_config or {}

    def get_agent_timeout_config(self) -> Dict[str, int]:
        """
        getAgentTimeout configuration (seconds)

        Returns:
            A dictionary containing various timeout configurations
        """
        user_llm_config = self._user_config.get('llmConfig', {})

        return {
            'llm_first_token_timeout': user_llm_config.get('llmFirstTokenTimeout') or getattr(settings, 'LLM_FIRST_TOKEN_TIMEOUT', 30),
            'llm_stream_timeout': user_llm_config.get('llmStreamTimeout') or getattr(settings, 'LLM_STREAM_TIMEOUT', 60),
            'agent_timeout': user_llm_config.get('agentTimeout') or getattr(settings, 'AGENT_TIMEOUT_SECONDS', 1800),
            'sub_agent_timeout': user_llm_config.get('subAgentTimeout') or getattr(settings, 'SUB_AGENT_TIMEOUT_SECONDS', 600),
            'tool_timeout': user_llm_config.get('toolTimeout') or getattr(settings, 'TOOL_TIMEOUT_SECONDS', 60),
        }
    
    @property
    def config(self) -> LLMConfig:
        if self._config is None:
            config = self._init_config()
            logger.info("================ LLM CONFIGURATION STAGE ================")
            logger.info(f"➜ Engine: {config.provider.value.upper()}")
            logger.info(f"➜ Target Model: {config.model}")
            if config.base_url: logger.info(f"➜ Custom Base URL: {config.base_url}")
            logger.info("=========================================================")
            self._config = config
            
        return self._config

    def _init_config(self) -> LLMConfig:
        """
        getLLMConfiguration
        
         Priority (high to low):
        1. Database user configuration (configuration saved on the system configuration page)
        2. Environment variable configuration (.env configuration in the file)
        
        If a field in the user configuration is empty, it will automatically fall back to the environment variable.
        """
        if self._config is None:
            user_llm_config = self._user_config.get('llmConfig', {})
            
            #  Provider Priority: User Configuration > environment variables
            provider_str = user_llm_config.get('llmProvider') or getattr(settings, 'LLM_PROVIDER', 'openai')
            requested_provider = str(provider_str).strip().lower()
            provider = self._parse_provider(requested_provider)

            environment = str(getattr(settings, 'ENVIRONMENT', 'development')).lower()
            if environment in {'prod', 'production'} and provider == LLMProvider.OLLAMA:
                raise ValueError('Local Ollama provider is disabled in production. Please use a managed provider such as Gemini.')
            
            # Only fallback to .env settings if the requested provider matches the .env provider
            env_provider_str = getattr(settings, 'LLM_PROVIDER', 'openai')
            env_provider = str(env_provider_str).strip().lower()
            is_same_provider_as_env = (requested_provider == env_provider)
            
            #  API Key Priority: User Configuration > General configuration of environment variables > Environment variable platform-specific configuration
            api_key = user_llm_config.get('llmApiKey') or self._get_provider_api_key_from_user_config(provider, user_llm_config)
            if not api_key and is_same_provider_as_env:
                api_key = getattr(settings, 'LLM_API_KEY', '')
            if not api_key:
                api_key = getattr(settings, f"{provider.value.upper()}_API_KEY", '')
            if not api_key:
                api_key = self._get_provider_api_key(provider)
            
            #  Base URL Priority: User Configuration > environment variables
            base_url = user_llm_config.get('llmBaseUrl')
            if not base_url and is_same_provider_as_env:
                base_url = getattr(settings, 'LLM_BASE_URL', None)
            if not base_url:
                base_url = self._get_provider_base_url(provider)
            
            #  Model Priority: User Configuration > environment variables > Default model
            model = user_llm_config.get('llmModel')
            if not model and is_same_provider_as_env:
                model = getattr(settings, 'LLM_MODEL', '')
            if not model:
                model = DEFAULT_MODELS.get(provider, 'gpt-4o-mini')
            
            #  Timeout Priority: User Configuration (milliseconds) > Environment variable (seconds)
            timeout_ms = user_llm_config.get('llmTimeout')
            if timeout_ms:
                # User configuration is milliseconds, convert to seconds
                timeout = int(timeout_ms / 1000) if timeout_ms > 1000 else int(timeout_ms)
                if timeout < 300: timeout = 300 # enforce higher timeout for local
            else:
                # The environment variable is seconds
                timeout = int(getattr(settings, 'LLM_TIMEOUT', 300))
            
            #  Temperature Priority: User Configuration > environment variables
            temperature = user_llm_config.get('llmTemperature') if user_llm_config.get('llmTemperature') is not None else float(getattr(settings, 'LLM_TEMPERATURE', 0.1))
            
            #  Max Tokens Priority: User Configuration > environment variables
            max_tokens = user_llm_config.get('llmMaxTokens') or int(getattr(settings, 'LLM_MAX_TOKENS', 4096))
            
            self._config = LLMConfig(
                provider=provider,
                api_key=api_key,
                model=model,
                base_url=base_url,
                timeout=timeout,
                temperature=temperature,
                max_tokens=max_tokens,
            )
        return self._config
    
    def _get_provider_api_key_from_user_config(self, provider: LLMProvider, user_llm_config: Dict[str, Any]) -> Optional[str]:
        """Get platform specific from user configurationAPI Key"""
        provider_key_map = {
            LLMProvider.OPENAI: 'openaiApiKey',
            LLMProvider.GEMINI: 'geminiApiKey',
            LLMProvider.CLAUDE: 'claudeApiKey',
            LLMProvider.QWEN: 'qwenApiKey',
            LLMProvider.DEEPSEEK: 'deepseekApiKey',
            LLMProvider.ZHIPU: 'zhipuApiKey',
            LLMProvider.MOONSHOT: 'moonshotApiKey',
            LLMProvider.BAIDU: 'baiduApiKey',
            LLMProvider.MINIMAX: 'minimaxApiKey',
            LLMProvider.DOUBAO: 'doubaoApiKey',
        }
        key_name = provider_key_map.get(provider)
        if key_name:
            return user_llm_config.get(key_name)
        return None
    
    def _get_provider_api_key(self, provider: LLMProvider) -> str:
        """Obtain from providerAPI Key"""
        provider_key_map = {
            LLMProvider.OPENAI: 'OPENAI_API_KEY',
            LLMProvider.GEMINI: 'GEMINI_API_KEY',
            LLMProvider.CLAUDE: 'CLAUDE_API_KEY',
            LLMProvider.QWEN: 'QWEN_API_KEY',
            LLMProvider.DEEPSEEK: 'DEEPSEEK_API_KEY',
            LLMProvider.ZHIPU: 'ZHIPU_API_KEY',
            LLMProvider.MOONSHOT: 'MOONSHOT_API_KEY',
            LLMProvider.BAIDU: 'BAIDU_API_KEY',
            LLMProvider.MINIMAX: 'MINIMAX_API_KEY',
            LLMProvider.DOUBAO: 'DOUBAO_API_KEY',
            LLMProvider.OLLAMA: None,  # Ollama No need API Key
        }
        key_name = provider_key_map.get(provider)
        if key_name:
            return getattr(settings, key_name, '') or ''
        return 'ollama'  # OllamaThe default value of
    
    def _get_provider_base_url(self, provider: LLMProvider) -> Optional[str]:
        """Obtain from providerBase URL"""
        if provider == LLMProvider.OPENAI:
            return getattr(settings, 'OPENAI_BASE_URL', None)
        elif provider == LLMProvider.OLLAMA:
            return getattr(settings, 'OLLAMA_BASE_URL', 'http://localhost:11434/v1')
        return None
    
    def _parse_provider(self, provider_str: str) -> LLMProvider:
        """parseproviderstring"""
        provider_map = {
            'gemini': LLMProvider.GEMINI,
            'openai': LLMProvider.OPENAI,
            'claude': LLMProvider.CLAUDE,
            'qwen': LLMProvider.QWEN,
            'deepseek': LLMProvider.DEEPSEEK,
            'zhipu': LLMProvider.ZHIPU,
            'moonshot': LLMProvider.MOONSHOT,
            'baidu': LLMProvider.BAIDU,
            'minimax': LLMProvider.MINIMAX,
            'doubao': LLMProvider.DOUBAO,
            'ollama': LLMProvider.OLLAMA,
        }
        return provider_map.get(provider_str.lower(), LLMProvider.OPENAI)
    
    def _get_output_language(self) -> str:
        """Get the output language configuration (user configuration is used first)"""
        user_other_config = self._user_config.get('otherConfig', {})
        return user_other_config.get('outputLanguage') or getattr(settings, 'OUTPUT_LANGUAGE', 'zh-CN')
    
    def _build_system_prompt(self, is_chinese: bool) -> str:
        """Build system prompt words (support Chinese and English)"""
        schema = """{
    "issues": [
        {
            "type": "security",
            "severity": "critical|high|medium|low",
            "title": "string",
            "description": "string",
            "suggestion": "string",
            "line": 1,
            "column": 1,
            "code_snippet": "string",
            "ai_explanation": "string",
            "xai": {
                "what": "string",
                "why": "string",
                "how": "string",
                "learn_more": "string(optional)"
            }
        }
    ],
    "quality_score": 0-100,
    "summary": {
        "total_issues": number,
        "critical_issues": number,
        "high_issues": number,
        "medium_issues": number,
        "low_issues": number
    },
    "metrics": {
        "complexity": 0-100,
        "maintainability": 0-100,
        "security": 0-100,
        "performance": 0-100
    }
}"""

        if is_chinese:
            return f""" Output onlyJSON, it is forbidden to output any other format! prohibitedmarkdown! Text analysis is prohibited! 

You are a professional code audit assistant. Your job is to analyze the code and return a string that strictly conforms toJSON Schemaresult.

[Most Important] Output format requirements:
1. Must output only pureJSONobject from{{Generate enhanced version}}end
2. prohibited fromJSONAdd any text, description,markdownmark
3. Disable output```jsonor###WaitmarkdownGrammar
4. If it is a document file (e.g.README), must also beJSONFormat output analysis results

[Content requirements]:
1. All text content must be in Simplified Chinese
2. JSONSpecial characters in string values must be properly escaped (newline with\\n, use double quotes\\", use backslash\\\\)
3. code_snippetField must use\\nIndicates line break

Please analyze the code comprehensively and thoroughly from the following dimensions to identify any issues:
- Security Vulnerability (SQLinjection,XSS, command injection, path traversal,SSRF,XXE, deserialization, hardcoded keys, etc.)
- Security-related best practices and hardening gaps (authorization, validation, sensitive data exposure, unsafe crypto/configuration)

[Important] Only report security vulnerabilities or security hardening gaps. Do not report pure style, formatting, general maintainability, or performance suggestions unless they directly create a security risk.

The output format must strictly comply with the following JSON Schema:

{schema}

Note:
- title: Short title of the question (Chinese)
- description: Describe the problem in detail (Chinese)
- suggestion: Specific fix recommendations (Chinese)
- line: The line number where the problem is (from1Start counting, must accurately correspond to the line number in the code)
- column: The column number where the problem is (from1Start counting, pointing to the beginning of the problem code)
- code_snippet: Code snippet containing the problem (it is recommended to include the problem line and its surrounding1-2line as context, keeping the original indentation format)
- ai_explanation: AI An in-depth explanation of (Chinese)
- xai.what: What's the problem (Chinese)
- xai.why: Why is this a problem (Chinese)
- xai.how: How to fix this problem (Chinese)

[Important] Regarding line numbers and code snippets:
1. line It must be the line number of the problematic code! ! ! On the left side of the code there is"Line number|"Annotation, e.g."25| const x = 1"Indicates the first25OK,lineField is required25
2. column is the starting column position of the problematic code in the row (from1Start, excluding"Line number|"prefix part)
3. code_snippet Should contain the problem code and its context (before and after1-2OK), remove"Line number|"prefix, maintaining the indentation of the original code
4. If the code snippet contains multiple lines, you must use \\n Represents a newline character (this isJSONrequirements)
5. If you cannot determine the exact line number, do not enter itlineandcolumnField (dont fill in0)

Strictly Prohibited:
- The use of English in any field is prohibited, all content must be in Simplified Chinese
- prohibited fromJSONTo use real newlines in string values, you must use\\nescape
- Disable outputmarkdownCode block markers (such as```json)

 Important reminder:lineFields must be read from the line number annotation on the left side of the code, do not guess or fill in0!"""
        else:
            return f""" OUTPUT JSON ONLY! NO OTHER FORMAT! NO MARKDOWN! NO TEXT ANALYSIS! 

You are a professional code auditing assistant. Your task is to analyze code and return results in strict JSON Schema format.

MOST IMPORTANTOutput format requirements:
1. MUST output pure JSON object only, starting with {{ and ending with }}
2. NO text, explanation, or markdown markers before or after JSON
3. NO ```json or ### markdown syntax
4. Even for document files (like README), output analysis in JSON format

Content requirements:
1. All text content MUST be in English ONLY
2. Special characters in JSON strings must be properly escaped (\\n for newlines, \\" for quotes, \\\\ for backslashes)
3. code_snippet field MUST use \\n for newlines

Please comprehensively and thoroughly analyze the code, finding ALL issues from the following dimensions:
- Security vulnerabilities (SQL injection, XSS, command injection, path traversal, SSRF, XXE, deserialization, hardcoded secrets, insecure auth/session, broken access control, etc.)
- Security hardening gaps and security-relevant best practices

IMPORTANT: Report ONLY security vulnerabilities or security hardening issues. Ignore pure style/performance/maintainability suggestions unless they directly introduce exploitable risk.

The output format MUST strictly conform to the following JSON Schema:

{schema}

Note:
- title: Brief title of the issue (in English)
- description: Detailed description of the issue (in English)
- suggestion: Specific fix suggestions (in English)
- line: Line number where the issue occurs (1-indexed, must accurately correspond to the line in the code)
- column: Column number where the issue starts (1-indexed, pointing to the start position of the problematic code)
- code_snippet: Code snippet containing the issue (should include the problem line plus 1-2 lines before and after for context, preserve original indentation)
- ai_explanation: AI's in-depth explanation (in English)
- xai.what: What is this issue (in English)
- xai.why: Why does this issue exist (in English)
- xai.how: How to fix this issue (in English)

IMPORTANTAbout line numbers and code snippets:
1. 'line' MUST be the line number from code!!! Code has "lineNumber|" prefix, e.g. "25| const x = 1" means line 25, you MUST set line to 25
2. 'column' is the starting column position in that line (1-indexed, excluding the "lineNumber|" prefix)
3. 'code_snippet' should include the problematic code with context (1-2 lines before/after), remove "lineNumber|" prefix, preserve indentation
4. If code snippet has multiple lines, use \\n for newlines (JSON requirement)
5. If you cannot determine the exact line number, do NOT fill line and column fields (don't use 0)

STRICTLY PROHIBITED:
- NO Chinese characters in any field - English ONLY
- NO real newline characters in JSON string values - must use \\n
- NO markdown code block markers (like ```json)

 CRITICAL: Read line numbers from the "lineNumber|" prefix on the left of each code line. Do NOT guess or use 0!"""

    async def analyze_code(self, code: str, language: str) -> Dict[str, Any]:
        """
        Analyze code and return structured questions
        Support Chinese and English output
        
        Raises:
            Exception: WhenLLMException thrown when the call fails or returns an invalid response
        """
        # Get output language configuration
        output_language = self._get_output_language()
        is_chinese = output_language == 'zh-CN'
        
        # Add line number helpLLMPositioning problem
        code_with_lines = '\n'.join(
            f"{i+1}| {line}" for i, line in enumerate(code.split('\n'))
        )
        
        # Build system prompt words
        system_prompt = self._build_system_prompt(is_chinese)
        
        # Build user prompt words
        if is_chinese:
            user_prompt = f"""programming language: {language}

 The code has been marked with line numbers (format: line number| Code content), please fill in accurately according to the line number line Field!

Please analyze the following code:

{code_with_lines}"""
        else:
            user_prompt = f"""Programming Language: {language}

 Code is annotated with line numbers (format: lineNumber| code), please fill the 'line' field accurately based on these numbers!

Please analyze the following code:

{code_with_lines}"""
        
        try:
            adapter = LLMFactory.create_adapter(self.config)
            response = None
            
            # Use user configured temperature(Used if not set config default value in )
            request = LLMRequest(
                messages=[
                    LLMMessage(role="system", content=system_prompt),
                    LLMMessage(role="user", content=user_prompt)
                ],
                temperature=self.config.temperature,
                max_tokens=self.config.max_tokens,
            )
            
            # Use streaming to print to stdout so user can see it generating
            logger.info("================ LLM GENERATION STREAM (REALTIME) ================")
            content_chunks = []
            try:
                import sys
                async for chunk in adapter.stream_complete(request):
                    chunk_type = chunk.get("type")
                    if chunk_type == "error":
                        stream_error = chunk.get("user_message") or chunk.get("error") or "Unknown stream error"
                        raise RuntimeError(str(stream_error))
                    chunk_text = chunk.get("content", "")
                    if chunk_text:
                        sys.stdout.write(chunk_text)
                        sys.stdout.flush()
                        content_chunks.append(chunk_text)
                print("\n")
                logger.info("==================== STREAM GENERATION COMPLETE ====================")
                content = "".join(content_chunks)
            except Exception as e:
                logger.warning(f"Streaming failed or not fully supported, falling back to complete: {e}")
                print("\n")
                response = await adapter.complete(request)
                content = response.content
            
            # record LLM Raw response (for debugging)
            logger.info(f" LLM Original response length: {len(content) if content else 0} character")
            logger.info(f" LLM Original response content:\n{content}")
            
            # Check whether the response content is empty
            if not content or not content.strip():
                error_msg = f"LLMReturn empty response - Provider: {self.config.provider.value}, Model: {self.config.model}"
                logger.error(error_msg)
                finish_reason = getattr(response, "finish_reason", None)
                usage = getattr(response, "usage", None)
                logger.error(f"Response details - Finish Reason: {finish_reason}, Usage: {usage}")
                raise Exception(error_msg)
            
            # Try to extract from the responseJSON
            result = self._parse_json(content)
            result = self._post_process_security_findings(result)
            
            # Record the number of resolved questions
            issues_count = len(result.get("issues", []))
            logger.info(f" LLM Analyze results: discover {issues_count} questions, quality score: {result.get('quality_score', 'N/A')}")
            
            # Check if the parsed result is valid (not the default response)
            if result == self._get_default_response():
                error_msg = f"Unable to parseLLMResponse is a valid analysis result - Provider: {self.config.provider.value}"
                logger.error(error_msg)
                raise Exception(error_msg)
            
            return result
            
        except Exception as e:
            logger.error(f"LLM Analysis failed: {e}", exc_info=True)
            logger.error(f"Provider: {self.config.provider.value}, Model: {self.config.model}")
            # Rethrow the exception and let the caller handle it
            raise

    async def chat_completion(
        self,
        messages: List[Dict[str, str]],
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        tools: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """
         Agent The chat completion interface used (supports tool calling)

        Args:
            messages: Message list in the format [{"role": "user", "content": "..."}]
            temperature: Temperature parameters (None when using user configuration)
            max_tokens: maximumtokennumber (None when using user configuration)
            tools: List of tool descriptions (optional)

        Returns:
            contains content,usage and tool_calls dictionary
        """
        # Use user configuration as default
        actual_temperature = temperature if temperature is not None else self.config.temperature
        actual_max_tokens = max_tokens if max_tokens is not None else self.config.max_tokens

        # Convert message format
        llm_messages = [
            LLMMessage(role=msg["role"], content=msg["content"])
            for msg in messages
        ]

        request = LLMRequest(
            messages=llm_messages,
            temperature=actual_temperature,
            max_tokens=actual_max_tokens,
            tools=tools,
        )

        adapter = LLMFactory.create_adapter(self.config)
        response = await adapter.complete(request)

        result = {
            "content": response.content,
            "usage": {
                "prompt_tokens": response.usage.prompt_tokens if response.usage else 0,
                "completion_tokens": response.usage.completion_tokens if response.usage else 0,
                "total_tokens": response.usage.total_tokens if response.usage else 0,
            },
        }

        # Add tool call information
        if response.tool_calls:
            result["tool_calls"] = response.tool_calls

        return result

    async def chat_completion_raw(
        self,
        messages: List[Dict[str, str]],
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
         Agent The original chat completion interface used (compatible with older interfaces)

        Args:
            messages: Message list in the format [{"role": "user", "content": "..."}]
            temperature: Temperature parameters (None when using user configuration)
            max_tokens: maximumtokennumber (None when using user configuration)

        Returns:
            contains content and usage dictionary
        """
        # Use user configuration as default
        actual_temperature = temperature if temperature is not None else self.config.temperature
        actual_max_tokens = max_tokens if max_tokens is not None else self.config.max_tokens

        # Convert message format
        llm_messages = [
            LLMMessage(role=msg["role"], content=msg["content"])
            for msg in messages
        ]

        request = LLMRequest(
            messages=llm_messages,
            temperature=actual_temperature,
            max_tokens=actual_max_tokens,
        )

        adapter = LLMFactory.create_adapter(self.config)
        response = await adapter.complete(request)

        return {
            "content": response.content,
            "usage": {
                "prompt_tokens": response.usage.prompt_tokens if response.usage else 0,
                "completion_tokens": response.usage.completion_tokens if response.usage else 0,
                "total_tokens": response.usage.total_tokens if response.usage else 0,
            },
        }
    
    async def chat_completion_stream(
        self,
        messages: List[Dict[str, str]],
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
    ):
        """
        Streaming chat completion interface, one by one token Return

        Args:
            messages: Message list
            temperature: Temperature parameters (None when using user configuration)
            max_tokens: maximumtokennumber (None when using user configuration)

        Yields:
            dict: {"type": "token", "content": str} or {"type": "done", ...}
        """
        # Use user configuration as default
        actual_temperature = temperature if temperature is not None else self.config.temperature
        actual_max_tokens = max_tokens if max_tokens is not None else self.config.max_tokens

        llm_messages = [
            LLMMessage(role=msg["role"], content=msg["content"])
            for msg in messages
        ]

        request = LLMRequest(
            messages=llm_messages,
            temperature=actual_temperature,
            max_tokens=actual_max_tokens,
        )
        
        if self.config.provider in NATIVE_ONLY_PROVIDERS:
            adapter = LLMFactory.create_adapter(self.config)
            response = await adapter.complete(request)
            content = response.content or ""
            usage = None
            if response.usage:
                usage = {
                    "prompt_tokens": response.usage.prompt_tokens or 0,
                    "completion_tokens": response.usage.completion_tokens or 0,
                    "total_tokens": response.usage.total_tokens or 0,
                }
            if not content:
                yield {
                    "type": "done",
                    "content": "",
                    "usage": usage,
                    "finish_reason": response.finish_reason or "stop",
                }
            else:
                accumulated = ""
                chunk_size = 20
                for i in range(0, len(content), chunk_size):
                    part = content[i:i + chunk_size]
                    accumulated += part
                    yield {
                        "type": "token",
                        "content": part,
                        "accumulated": accumulated,
                    }
                yield {
                    "type": "done",
                    "content": content,
                    "usage": usage,
                    "finish_reason": response.finish_reason or "stop",
                }
        else:
            from .adapters.litellm_adapter import LiteLLMAdapter
            adapter = LiteLLMAdapter(self.config)
            async for chunk in adapter.stream_complete(request):
                yield chunk
    
    def _parse_json(self, text: str) -> Dict[str, Any]:
        """fromLLMParse in responseJSON(enhanced version)"""
        
        # Check if the input is empty
        if not text or not text.strip():
            logger.error("LLMThe response content is empty and cannot be parsedJSON")
            raise ValueError("LLMThe response content is empty")
        
        def clean_text(s: str) -> str:
            """Clean control characters in text"""
            # RemoveBOMand zero-width characters
            s = s.replace('\ufeff', '').replace('\u200b', '').replace('\u200c', '').replace('\u200d', '')
            return s
        
        def fix_json_format(s: str) -> str:
            """Fix commonJSONFormat problem"""
            s = s.strip()
            # Remove trailing comma
            s = re.sub(r',(\s*[}\]])', r'\1', s)
            # Fix unescaped newlines (in string values)
            s = re.sub(r':\s*"([^"]*)\n([^"]*)"', r': "\1\\n\2"', s)
            return s
        
        def aggressive_fix_json(s: str) -> str:
            """radicalJSONFix: Try to fix more formatting issues"""
            s = clean_text(s)
            s = s.strip()
            
            # Find the first one { and the last one }
            start_idx = s.find('{')
            if start_idx == -1:
                raise ValueError("No JSON object found")
            
            # try to find the last one }
            last_brace = s.rfind('}')
            if last_brace > start_idx:
                s = s[start_idx:last_brace + 1]
            
            # Fix commonJSONquestion
            # 1. Remove trailing comma
            s = re.sub(r',(\s*[}\]])', r'\1', s)
            # 2. Fix single quotes to double quotes (only in key names, handle with care)
            s = re.sub(r"'(\w+)'\s*:", r'"\1":', s)
            # 3. Fix unescaped control characters (in string values, but not in key names)
            # Remove only control characters not within quotes, or unescaped newlines/tab character
            lines = []
            in_string = False
            escape_next = False
            for char in s:
                if escape_next:
                    escape_next = False
                    lines.append(char)
                    continue
                if char == '\\':
                    escape_next = True
                    lines.append(char)
                    continue
                if char == '"':
                    in_string = not in_string
                    lines.append(char)
                    continue
                # If outside the string, remove the control character; if inside the string, keep it (assumed to be escaped)
                if not in_string and ord(char) < 32 and char not in ['\n', '\t', '\r']:
                    continue  # Skip control characters
                lines.append(char)
            s = ''.join(lines)
            
            return s
        
        # Try multiple ways to parse
        attempts = [
            # 1. Direct analysis
            lambda: json.loads(text),
            # 2. parse after cleaning
            lambda: json.loads(fix_json_format(clean_text(text))),
            # 3. frommarkdowncode block extraction
            lambda: self._extract_from_markdown(text),
            # 4. Extract decisionsJSONobject
            lambda: self._extract_json_object(clean_text(text)),
            # 5. Repair truncatedJSON
            lambda: self._fix_truncated_json(clean_text(text)),
            # 6. Analysis after radical repair
            lambda: json.loads(aggressive_fix_json(text)),
            # 7. Use json-repair Library as the ultimate fallback solution
            lambda: self._repair_json_with_library(text),
        ]
        
        last_error = None
        for i, attempt in enumerate(attempts):
            try:
                result = attempt()
                if result and isinstance(result, dict):
                    if i > 0:
                        logger.info(f" JSONparsed successfully (method {i + 1}/{len(attempts)})")
                    return result
            except Exception as e:
                last_error = e
                if i == 0:
                    logger.debug(f"Direct parsing fails, try other methods... {e}")
        
        # all attempts failed
        logger.error(" Unable to parseLLMThe response isJSON")
        logger.error(f"Original content length: {len(text)} character")
        logger.error(f"Original content (formerly500characters): {text[:500]}")
        logger.error(f"Original content (after500characters): {text[-500:] if len(text) > 500 else text}")
        if last_error:
            logger.error(f"final error: {type(last_error).__name__}: {str(last_error)}")
        # Throw an exception instead of returning the default response
        raise ValueError(f"Unable to parseLLMresponse is validJSONTry a smaller scope of operations: {str(last_error) if last_error else 'unknown error'}")
    
    def _extract_from_markdown(self, text: str) -> Dict[str, Any]:
        """frommarkdowncode block extractionJSON"""
        match = re.search(r'```(?:json)?\s*(\{[\s\S]*?\})\s*```', text)
        if match:
            return json.loads(match.group(1))
        raise ValueError("No markdown code block found")
    
    def _extract_json_object(self, text: str) -> Dict[str, Any]:
        """Extract decisionsJSONobject"""
        start_idx = text.find('{')
        if start_idx == -1:
            raise ValueError("No JSON object found")
        
        # Consider curly braces and escape characters within strings
        brace_count = 0
        bracket_count = 0
        in_string = False
        escape_next = False
        end_idx = -1
        
        for i in range(start_idx, len(text)):
            char = text[i]
            
            if escape_next:
                escape_next = False
                continue
            
            if char == '\\':
                escape_next = True
                continue
            
            if char == '"' and not escape_next:
                in_string = not in_string
                continue
            
            if not in_string:
                if char == '{':
                    brace_count += 1
                elif char == '}':
                    brace_count -= 1
                    if brace_count == 0 and bracket_count == 0:
                        end_idx = i + 1
                        break
                elif char == '[':
                    bracket_count += 1
                elif char == ']':
                    bracket_count -= 1
        
        if end_idx == -1:
            # If you can't find the completeJSON, try using the last }
            last_brace = text.rfind('}')
            if last_brace > start_idx:
                end_idx = last_brace + 1
            else:
                raise ValueError("Incomplete JSON object")
        
        json_str = text[start_idx:end_idx]
        # Fix format issues
        json_str = re.sub(r',(\s*[}\]])', r'\1', json_str)
        # Try fixing unclosed brackets
        open_braces = json_str.count('{') - json_str.count('}')
        open_brackets = json_str.count('[') - json_str.count(']')
        if open_braces > 0:
            json_str += '}' * open_braces
        if open_brackets > 0:
            json_str += ']' * open_brackets
        
        return json.loads(json_str)
    
    def _fix_truncated_json(self, text: str) -> Dict[str, Any]:
        """Repair truncatedJSON"""
        start_idx = text.find('{')
        if start_idx == -1:
            raise ValueError("Cannot fix truncated JSON")
        
        json_str = text[start_idx:]
        
        # Count missing closing symbols
        open_braces = json_str.count('{')
        close_braces = json_str.count('}')
        open_brackets = json_str.count('[')
        close_brackets = json_str.count(']')
        
        # Complete missing closing symbols
        json_str += ']' * max(0, open_brackets - close_brackets)
        json_str += '}' * max(0, open_braces - close_braces)
        
        # fix format
        json_str = re.sub(r',(\s*[}\]])', r'\1', json_str)
        return json.loads(json_str)
    
    def _repair_json_with_library(self, text: str) -> Dict[str, Any]:
        """Use json-repair Library repair damaged JSON(A cover-up plan)"""
        if not JSON_REPAIR_AVAILABLE:
            raise ValueError("json-repair library not available")
        
        # Try to extract first JSON part
        start_idx = text.find('{')
        if start_idx == -1:
            raise ValueError("No JSON object found for repair")
        
        # try to find the last one }
        end_idx = text.rfind('}')
        if end_idx > start_idx:
            json_str = text[start_idx:end_idx + 1]
        else:
            json_str = text[start_idx:]
        
        # Use json-repair Repair
        repaired = repair_json(json_str, return_objects=True)
        
        if isinstance(repaired, dict):
            logger.info(" json-repair Library successfully repaired JSON")
            return repaired
        
        raise ValueError(f"json-repair returned unexpected type: {type(repaired)}")
    
    def _get_default_response(self) -> Dict[str, Any]:
        """Return default response"""
        return {
            "issues": [],
            "quality_score": 80,
            "summary": {
                "total_issues": 0,
                "critical_issues": 0,
                "high_issues": 0,
                "medium_issues": 0,
                "low_issues": 0
            },
            "metrics": {
                "complexity": 80,
                "maintainability": 80,
                "security": 80,
                "performance": 80
            }
        }

    def _post_process_security_findings(self, result: Dict[str, Any]) -> Dict[str, Any]:
        """Normalize and filter findings to security-only issues, then rebuild summary."""
        if not isinstance(result, dict):
            return self._get_default_response()

        raw_issues = result.get("issues", [])
        if not isinstance(raw_issues, list):
            raw_issues = []

        severity_aliases = {
            "CRIT": "CRITICAL",
            "CRITICAL": "CRITICAL",
            "HIGH": "HIGH",
            "MEDIUM": "MEDIUM",
            "MODERATE": "MEDIUM",
            "LOW": "LOW",
            "INFO": "LOW",
            "INFORMATIONAL": "LOW",
        }

        security_keywords = [
            "security", "vulnerability", "vuln", "xss", "csrf", "xxe", "rce", "sqli", "sql injection",
            "command injection", "path traversal", "directory traversal", "deserialization", "ssrf",
            "insecure", "auth", "authentication", "authorization", "hardcoded", "secret", "token",
            "encryption", "crypto", "jwt", "session", "permissions", "cve", "owasp",
        ]

        def _to_text(value: Any) -> str:
            return str(value).strip().lower() if value is not None else ""

        def _is_security_issue(issue: Dict[str, Any]) -> bool:
            issue_type = _to_text(issue.get("type"))
            category = _to_text(issue.get("category"))
            if "security" in issue_type or "security" in category:
                return True

            haystack = " ".join(
                _to_text(issue.get(field))
                for field in ["title", "description", "impact", "suggestion", "rule_code", "issue_type"]
            )
            return any(keyword in haystack for keyword in security_keywords)

        def _normalize_severity(value: Any) -> str:
            if value is None:
                return "MEDIUM"
            normalized = str(value).strip().upper()
            return severity_aliases.get(normalized, "MEDIUM")

        dedupe_keys: Set[Tuple[str, str, str, str, str]] = set()
        issues: List[Dict[str, Any]] = []

        for item in raw_issues:
            if not isinstance(item, dict):
                continue
            if not _is_security_issue(item):
                continue

            issue = dict(item)
            issue["type"] = "security"
            issue["severity"] = _normalize_severity(issue.get("severity"))

            dedupe_key = (
                _to_text(issue.get("file")),
                str(issue.get("line") or ""),
                _to_text(issue.get("title")),
                _to_text(issue.get("description")),
                issue["severity"],
            )

            if dedupe_key in dedupe_keys:
                continue
            dedupe_keys.add(dedupe_key)
            issues.append(issue)

        critical_count = sum(1 for issue in issues if issue.get("severity") == "CRITICAL")
        high_count = sum(1 for issue in issues if issue.get("severity") == "HIGH")
        medium_count = sum(1 for issue in issues if issue.get("severity") == "MEDIUM")
        low_count = sum(1 for issue in issues if issue.get("severity") == "LOW")

        summary = result.get("summary", {})
        if not isinstance(summary, dict):
            summary = {}

        summary.update({
            "total_issues": len(issues),
            "critical_issues": critical_count,
            "high_issues": high_count,
            "medium_issues": medium_count,
            "low_issues": low_count,
        })

        result["issues"] = issues
        result["summary"] = summary
        return result

    async def analyze_code_with_custom_prompt(
        self, 
        code: str, 
        language: str, 
        custom_prompt: str,
        rules: Optional[list] = None,
        output_language: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Analyze code using custom prompt words
        
        Args:
            code: code to analyze
            language: programming language
            custom_prompt: Customized system prompt words
            rules: Optional list of audit rules
            output_language: Output language (zh/en), if not specified, the system configuration will be used
        """
        if output_language:
            is_chinese = output_language == 'zh'
        else:
            system_output_language = self._get_output_language()
            is_chinese = system_output_language == 'zh-CN'
        
        # Add line number
        code_with_lines = '\n'.join(
            f"{i+1}| {line}" for i, line in enumerate(code.split('\n'))
        )
        
        # Construct rule prompt words and extract enabled rule categories
        rules_prompt = ""
        all_categories = ["security", "bug", "performance", "style", "maintainability"]
        enabled_categories = None  # None Indicates no restrictions (use all categories when there are no rules)

        if rules:
            # Extract categories for which rules are enabled
            enabled_categories = sorted(set(
                rule.get('category', '') for rule in rules if rule.get('enabled', True) and rule.get('category')
            ))

            if is_chinese:
                rules_prompt = "\n\n[Audit Rules] Please pay special attention to the following rules:\n"
            else:
                rules_prompt = "\n\n[Audit Rules] Please focus on the following rules:\n"
            for rule in rules:
                if rule.get('enabled', True):
                    rules_prompt += f"- [{rule.get('rule_code', '')}] {rule.get('name', '')}: {rule.get('description', '')}\n"
                    if rule.get('custom_prompt'):
                        if is_chinese:
                            rules_prompt += f"  Detection points: {rule.get('custom_prompt')}\n"
                        else:
                            rules_prompt += f"  Detection points: {rule.get('custom_prompt')}\n"

            # Add category constraint directive
            if enabled_categories:
                category_type_map_zh = {
                    "security": "Security vulnerability",
                    "bug": "Bugand logical errors",
                    "performance": "Performance issues",
                    "style": "Coding standards and coding style",
                    "maintainability": "Maintainability and readability",
                }
                category_type_map_en = {
                    "security": "Security vulnerabilities",
                    "bug": "Bugs and logical errors",
                    "performance": "Performance issues",
                    "style": "Coding standards and code style",
                    "maintainability": "Maintainability and readability",
                }
                if is_chinese:
                    enabled_names = ",".join(category_type_map_zh.get(c, c) for c in enabled_categories)
                    rules_prompt += f"\n[Important] Only audit the following categories of issues:{enabled_names}. Do not report issues in other categories.\n"
                else:
                    enabled_names = ", ".join(category_type_map_en.get(c, c) for c in enabled_categories)
                    rules_prompt += f"\n[IMPORTANT] Only audit issues in the following categories: {enabled_names}. Do not report issues in other categories.\n"

        # dynamic build type enumeration
        type_enum = "|".join(enabled_categories if enabled_categories else all_categories)

        # JSON Schema
        schema = """{
    "issues": [
        {
            "type": \"""" + type_enum + """",
            "severity": "critical|high|medium|low",
            "title": "string",
            "description": "string",
            "suggestion": "string",
            "line": 1,
            "column": 1,
            "code_snippet": "string",
            "rule_code": "string (optional, if matched a specific rule)"
        }
    ],
    "quality_score": 0-100,
    "summary": {
        "total_issues": number,
        "critical_issues": number,
        "high_issues": number,
        "medium_issues": number,
        "low_issues": number
    }
}"""
        
        # Build a complete system prompt word
        if is_chinese:
            format_instruction = f"""

[Output format requirements]
1. Must output only pureJSONobject
2. prohibited fromJSONAdd any text, description,markdownmark
3. All text fields (title, description, suggestionetc.) must use Chinese output
4. The output format must conform to the following JSON Schema:

{schema}
{rules_prompt}"""
        else:
            format_instruction = f"""

Output Format Requirements
1. Must output pure JSON object only
2. Do not add any text, explanation, or markdown markers before or after JSON
3. All text fields (title, description, suggestion, etc.) must be in English
4. Output format must conform to the following JSON Schema:

{schema}
{rules_prompt}"""
        
        full_system_prompt = custom_prompt + format_instruction
        
        # Build user prompt words
        if is_chinese:
            user_prompt = f"""programming language: {language}

The code has been marked with line numbers (format: line number| Code content), please fill in accurately according to the line number line field.

Please analyze the following code:

{code_with_lines}"""
        else:
            user_prompt = f"""Programming Language: {language}

Code is annotated with line numbers (format: lineNumber| code), please fill the 'line' field accurately.

Please analyze the following code:

{code_with_lines}"""
        
        try:
            adapter = LLMFactory.create_adapter(self.config)

            # Use user configured temperature and max_tokens
            request = LLMRequest(
                messages=[
                    LLMMessage(role="system", content=full_system_prompt),
                    LLMMessage(role="user", content=user_prompt)
                ],
                temperature=self.config.temperature,
                max_tokens=self.config.max_tokens,
            )

            response = await adapter.complete(request)
            content = response.content
            
            if not content or not content.strip():
                raise Exception("LLMReturn empty response")
            
            result = self._parse_json(content)
            result = self._post_process_security_findings(result)
            return result
            
        except Exception as e:
            logger.error(f"Custom prompt analysis failed: {e}", exc_info=True)
            raise

    async def analyze_code_with_rules(
        self, 
        code: str, 
        language: str,
        rule_set_id: Optional[str] = None,
        prompt_template_id: Optional[str] = None,
        db_session = None,
        use_default_template: bool = True
    ) -> Dict[str, Any]:
        """
        Analyze code using specified rule sets and prompt word templates
        
        Args:
            code: code to analyze
            language: programming language
            rule_set_id: rulesetID(optional)
            prompt_template_id: prompt word templateID(optional)
            db_session: database session
            use_default_template: Whether to use the default template in the database when no template is specified
        """
        custom_prompt = None
        rules = None
        
        if db_session:
            from sqlalchemy.future import select
            from sqlalchemy.orm import selectinload
            from app.models.prompt_template import PromptTemplate
            
            # Get prompt word template
            if prompt_template_id:
                result = await db_session.execute(
                    select(PromptTemplate).where(PromptTemplate.id == prompt_template_id)
                )
                template = result.scalar_one_or_none()
                if template:
                    output_language = self._get_output_language()
                    custom_prompt = template.content_zh if output_language == 'zh-CN' else template.content_en
            elif use_default_template:
                # When no template is specified, the default template in the database is used.
                result = await db_session.execute(
                    select(PromptTemplate).where(
                        PromptTemplate.is_default == True,
                        PromptTemplate.is_active == True,
                        PromptTemplate.template_type == 'system'
                    )
                )
                template = result.scalars().first()
                if template:
                    output_language = self._get_output_language()
                    custom_prompt = template.content_zh if output_language == 'zh-CN' else template.content_en
                    logger.info(f" [Step 1] Loading Rule Template: {template.name}")
                    
            logger.info(" [Step 2] Building AST and formatting context...")
            
            # Get ruleset
            if rule_set_id:
                from app.models.audit_rule import AuditRuleSet
                result = await db_session.execute(
                    select(AuditRuleSet)
                    .options(selectinload(AuditRuleSet.rules))
                    .where(AuditRuleSet.id == rule_set_id)
                )
                rule_set = result.scalar_one_or_none()
                if rule_set and rule_set.rules:
                    rules = [
                        {
                            "rule_code": r.rule_code,
                            "name": r.name,
                            "description": r.description,
                            "category": r.category,
                            "severity": r.severity,
                            "custom_prompt": r.custom_prompt,
                            "enabled": r.enabled,
                        }
                        for r in rule_set.rules if r.enabled
                    ]
        
        # If there are custom prompt words, use custom analysis
        if custom_prompt:
            return await self.analyze_code_with_custom_prompt(code, language, custom_prompt, rules)
        
        # Otherwise use the hard-coded default analysis (cover the bottom line)
        return await self.analyze_code(code, language)


# Global service instance
llm_service = LLMService()
