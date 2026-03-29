import re

path = '/home/kethanvr/Documents/Main-Projects/bluewhale/backend/app/services/llm/service.py'
with open(path, 'r') as f:
    code = f.read()

target = """    @property
    def config(self) -> LLMConfig:
        if self._config is None:
            config = self._init_config()
            logger.info("================ LLM CONFIGURATION STAGE ================")
            logger.info(f"➜ Engine: {config.provider.value.upper()}")
            logger.info(f"➜ Target Model: {config.model}")
            if config.base_url: logger.info(f"➜ Custom Base URL: {config.base_url}")
            logger.info("=========================================================")
            
        return self._config"""

replacement = """    @property
    def config(self) -> LLMConfig:
        if self._config is None:
            config = self._init_config()
            logger.info("================ LLM CONFIGURATION STAGE ================")
            logger.info(f"➜ Engine: {config.provider.value.upper()}")
            logger.info(f"➜ Target Model: {config.model}")
            if config.base_url: logger.info(f"➜ Custom Base URL: {config.base_url}")
            logger.info("=========================================================")
            self._config = config
            
        return self._config"""

code = code.replace(target, replacement)

with open(path, 'w') as f:
    f.write(code)

print("config bug fixed.")
