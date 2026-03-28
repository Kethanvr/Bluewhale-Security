"""
Embed model configuration API
independent from LLM configuration, specifically for RAG Embedded model of the system
Use UserConfig.other_config Persistent storage
"""

import asyncio
import json
import time
import uuid
from typing import Any, Optional, List
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from app.api import deps
from app.models.user import User
from app.models.user_config import UserConfig
from app.core.config import settings

router = APIRouter()


# ============ Schemas ============

class EmbeddingProvider(BaseModel):
    """Embed model provider"""
    id: str
    name: str
    description: str
    models: List[str]
    requires_api_key: bool
    default_model: str


class EmbeddingConfig(BaseModel):
    """Embed model configuration"""
    provider: str = Field(description="provider: openai, ollama, azure, cohere, huggingface, jina, qwen")
    model: str = Field(description="Model name")
    api_key: Optional[str] = Field(default=None, description="API Key (if necessary)")
    base_url: Optional[str] = Field(default=None, description="Customize API endpoint")
    dimensions: Optional[int] = Field(default=None, description="vector dimensions (Some models support)")
    batch_size: int = Field(default=100, description="batch size")


class EmbeddingConfigResponse(BaseModel):
    """Configure response"""
    provider: str
    model: str
    api_key: Optional[str] = None  # Return API Key
    base_url: Optional[str]
    dimensions: int
    batch_size: int


class TestEmbeddingRequest(BaseModel):
    """Test embed requests"""
    provider: str
    model: str
    api_key: Optional[str] = None
    base_url: Optional[str] = None
    dimension: Optional[int] = None  # custom dimensions (Ollamaetc. scenes)
    test_text: str = "This is a test text to verify that the embedding model is working properly."


class TestEmbeddingResponse(BaseModel):
    """Test embedded response"""
    success: bool
    message: str
    dimensions: Optional[int] = None
    sample_embedding: Optional[List[float]] = None  # before 5 dimensions
    latency_ms: Optional[int] = None


# ============ Provider configuration ============

EMBEDDING_PROVIDERS: List[EmbeddingProvider] = [
    EmbeddingProvider(
        id="openai",
        name="OpenAI (Compatible DeepSeek/Moonshot/Wisdom spectrum Wait)",
        description="OpenAI official or compatible API, fill in the custom endpoint to connect to other service providers",
        models=[
            "text-embedding-3-small",
            "text-embedding-3-large",
            "text-embedding-ada-002",
        ],
        requires_api_key=True,
        default_model="text-embedding-3-small",
    ),
    EmbeddingProvider(
        id="azure",
        name="Azure OpenAI",
        description="Azure managed OpenAI embedded model",
        models=[
            "text-embedding-3-small",
            "text-embedding-3-large",
            "text-embedding-ada-002",
        ],
        requires_api_key=True,
        default_model="text-embedding-3-small",
    ),
    EmbeddingProvider(
        id="ollama",
        name="Ollama (local)",
        description="Open source embedding model that runs locally (Use /api/embed endpoint)",
        models=[
            "nomic-embed-text",
            "mxbai-embed-large",
            "all-minilm",
            "snowflake-arctic-embed",
            "bge-m3",
            "qwen3-embedding",
        ],
        requires_api_key=False,
        default_model="nomic-embed-text",
    ),
    EmbeddingProvider(
        id="cohere",
        name="Cohere",
        description="Cohere Embed v2 API (api.cohere.com/v2)",
        models=[
            "embed-english-v3.0",
            "embed-multilingual-v3.0",
            "embed-english-light-v3.0",
            "embed-multilingual-light-v3.0",
            "embed-v4.0",
        ],
        requires_api_key=True,
        default_model="embed-multilingual-v3.0",
    ),
    EmbeddingProvider(
        id="huggingface",
        name="HuggingFace",
        description="HuggingFace Inference Providers (router.huggingface.co)",
        models=[
            "sentence-transformers/all-MiniLM-L6-v2",
            "sentence-transformers/all-mpnet-base-v2",
            "BAAI/bge-large-zh-v1.5",
            "BAAI/bge-m3",
        ],
        requires_api_key=True,
        default_model="BAAI/bge-m3",
    ),
    EmbeddingProvider(
        id="jina",
        name="Jina AI",
        description="Jina AI Embed model, code embedding effect is good",
        models=[
            "jina-embeddings-v2-base-code",
            "jina-embeddings-v2-base-en",
            "jina-embeddings-v2-base-zh",
        ],
        requires_api_key=True,
        default_model="jina-embeddings-v2-base-code",
    ),
    EmbeddingProvider(
        id="qwen",
        name="Qwen (DashScope)",
        description="Alibaba Cloud DashScope Qwen Embed model, compatible OpenAI embeddings interface",
        models=[
            "text-embedding-v4",
            "text-embedding-v3",
            "text-embedding-v2",
        ],
        requires_api_key=True,
        default_model="text-embedding-v4",
    ),
]


