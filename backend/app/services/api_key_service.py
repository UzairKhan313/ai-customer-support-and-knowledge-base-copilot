"""M45: the public keys websites use to reach an assistant."""

import secrets

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.models.api_key import ApiKey
from app.models.assistant import Assistant

KEY_PREFIX = "pk_"  # "public key": says at a glance that it isn't a secret


def new_public_key() -> str:
    return KEY_PREFIX + secrets.token_urlsafe(24)  # 32 random characters, unguessable


async def add_api_key(db: AsyncSession, assistant: Assistant) -> ApiKey:
    """Every assistant gets its key when it's created (no website allowed yet)."""
    api_key = ApiKey(
        organization_id=assistant.organization_id,
        assistant_id=assistant.id,
        public_key=new_public_key(),
        allowed_domains=[],
    )
    db.add(api_key)
    await db.flush()
    return api_key


async def get_for_assistant(db: AsyncSession, assistant: Assistant) -> ApiKey:
    result = await db.execute(select(ApiKey).where(ApiKey.assistant_id == assistant.id))
    return result.scalar_one_or_none() or await add_api_key(db, assistant)


async def get_by_public_key(db: AsyncSession, public_key: str) -> ApiKey | None:
    """The key with its assistant loaded (the public chat needs both)."""
    result = await db.execute(
        select(ApiKey).options(joinedload(ApiKey.assistant)).where(ApiKey.public_key == public_key)
    )
    return result.scalar_one_or_none()


async def regenerate(db: AsyncSession, api_key: ApiKey) -> ApiKey:
    """A new key; the old one stops working at once (websites need the new snippet)."""
    api_key.public_key = new_public_key()
    await db.commit()
    await db.refresh(api_key)
    return api_key


async def set_allowed_domains(db: AsyncSession, api_key: ApiKey, domains: list[str]) -> ApiKey:
    api_key.allowed_domains = domains
    await db.commit()
    await db.refresh(api_key)
    return api_key
