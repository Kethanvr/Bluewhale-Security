import re

path = '/home/kethanvr/Documents/Main-Projects/bluewhale/backend/app/services/llm/adapters/litellm_adapter.py'
with open(path, 'r') as f:
    code = f.read()

target = """        # Other providers require API Key
        if not self.config.api_key:
            raise LLMError(
                f"API KeyNot configured ({self.config.provider.value})",
                self.config.provider,
            )"""

replacement = """        # Other providers require API Key
        import logging
        logger = logging.getLogger(__name__)
        logger.info(f"==> validate_config: api_key is type {type(self.config.api_key)}, value is '{self.config.api_key}'")
        if not self.config.api_key:
            raise LLMError(
                f"API KeyNot configured ({self.config.provider.value})",
                self.config.provider,
            )"""

code = code.replace(target, replacement)
with open(path, 'w') as f:
    f.write(code)

print("added debug for validate_config")