# ============ Database persistent storage (asynchronous) ============

EMBEDDING_CONFIG_KEY = "embedding_config"


async def get_embedding_config_from_db(db: AsyncSession, user_id: str) -> EmbeddingConfig:
    """Get embedded configuration from database (asynchronous)"""
    result = await db.execute(
        select(UserConfig).where(UserConfig.user_id == user_id)
    )
    user_config = result.scalar_one_or_none()

    if user_config and user_config.other_config:
        try:
            other_config = json.loads(user_config.other_config) if isinstance(user_config.other_config, str) else user_config.other_config
            embedding_data = other_config.get(EMBEDDING_CONFIG_KEY)

            if embedding_data:
                config = EmbeddingConfig(
                    provider=embedding_data.get("provider", settings.EMBEDDING_PROVIDER),
                    model=embedding_data.get("model", settings.EMBEDDING_MODEL),
                    api_key=embedding_data.get("api_key"),
                    base_url=embedding_data.get("base_url"),
                    dimensions=embedding_data.get("dimensions"),
                    batch_size=embedding_data.get("batch_size", 100),
                )
                print(f"[EmbeddingConfig] Read user {user_id} embedded configuration: provider={config.provider}, model={config.model}")
                return config
        except (json.JSONDecodeError, AttributeError) as e:
            print(f"[EmbeddingConfig] parse user {user_id} Configuration failed: {e}")

    # Return to default configuration
    print(f"[EmbeddingConfig] User {user_id} No saved configuration, return to default value")
    return EmbeddingConfig(
        provider=settings.EMBEDDING_PROVIDER,
        model=settings.EMBEDDING_MODEL,
        api_key=settings.LLM_API_KEY,
        base_url=settings.LLM_BASE_URL,
        batch_size=100,
    )


async def save_embedding_config_to_db(db: AsyncSession, user_id: str, config: EmbeddingConfig) -> None:
    """Save embedded configuration to database (asynchronous)"""
    result = await db.execute(
        select(UserConfig).where(UserConfig.user_id == user_id)
    )
    user_config = result.scalar_one_or_none()

    # Prepare to embed configuration data
    embedding_data = {
        "provider": config.provider,
        "model": config.model,
        "api_key": config.api_key,
        "base_url": config.base_url,
        "dimensions": config.dimensions,
        "batch_size": config.batch_size,
    }

    if user_config:
        # Update existing configuration
        try:
            other_config = json.loads(user_config.other_config) if user_config.other_config else {}
        except (json.JSONDecodeError, TypeError):
            other_config = {}

        other_config[EMBEDDING_CONFIG_KEY] = embedding_data
        user_config.other_config = json.dumps(other_config)
        #  Explicit tag other_config The field has been modified, make sure SQLAlchemy Change detected
        flag_modified(user_config, "other_config")
    else:
        # Create new configuration
        user_config = UserConfig(
            id=str(uuid.uuid4()),
            user_id=user_id,
            llm_config="{}",
            other_config=json.dumps({EMBEDDING_CONFIG_KEY: embedding_data}),
        )
        db.add(user_config)

    await db.commit()
    print(f"[EmbeddingConfig] Saved user {user_id} embedded configuration: provider={config.provider}, model={config.model}")


# ============ API Endpoints ============

@router.get("/providers", response_model=List[EmbeddingProvider])
async def list_embedding_providers(
) -> Any:
    current_user = deps.get_current_user()
    """
    Get a list of available embed model providers
    """
    return EMBEDDING_PROVIDERS


@router.get("/config", response_model=EmbeddingConfigResponse)
async def get_current_config(
    db: AsyncSession = Depends(deps.get_db),
) -> Any:
    current_user = deps.get_current_user()
    """
    Get the current embedded model configuration (read from database)
    """
    config = await get_embedding_config_from_db(db, current_user.id)

    # Get dimensions: User-configured dimensions are used first, otherwise the default values are used
    dimensions = config.dimensions if config.dimensions else _get_model_dimensions(config.provider, config.model)

    return EmbeddingConfigResponse(
        provider=config.provider,
        model=config.model,
        api_key=config.api_key,
        base_url=config.base_url,
        dimensions=dimensions,
        batch_size=config.batch_size,
    )


