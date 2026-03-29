import re

path = '/home/kethanvr/Documents/Main-Projects/bluewhale/backend/app/services/llm/service.py'
with open(path, 'r') as f:
    code = f.read()

target = """            #  API Key Priority: User Configuration > General configuration of environment variables > Environment variable platform-specific configuration
            api_key = (
                user_llm_config.get('llmApiKey') or
                getattr(settings, 'LLM_API_KEY', '') or
                self._get_provider_api_key_from_user_config(provider, user_llm_config) or
                self._get_provider_api_key(provider)
            )
            
            #  Base URL Priority: User Configuration > environment variables
            base_url = (
                user_llm_config.get('llmBaseUrl') or
                getattr(settings, 'LLM_BASE_URL', None) or
                self._get_provider_base_url(provider)
            )
            
            #  Model Priority: User Configuration > environment variables > Default model
            model = (
                user_llm_config.get('llmModel') or
                getattr(settings, 'LLM_MODEL', '') or
                DEFAULT_MODELS.get(provider, 'gpt-4o-mini')
            )"""

replacement = """            #  If the user explicitly provided a provider in the frontend, do not fall back to .env for keys/models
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

code = code.replace(target, replacement)

with open(path, 'w') as f:
    f.write(code)

print("env fallback fixed.")
