from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import DUMMY_PASSWORD_HASH, hash_password, verify_password
from app.models.user import User
from app.schemas.user import UserCreate


class EmailAlreadyRegisteredError(Exception):
    """Raised when signing up with an email that already exists."""


async def get_user_by_email(db: AsyncSession, email: str) -> User | None:
    result = await db.execute(select(User).where(User.email == email))
    return result.scalar_one_or_none()


async def create_user(db: AsyncSession, data: UserCreate) -> User:
    # Argon2 is deliberately slow (CPU work) → run it in a thread so the
    # async event loop stays free to handle other requests meanwhile
    hashed = await run_in_threadpool(hash_password, data.password)

    user = User(email=data.email, hashed_password=hashed, full_name=data.full_name)
    db.add(user)
    try:
        await db.commit()
    except IntegrityError as exc:
        # The unique index on email rejected it (also safe if two signups race)
        await db.rollback()
        raise EmailAlreadyRegisteredError(data.email) from exc

    await db.refresh(user)  # load DB-generated values like created_at
    return user


async def authenticate_user(db: AsyncSession, email: str, password: str) -> User | None:
    """Return the user if email + password are correct, otherwise None."""
    user = await get_user_by_email(db, email)

    if user is None or user.hashed_password is None:
        # Unknown email, or a Google-only account with no password.
        # Still do a hash check so the response time looks the same.
        await run_in_threadpool(verify_password, password, DUMMY_PASSWORD_HASH)
        return None

    if not await run_in_threadpool(verify_password, password, user.hashed_password):
        return None

    return user
