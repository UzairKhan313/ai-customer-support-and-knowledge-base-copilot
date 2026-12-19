import asyncio
import uuid
from collections.abc import AsyncGenerator, Callable, Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

import app.models  # noqa: F401  (register all tables on Base.metadata)
from app.core.config import settings
from app.core.database import Base, get_db
from app.main import app
from app.models.membership import MemberRole, Membership
from app.services import user_service

# Same server and user as dev, different database → tests never touch your dev data
TEST_DATABASE_URL = settings.database_url.rsplit("/", 1)[0] + "/copilot_test"

# NullPool: never reuse a connection, so it doesn't matter which event loop runs a test
test_engine = create_async_engine(TEST_DATABASE_URL, poolclass=NullPool)
TestSession = async_sessionmaker(test_engine, expire_on_commit=False, autoflush=False)


async def _override_get_db() -> AsyncGenerator[AsyncSession, None]:
    async with TestSession() as session:
        yield session


async def _create_tables() -> None:
    async with test_engine.begin() as conn:
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)


async def _truncate_tables() -> None:
    tables = ", ".join(table.name for table in Base.metadata.sorted_tables)
    async with test_engine.begin() as conn:
        await conn.execute(text(f"TRUNCATE {tables} CASCADE"))


@pytest.fixture(scope="session")
def test_database() -> None:
    """Create all tables once per test run."""
    asyncio.run(_create_tables())


@pytest.fixture
def client(test_database: None) -> Iterator[TestClient]:
    """HTTP client backed by an EMPTY test database (wiped before each test)."""
    asyncio.run(_truncate_tables())
    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def auth_headers(client: TestClient) -> Callable[[str], dict[str, str]]:
    """Sign up + log in a user, return the Authorization header."""

    def _make(email: str) -> dict[str, str]:
        credentials = {"email": email, "password": "Password123"}
        client.post("/api/v1/auth/signup", json=credentials)
        token = client.post("/api/v1/auth/login", json=credentials).json()["access_token"]
        return {"Authorization": f"Bearer {token}"}

    return _make


@pytest.fixture
def add_member(test_database: None) -> Callable[[str, str, MemberRole], None]:
    """Insert a membership directly (invitations come in M17)."""

    def _add(email: str, organization_id: str, role: MemberRole) -> None:
        async def _run() -> None:
            async with TestSession() as session:
                user = await user_service.get_user_by_email(session, email)
                assert user is not None
                session.add(
                    Membership(
                        user_id=user.id, organization_id=uuid.UUID(organization_id), role=role
                    )
                )
                await session.commit()

        asyncio.run(_run())

    return _add


@pytest.fixture
def run_in_db(client: TestClient):
    """
    Run `async def work(session)` against the (freshly wiped) test database:
        result = run_in_db(work)
    Depends on `client`, so the database is empty and the app's tables exist.
    """

    def _run(work):
        async def _with_session():
            async with TestSession() as session:
                return await work(session)

        return asyncio.run(_with_session())

    return _run


@pytest.fixture(autouse=True)
def queued_jobs(monkeypatch) -> list[tuple]:
    """
    Record the jobs the documents API and the hallucination check (M57) enqueue instead
    of sending them to your dev Redis (where a running worker would try to process them).
    """
    jobs: list[tuple] = []

    async def _fake_enqueue(function_name: str, *args, **kwargs) -> str:
        jobs.append((function_name, *args))
        return f"test-job-{len(jobs)}"

    monkeypatch.setattr("app.api.v1.documents.enqueue", _fake_enqueue)
    monkeypatch.setattr("app.services.hallucination_check.enqueue", _fake_enqueue)
    return jobs


@pytest.fixture(autouse=True)
def no_query_rewriting(monkeypatch) -> None:
    """
    Follow-up rewriting (M40) calls the LLM. Off by default in tests, so a test that
    continues a conversation never reaches a real provider with your .env keys;
    test_query_rewriting.py switches it back on with a fake LLM.
    """
    monkeypatch.setattr(settings, "rewrite_enabled", False)


@pytest.fixture(autouse=True)
def no_reranking(monkeypatch) -> None:
    """
    The reranker (M39) is a real model: off by default in tests, so the chat tests stay
    fast and their expected order doesn't depend on it (and the API doesn't load it at
    startup). Tests of the reranker and the pipeline switch it on with a fake one.
    """
    monkeypatch.setattr(settings, "rerank_enabled", False)
