import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.database import engine
from app.core.queue import close_queue, init_queue
from app.core.tracing import configure_tracing
from app.retrieval.reranker import get_reranker_service
from app.services.embeddings import get_embedding_service
from app.services.storage_service import storage

logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    configure_tracing()  # LangSmith, only if switched on in .env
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
    try:
        # Load the embedding model NOW, not on the first question: otherwise the first chat
        # after every restart waits 2-4 s for it (measured in M35). Same as the worker (M29).
        await run_in_threadpool(get_embedding_service().warm_up)
    except Exception:
        logger.warning("Embedding model not loaded at startup; it will load on first use.")
    if settings.rerank_enabled:
        try:
            await run_in_threadpool(get_reranker_service().warm_up)
        except Exception:
            logger.warning("Reranker model not loaded at startup; it will load on first use.")
    yield
    # Shutdown
    await close_queue()
    await engine.dispose()


app = create_app()
