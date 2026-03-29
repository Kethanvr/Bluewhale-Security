import sys
import os

# Append backend directory so we can import app modules
sys.path.append(os.path.join(os.getcwd(), 'backend'))

from backend.app.core.config import settings

print(f"settings.LLM_PROVIDER: {settings.LLM_PROVIDER}")
print(f"settings.LLM_API_KEY: {settings.LLM_API_KEY}")

