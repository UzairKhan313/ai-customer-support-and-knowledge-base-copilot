"""Create a local dev user, or reset its password if it already exists.

Run from the backend/ folder:

    uv run python -m scripts.seed_user
    uv run python -m scripts.seed_user --email me@test.com --password secret123 --name "Me"

Safe to re-run: afterwards the user exists and logs in with the given password.
"""

import argparse
import asyncio

from fastapi.concurrency import run_in_threadpool

from app.core.database import AsyncSessionLocal, engine
from app.core.security import hash_password
from app.schemas.user import UserCreate
from app.services.user_service import create_user, get_user_by_email

DEFAULT_EMAIL = "uzair@test.com"
DEFAULT_PASSWORD = "admin123"


async def seed_user(data: UserCreate) -> None:
    async with AsyncSessionLocal() as db:
        user = await get_user_by_email(db, data.email)

        if user is None:
            # Same path as signup: hashes the password and creates the default workspace
            user = await create_user(db, data)
            print(f"Created {user.email} ({user.id})")
            return

        user.hashed_password = await run_in_threadpool(hash_password, data.password)
        if data.full_name:
            user.full_name = data.full_name
        await db.commit()
        print(f"Already existed, password reset: {user.email} ({user.id})")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--email", default=DEFAULT_EMAIL)
    parser.add_argument("--password", default=DEFAULT_PASSWORD)
    parser.add_argument("--name", default=None, help="full name (optional)")
    args = parser.parse_args()

    # Reuse the signup schema: validates + lowercases the email, enforces password length
    data = UserCreate(email=args.email, password=args.password, full_name=args.name)

    async def run() -> None:
        try:
            await seed_user(data)
        finally:
            await engine.dispose()

    asyncio.run(run())


if __name__ == "__main__":
    main()
