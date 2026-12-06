from collections.abc import AsyncGenerator
from typing import Annotated

from fastapi import Depends
from sqlalchemy import MetaData
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.core.config import settings

# Predictable names for indexes/constraints -> clean, reviewable migrations (M06)
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Parent class for all database models (User, Document, ...)."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)


# One engine for the whole app: it manages a pool of reusable connections
engine = create_async_engine(
    settings.database_url,
    echo=False,  # set True to print every SQL query (useful for debugging)
    pool_pre_ping=True,  # test a connection before using it (handles DB restarts)
    pool_size=5,
    max_overflow=10,
)

# Factory that creates a new session (unit of work) per request
AsyncSessionLocal = async_sessionmaker(
    engine,
    expire_on_commit=False,  # objects stay usable after commit (needed for async)
    autoflush=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency: one session per request, always closed afterwards."""
    async with AsyncSessionLocal() as session:
        yield session


DbSession = Annotated[AsyncSession, Depends(get_db)]
