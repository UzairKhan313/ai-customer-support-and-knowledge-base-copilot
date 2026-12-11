import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.database import engine
from app.core.queue import close_queue, init_queue
from app.services.storage_service import storage

logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    # Allow the Next.js frontend to call the API from the browser
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,  # needed later for refresh-token cookies
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(api_router, prefix=settings.api_v1_prefix)
    return app


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: storage bucket + job queue (both optional for auth/orgs to work)
    try:
        await storage.ensure_bucket()
    except Exception:
        logger.warning(
            "Object storage not reachable at %s. Uploads will fail until it's running "
            "(docker compose up -d storage).",
            settings.s3_endpoint,
        )
    try:
        await init_queue()
    except Exception:
        logger.warning(
            "Redis not reachable at %s. Background jobs will fail until it's running "
            "(docker compose up -d redis).",
            settings.redis_url,
        )
    yield
    # Shutdown
    await close_queue()
    await engine.dispose()


app = create_app()
