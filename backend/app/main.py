import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.api.v1.api import api_router
from app.db.session import AsyncSessionLocal
from app.db.init_db import init_db

# Configuration log
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Disable uvicorn access log and LiteLLM INFO log
logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
logging.getLogger("LiteLLM").setLevel(logging.WARNING)
logging.getLogger("litellm").setLevel(logging.WARNING)


async def check_agent_services():
    """Check optional Agent Depends on service availability"""
    issues = []

    if settings.SANDBOX_ENABLED:
        try:
            import docker

            client = docker.from_env()
            client.ping()
            logger.info("  - Docker Service available")
        except ImportError:
            issues.append("Docker Python Library not installed (pip install docker)")
        except Exception as e:
            issues.append(f"Docker Service unavailable: {e}")
    else:
        logger.info("  - Sandbox Disabled, skipped Docker examine")

    return issues


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application life cycle management
    Initialize the database on startup (create default accounts, etc.)
    """
    logger.info("BlueWhale Backend service starting...")

    # Initialize database (create default account)
    # Note: Need to run first alembic upgrade head Create table structure
    try:
        async with AsyncSessionLocal() as db:
            await init_db(db)
        logger.info("  - Database initialized")
    except Exception as e:
        # Silently skip if the table does not exist and wait for the user to run database migration
        error_msg = str(e)
        if "does not exist" in error_msg or "UndefinedTableError" in error_msg:
            logger.info("The database table has not been created, please run first: alembic upgrade head")
        else:
            logger.warning(f"Database initialization skipped: {e}")

    # examine Agent Serve
    logger.info("examine Agent Dependent services...")
    issues = await check_agent_services()
    if issues:
        logger.warning("=" * 50)
        logger.warning("Agent Service check found problem:")
        for issue in issues:
            logger.warning(f"  - {issue}")
        logger.warning("Some functions may not be available, please check the configuration")
        logger.warning("=" * 50)
    else:
        logger.info("  - Agent Core service check passed")

    logger.info("=" * 50)
    logger.info("BlueWhale Backend service started")
    logger.info(f"API document: http://localhost:8000/docs")
    logger.info("=" * 50)
    logger.info("Demo account: demo@example.com / demo123")
    logger.info("=" * 50)

    yield

    logger.info("BlueWhale Backend service is down")


app = FastAPI(
    title=settings.PROJECT_NAME,
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    lifespan=lifespan
)

# Configure CORS - Allow all origins in development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, replace with specific frontend URL
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix=settings.API_V1_STR)


@app.get("/health")
async def health_check():
    return {"status": "ok"}


@app.get("/")
async def root():
    return {
        "message": "Welcome to BlueWhale API",
        "docs": "/docs",
        "demo_account": {
            "email": "demo@example.com",
            "password": "demo123"
        }
    }
