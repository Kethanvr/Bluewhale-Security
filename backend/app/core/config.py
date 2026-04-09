import os
from pathlib import Path
from typing import Any, List, Union, Optional
from pydantic import AnyHttpUrl, validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    PROJECT_NAME: str = "BlueWhale"
    API_V1_STR: str = "/api/v1"
    
    # SECURITY
    SECRET_KEY: str = "changethis_in_production_to_a_long_random_string"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 8  # 8 days
    
    # CORS
    BACKEND_CORS_ORIGINS: List[AnyHttpUrl] = []

    @validator("BACKEND_CORS_ORIGINS", pre=True)
    def assemble_cors_origins(cls, v: Union[str, List[str]]) -> Union[List[str], str]:
        if isinstance(v, str) and not v.startswith("["):
            return [i.strip() for i in v.split(",")]
        elif isinstance(v, (list, str)):
            return v
        raise ValueError(v)

    # Database
    POSTGRES_SERVER: str = "db"
    POSTGRES_USER: str = "postgres"
    POSTGRES_PASSWORD: str = "postgres"
    POSTGRES_DB: str = "deepaudit"
    DATABASE_URL: str | None = None

    @staticmethod
    def _normalize_sqlite_url(db_url: str) -> str:
        """Resolve relative sqlite URLs against the backend directory."""
        sqlite_prefixes = ("sqlite:///", "sqlite+aiosqlite:///")
        if not db_url.startswith(sqlite_prefixes):
            return db_url

        # Keep in-memory and absolute sqlite urls unchanged.
        if db_url in {"sqlite:///:memory:", "sqlite+aiosqlite:///:memory:"}:
            return db_url

        for prefix in sqlite_prefixes:
            if db_url.startswith(prefix):
                sqlite_path = db_url[len(prefix):]
                if sqlite_path.startswith("/"):
                    return db_url

                backend_dir = Path(__file__).resolve().parents[2]
                absolute_path = (backend_dir / sqlite_path).resolve().as_posix()
                return f"{prefix}{absolute_path}"

        return db_url

    @validator("DATABASE_URL", pre=True)
    def assemble_db_connection(cls, v: str | None, values: dict[str, Any]) -> str:
        if isinstance(v, str):
            return cls._normalize_sqlite_url(v)
        return cls._normalize_sqlite_url("sqlite+aiosqlite:///./bluewhale.db")

    # LLMConfiguration
    LLM_PROVIDER: str = "openai"  # gemini, openai, claude, qwen, deepseek, zhipu, moonshot, baidu, minimax, doubao, ollama
    LLM_API_KEY: Optional[str] = None
    LLM_MODEL: Optional[str] = None  # Used when not specifiedproviderThe default model of
    LLM_BASE_URL: Optional[str] = None  # CustomizeAPIEndpoints (such as transit stations)
    LLM_TIMEOUT: int = 150  # Timeout (seconds)
    LLM_TEMPERATURE: float = 0.1
    LLM_MAX_TOKENS: int = 4096

    # Agent Streaming timeout configuration (seconds)
    LLM_FIRST_TOKEN_TIMEOUT: int = 30  # Waiting for the firstTokentimeout period
    LLM_STREAM_TIMEOUT: int = 60  # Two in streaming outputTokentimeout between
    SUB_AGENT_TIMEOUT_SECONDS: int = 600  # sonAgenttimeout (10minutes)
    TOOL_TIMEOUT_SECONDS: int = 60  # Tool execution default timeout
    
    # eachLLMprovider'sAPI KeyConfiguration (compatible with individual configuration)
    OPENAI_API_KEY: Optional[str] = None
    OPENAI_BASE_URL: Optional[str] = None
    GEMINI_API_KEY: Optional[str] = None
    CLAUDE_API_KEY: Optional[str] = None
    QWEN_API_KEY: Optional[str] = None
    DEEPSEEK_API_KEY: Optional[str] = None
    ZHIPU_API_KEY: Optional[str] = None
    MOONSHOT_API_KEY: Optional[str] = None
    BAIDU_API_KEY: Optional[str] = None  # Try a smaller scope of operations: api_key:secret_key
    MINIMAX_API_KEY: Optional[str] = None
    DOUBAO_API_KEY: Optional[str] = None

    # Backward-compatible aliases for local Ollama setup
    LOCAL_LLM_API_KEY: Optional[str] = None
    LOCAL_LLM: Optional[str] = None
    LOCAL_LLM_BASE_URL: Optional[str] = None

    OLLAMA_BASE_URL: Optional[str] = "http://localhost:11434/v1"

    @validator("LLM_API_KEY", pre=True, always=True)
    def assemble_llm_api_key(cls, v: Optional[str], values: dict[str, Any]) -> Optional[str]:
        if isinstance(v, str) and v.strip():
            return v.strip()

        provider = str(values.get("LLM_PROVIDER", "")).strip().lower()
        if provider == "ollama":
            local_api_key = values.get("LOCAL_LLM_API_KEY") or os.getenv("LOCAL_LLM_API_KEY")
            if isinstance(local_api_key, str) and local_api_key.strip():
                return local_api_key.strip()

        return v

    @validator("LLM_MODEL", pre=True, always=True)
    def assemble_llm_model(cls, v: Optional[str], values: dict[str, Any]) -> Optional[str]:
        if isinstance(v, str) and v.strip():
            return v.strip()

        provider = str(values.get("LLM_PROVIDER", "")).strip().lower()
        if provider == "ollama":
            local_model = values.get("LOCAL_LLM") or os.getenv("LOCAL_LLM")
            if isinstance(local_model, str) and local_model.strip():
                return local_model.strip()

        return v

    @validator("OLLAMA_BASE_URL", pre=True, always=True)
    def assemble_ollama_base_url(cls, v: Optional[str], values: dict[str, Any]) -> str:
        if isinstance(v, str) and v.strip():
            return v.strip()

        local_base_url = values.get("LOCAL_LLM_BASE_URL") or os.getenv("LOCAL_LLM_BASE_URL")
        if isinstance(local_base_url, str) and local_base_url.strip():
            return local_base_url.strip()

        return "http://localhost:11434/v1"
    
    # GitHubConfiguration
    GITHUB_TOKEN: Optional[str] = None
    
    # GitLabConfiguration
    GITLAB_TOKEN: Optional[str] = None
    
    # GiteaConfiguration
    GITEA_TOKEN: Optional[str] = None
    
    # Scan configuration
    MAX_ANALYZE_FILES: int = 0  # Maximum number of analysis files,0means unlimited
    MAX_FILE_SIZE_BYTES: int = 200 * 1024  # Maximum file size 200KB
    LLM_CONCURRENCY: int = 3  # LLMNumber of concurrencies
    LLM_GAP_MS: int = 2000  # LLMRequest interval (milliseconds)
    
    # ZIPFile storage configuration
    ZIP_STORAGE_PATH: str = "./uploads/zip_files"  # ZIPFile storage directory
    
    # Output language configuration - support zh-CN(Chinese) and en-US(English)
    OUTPUT_LANGUAGE: str = "zh-CN"
    
    # ============ Agent Module configuration ============

    # Embed model configuration (independent of LLM configuration)
    EMBEDDING_PROVIDER: str = "openai"  # openai, azure, ollama, cohere, huggingface, jina, qwen
    EMBEDDING_MODEL: str = "text-embedding-3-small"
    EMBEDDING_API_KEY: Optional[str] = None  # Embed model specific API Key(leave blank to use LLM_API_KEY)
    EMBEDDING_BASE_URL: Optional[str] = None  # Embed model specific Base URL(leave blank to use provider default address)
    
    # Vector database configuration
    VECTOR_DB_PATH: str = "./data/vector_db"  # Vector database persistence directory

    # SSHConfiguration
    SSH_CONFIG_PATH: str = "./data/ssh"  # SSHConfiguration directory (storageknown_hostsetc.)
    SSH_CLONE_TIMEOUT: int = 300  # SSHClone timeout (seconds)
    SSH_TEST_TIMEOUT: int = 15  # SSHTest connection timeout (seconds)
    SSH_CONNECT_TIMEOUT: int = 10  # SSHConnection timeout (seconds)
    
    # Agent Configuration
    AGENT_ENABLED: bool = True
    SANDBOX_ENABLED: bool = False
    RAG_ENABLED: bool = False
    EMBEDDING_ENABLED: bool = False

    AGENT_MAX_ITERATIONS: int = 50  # Agent Maximum number of iterations
    AGENT_TOKEN_BUDGET: int = 100000  # Agent Token budget
    AGENT_TIMEOUT_SECONDS: int = 1800  # Agent timeout (30minutes)
    
    # Sandbox configuration (required)
    SANDBOX_IMAGE: str = "deepaudit/sandbox:latest"  # sandbox Docker mirror
    SANDBOX_MEMORY_LIMIT: str = "512m"  # Sandbox memory limit
    SANDBOX_CPU_LIMIT: float = 1.0  # sandbox CPU Limit
    SANDBOX_TIMEOUT: int = 60  # Sandbox command timeout (seconds)
    SANDBOX_NETWORK_MODE: str = "none"  # Sandbox network mode (none, bridge)
    SANDBOX_CAP_DROP: str = "SYS_ADMIN,NET_ADMIN,SYS_PTRACE,SYS_RAWIO,SYS_MODULE,SYS_BOOT,MKNOD,AUDIT_WRITE,AUDIT_CONTROL,SETFCAP,MAC_OVERRIDE,MAC_ADMIN"  # discarded Linux capabilities, comma separated, settings ALL Discard all
    SANDBOX_NO_NEW_PRIVILEGES: bool = True  # Privilege escalation is prohibited and may need to be shut down in some environments
    
    # RAG Configuration
    RAG_CHUNK_SIZE: int = 1500  # Code block size (Token)
    RAG_CHUNK_OVERLAP: int = 50  # Code blocks overlap (Token)
    RAG_TOP_K: int = 10  # Retrieve return quantity

    class Config:
        case_sensitive = True
        env_file = str(Path(__file__).resolve().parents[2] / ".env")
        extra = "ignore"  # Ignore additional environment variables (such as VITE_* front-end variables)


settings = Settings()
