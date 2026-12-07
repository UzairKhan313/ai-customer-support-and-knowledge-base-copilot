from typing import Annotated

from fastapi import APIRouter, Cookie, HTTPException, Response, status

from app.api.deps import CurrentUser
from app.core.config import settings
from app.core.database import DbSession
from app.core.security import create_access_token
from app.models.user import User
from app.schemas.auth import LoginRequest, TokenResponse
from app.schemas.user import UserCreate, UserRead
from app.services import token_service, user_service
from app.services.token_service import InvalidRefreshTokenError
from app.services.user_service import EmailAlreadyRegisteredError

router = APIRouter(tags=["auth"])

REFRESH_COOKIE_NAME = "refresh_token"
# Browser only sends the cookie to /api/v1/auth/* (not to every API request)
REFRESH_COOKIE_PATH = f"{settings.api_v1_prefix}/auth"

# Reads the "refresh_token" cookie from the request (None if absent)
RefreshCookie = Annotated[str | None, Cookie(alias=REFRESH_COOKIE_NAME)]


# ---------- helpers ----------


def _set_refresh_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=token,
        max_age=settings.jwt_refresh_token_expire_days * 24 * 60 * 60,
        httponly=True,  # JavaScript can't read it → safe from XSS theft
        secure=settings.cookie_secure,  # HTTPS-only in production
        samesite="lax",  # not sent on cross-site POSTs → CSRF protection
        path=REFRESH_COOKIE_PATH,
    )


def _clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(
        key=REFRESH_COOKIE_NAME,
        path=REFRESH_COOKIE_PATH,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
    )


def _token_response(user: User) -> TokenResponse:
    return TokenResponse(
        access_token=create_access_token(str(user.id)),
        expires_in=settings.jwt_access_token_expire_minutes * 60,
    )


# ---------- routes ----------


@router.post("/signup", response_model=UserRead, status_code=status.HTTP_201_CREATED)
async def signup(data: UserCreate, db: DbSession) -> User:
    try:
        return await user_service.create_user(db, data)
    except EmailAlreadyRegisteredError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        ) from None


@router.post("/login", response_model=TokenResponse)
async def login(data: LoginRequest, db: DbSession, response: Response) -> TokenResponse:
    user = await user_service.authenticate_user(db, data.email, data.password)
    if user is None:
        # Same message for "no such email" and "wrong password" → no email enumeration
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="This account is disabled"
        )

    refresh_token = await token_service.create_refresh_token(db, user.id)
    _set_refresh_cookie(response, refresh_token)
    return _token_response(user)


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    db: DbSession, response: Response, refresh_token: RefreshCookie = None
) -> TokenResponse:
    if refresh_token is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not logged in")
    try:
        user, new_refresh_token = await token_service.rotate_refresh_token(db, refresh_token)
    except InvalidRefreshTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired, please log in again",
        ) from None

    _set_refresh_cookie(response, new_refresh_token)
    return _token_response(user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(db: DbSession, response: Response, refresh_token: RefreshCookie = None) -> None:
    if refresh_token:
        await token_service.revoke_refresh_token(db, refresh_token)
    _clear_refresh_cookie(response)


@router.get("/me", response_model=UserRead)
async def me(current_user: CurrentUser) -> User:
    """Return the currently logged-in user."""
    return current_user
