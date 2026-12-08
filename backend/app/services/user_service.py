from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import DUMMY_PASSWORD_HASH, hash_password, verify_password
from app.models.user import User
from app.schemas.user import UserCreate
from app.services.organization_service import add_organization


class EmailAlreadyRegisteredError(Exception):
    """Raised when signing up with an email that already exists."""


async def get_user_by_email(db: AsyncSession, email: str) -> User | None:
    result = await db.execute(select(User).where(User.email == email))
    return result.scalar_one_or_none()


def _default_org_name(user: User) -> str:
    """'Uzair Khan' -> "Uzair Khan's Workspace"; no name -> "uzair's Workspace" """
    owner = user.full_name or user.email.split("@")[0]
    return f"{owner}'s Workspace"


async def create_user(db: AsyncSession, data: UserCreate) -> User:
    # Argon2 is deliberately slow (CPU work) → run it in a thread so the
    # async event loop stays free to handle other requests meanwhile
    hashed = await run_in_threadpool(hash_password, data.password)

    user = User(email=data.email, hashed_password=hashed, full_name=data.full_name)
    db.add(user)
    try:
        await db.flush()  # INSERT now: get user.id and detect a duplicate email early
    except IntegrityError as exc:
        await db.rollback()
        raise EmailAlreadyRegisteredError(data.email) from exc

    # Every new user gets their own workspace, in the SAME transaction
    await add_organization(db, owner_id=user.id, name=_default_org_name(user))

    await db.commit()  # user + organization + membership saved together (or none of them)
    await db.refresh(user)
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