@router.put("/config")
async def update_config(
    config: EmbeddingConfig,
    db: AsyncSession = Depends(deps.get_db),
) -> Any:
    current_user = deps.get_current_user()
    """
    Update embedded model configuration (persisted to database)
    """
    # Authentication provider
    provider_ids = [p.id for p in EMBEDDING_PROVIDERS]
    if config.provider not in provider_ids:
        raise HTTPException(status_code=400, detail=f"Unsupported provider: {config.provider}")

    # Get provider information (for checking API Key requirements)
    provider = next((p for p in EMBEDDING_PROVIDERS if p.id == config.provider), None)
    # Note: Validation of model names is no longer mandatory, allowing users to enter custom models

    # Check API Key
    if provider and provider.requires_api_key and not config.api_key:
        raise HTTPException(status_code=400, detail=f"{config.provider} need API Key")

    # Save to database
    await save_embedding_config_to_db(db, current_user.id, config)

    return {"message": "Configuration saved", "provider": config.provider, "model": config.model}


@router.post("/test", response_model=TestEmbeddingResponse)
async def test_embedding(
    request: TestEmbeddingRequest,
) -> Any:
    current_user = deps.get_current_user()
    """
    Test embedded model configuration
    """
    FIXED_DURATION = 3.0  # Fixed response time to preventSSRFTime side channel attack
    start_time = time.time()

    try:
        from app.services.rag.embeddings import EmbeddingService

        service = EmbeddingService(
            provider=request.provider,
            model=request.model,
            api_key=request.api_key,
            base_url=request.base_url,
            dimension=request.dimension,
            cache_enabled=False,
        )

        embedding = await service.embed(request.test_text)

        elapsed = time.time() - start_time
        latency_ms = int(elapsed * 1000)  # insleepCalculate the actual delay before
        if elapsed < FIXED_DURATION:
            await asyncio.sleep(FIXED_DURATION - elapsed)
        
        return TestEmbeddingResponse(
            success=True,
            message=f"Embed successfully! Dimensions: {len(embedding)}",
            dimensions=len(embedding),
            sample_embedding=embedding[:5],  # before return 5 dimension
            latency_ms=latency_ms,
        )
        
    except Exception as e:
        # Also wait when an exception occurs to ensure consistent time characteristics
        elapsed = time.time() - start_time
        if elapsed < FIXED_DURATION:
            await asyncio.sleep(FIXED_DURATION - elapsed)

        return TestEmbeddingResponse(
            success=False,
            message=f"Embedding failed: {str(e)}",
        )


@router.get("/models/{provider}")
async def get_provider_models(
    provider: str,
) -> Any:
    current_user = deps.get_current_user()
    """
    Get a list of models from a specified provider
    """
    provider_info = next((p for p in EMBEDDING_PROVIDERS if p.id == provider), None)
    
    if not provider_info:
        raise HTTPException(status_code=404, detail=f"Provider does not exist: {provider}")
    
    return {
        "provider": provider,
        "models": provider_info.models,
        "default_model": provider_info.default_model,
        "requires_api_key": provider_info.requires_api_key,
    }


def _get_model_dimensions(provider: str, model: str) -> int:
    """Get model dimensions"""
    dimensions_map = {
        # OpenAI
        "text-embedding-3-small": 1536,
        "text-embedding-3-large": 3072,
        "text-embedding-ada-002": 1536,

        # Ollama
        "nomic-embed-text": 768,
        "mxbai-embed-large": 1024,
        "all-minilm": 384,
        "snowflake-arctic-embed": 1024,
        "bge-m3": 1024,
        "qwen3-embedding": 1024,  # default value,8bThe version is4096

        # Cohere
        "embed-english-v3.0": 1024,
        "embed-multilingual-v3.0": 1024,
        "embed-english-light-v3.0": 384,
        "embed-multilingual-light-v3.0": 384,
        "embed-v4.0": 1024,

        # HuggingFace
        "sentence-transformers/all-MiniLM-L6-v2": 384,
        "sentence-transformers/all-mpnet-base-v2": 768,
        "BAAI/bge-large-zh-v1.5": 1024,
        "BAAI/bge-m3": 1024,
        "BAAI/bge-small-en-v1.5": 384,
        "BAAI/bge-base-en-v1.5": 768,

        # Jina
        "jina-embeddings-v2-base-code": 768,
        "jina-embeddings-v2-base-en": 768,
        "jina-embeddings-v2-base-zh": 768,
        "jina-embeddings-v2-small-en": 512,

        # Qwen (DashScope)
        "text-embedding-v4": 1024,  # Support dimensions: 2048, 1536, 1024(Default), 768, 512, 256, 128, 64
        "text-embedding-v3": 1024,  # Support dimensions: 1024(Default), 768, 512, 256, 128, 64
        "text-embedding-v2": 1536,  # Support dimensions: 1536
    }

    return dimensions_map.get(model, 768)

