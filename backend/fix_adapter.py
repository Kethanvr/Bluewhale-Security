with open("/home/kethanvr/Documents/Main-Projects/bluewhale/backend/app/services/llm/adapters/litellm_adapter.py", "r") as f:
    code = f.read()

import re

# We will patch _get_api_base to ignore base_url if provider is gemini but base_url looks like ollama, or just ignore base_url for gemini since it doesn't need one typically unless specified for vertex.
target = """    def _get_api_base(self) -> Optional[str]:
        \"\"\"get API Basics URL\"\"\"
        # Prioritize user configuration base_url
        if self.config.base_url:
            return self.config.base_url"""

replacement = """    def _get_api_base(self) -> Optional[str]:
        \"\"\"get API Basics URL\"\"\"
        # If user switches from ollama to gemini, the old llmBaseUrl might falsely remain saved in the DB
        if self.config.provider == LLMProvider.GEMINI and self.config.base_url and '11434' in self.config.base_url:
            return None

        # Prioritize user configuration base_url
        if self.config.base_url:
            return self.config.base_url"""

code = code.replace(target, replacement)

with open("/home/kethanvr/Documents/Main-Projects/bluewhale/backend/app/services/llm/adapters/litellm_adapter.py", "w") as f:
    f.write(code)

print("Adapter patched.")
