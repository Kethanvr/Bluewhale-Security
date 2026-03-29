import re

path = '/home/kethanvr/Documents/Main-Projects/bluewhale/backend/app/services/llm/service.py'
with open(path, 'r') as f:
    code = f.read()

target = """            #  If the user explicitly provided a provider in the frontend, do not fall back to .env for keys/models
            is_explicit_user_provider = bool(user_llm_config.get('llmProvider'))
            
            #  API Key Priority: User Configuration > General configuration of environment variables > Environment variable platform-specific configuration
            api_key = user_llm_config.get('llmApiKey')
            if not api_key: api_key = self._get_provider_api_key_from_user_config(provider, user_llm_config)
            if not api_key and not is_explicit_user_provider: api_key = getattr(settings, 'LLM_API_KEY', '')
            if not api_key and not is_explicit_user_provider: api_key = self._get_provider_api_key(provider)
            
            
            #  Base URL Priority: User Configuration > environment variables
            base_url = user_llm_config.get('llmBaseUrl')
            if not base_url and not is_explicit_user_provider: base_url = getattr(settings, 'LLM_BASE_URL', None)
            if not base_url: base_url = self._get_provider_base_url(provider)
            
            #  Model Priority: User Configuration > environment variables > Default model
            model = user_llm_config.get('llmModel')
            if not model and not is_explicit_user_provider: model = getattr(settings, 'LLM_MODEL', '')
            if not model: model = DEFAULT_MODELS.get(provider, 'gpt-4o-mini')"""

replacement = """            # Only fallback to .env settings if the requested provider matches the .env provider
            env_provider_str = getattr(settings, 'LLM_PROVIDER', 'openai')
            is_same_provider_as_env = (provider_str == env_provider_str)
            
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
                model = DEFAULT_MODELS.get(provider, 'gpt-4o-mini')"""

code = code.replace(target, replacement)
with open(path, 'w') as f:
    f.write(code)

print("fallback fixed again.")
