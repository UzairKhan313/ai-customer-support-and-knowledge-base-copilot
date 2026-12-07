import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.refresh_token import RefreshToken
from app.models.user import User


class InvalidRefreshTokenError(Exception):
    """Refresh token is unknown, expired, revoked, or belongs to an inactive user."""


def hash_token(token: str) -> str:
    """SHA-256 of the raw token. This is what we store and look up."""
    return hashlib.sha256(token.encode()).hexdigest()


def _add_refresh_token(db: AsyncSession, user_id: uuid.UUID) -> str:
    """Create a new token row (not committed yet) and return the RAW token."""
    raw_token = secrets.token_urlsafe(48)  # ~384 bits of randomness
    db.add(
        RefreshToken(
            user_id=user_id,
            token_hash=hash_token(raw_token),
            expires_at=datetime.now(UTC) + timedelta(days=settings.jwt_refresh_token_expire_days),
        )
    )
    return raw_token


async def create_refresh_token(db: AsyncSession, user_id: uuid.UUID) -> str:
    raw_token = _add_refresh_token(db, user_id)
    await db.commit()
    return raw_token


async def rotate_refresh_token(db: AsyncSession, raw_token: str) -> tuple[User, str]:
    """Validate a refresh token, revoke it, and issue a new one (rotation)."""
    now = datetime.now(UTC)
    result = await db.execute(
        select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw_token))
    )
    token = result.scalar_one_or_none()

    if token is None:
        raise InvalidRefreshTokenError("Unknown token")

    if token.revoked_at is not None:
        # A revoked token was used again → it was probably stolen.
        # Kill ALL sessions of this user to lock the attacker out.
        await revoke_all_user_tokens(db, token.user_id)
        raise InvalidRefreshTokenError("Token reuse detected")

    if token.expires_at <= now:
        raise InvalidRefreshTokenError("Token expired")

    user = await db.get(User, token.user_id)
    if user is None or not user.is_active:
        raise InvalidRefreshTokenError("User inactive")

    # Rotation: old token revoked + new token created in ONE transaction
    token.revoked_at = now
    new_raw_token = _add_refresh_token(db, user.id)
    await db.commit()
    return user, new_raw_token


async def revoke_refresh_token(db: AsyncSession, raw_token: str) -> None:
    """Logout: revoke this one token (no error if it's unknown or already revoked)."""
    await db.execute(
        update(RefreshToken)
        .where(RefreshToken.token_hash == hash_token(raw_token), RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )
    await db.commit()


async def revoke_all_user_tokens(db: AsyncSession, user_id: uuid.UUID) -> None:
    """Revoke every active refresh token of a user (all devices)."""
    await db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )
    await db.commit()
