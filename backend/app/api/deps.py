import uuid
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.database import DbSession
from app.core.security import decode_access_token
from app.models.user import User

# Reads the "Authorization: Bearer <token>" header.
# auto_error=False → we raise our own 401 with a clear message.
# It also adds the "Authorize" 🔒 button to Swagger UI.
bearer_scheme = HTTPBearer(auto_error=False, description="Access token from POST /auth/login")


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


async def get_current_user(
    db: DbSession,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> User:
    """Resolve the logged-in user from the access token, or raise 401/403."""
    if credentials is None:
        raise _unauthorized("Not authenticated")

    try:
        payload = decode_access_token(credentials.credentials)
        user_id = uuid.UUID(payload["sub"])
    except jwt.ExpiredSignatureError:
        # Distinct message: the frontend should call /auth/refresh and retry
        raise _unauthorized("Token expired") from None
    except (jwt.InvalidTokenError, KeyError, ValueError):
        # Bad signature, wrong type, missing "sub", or "sub" not a UUID
        raise _unauthorized("Invalid token") from None

    user = await db.get(User, user_id)  # fast primary-key lookup
    if user is None:
        raise _unauthorized("User not found")
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="This account is disabled"
        )

    return user


# Use in any route: `async def my_route(current_user: CurrentUser): ...`
CurrentUser = Annotated[User, Depends(get_current_user)]
