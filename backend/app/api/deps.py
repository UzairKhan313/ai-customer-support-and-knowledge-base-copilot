import uuid
from dataclasses import dataclass
from typing import Annotated

import jwt
from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.database import DbSession
from app.core.security import decode_access_token
from app.models.membership import MemberRole
from app.models.organization import Organization
from app.models.user import User
from app.services import organization_service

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


# ---------- Tenant scoping ----------

# Higher number = more permissions
ROLE_RANK: dict[MemberRole, int] = {
    MemberRole.MEMBER: 1,
    MemberRole.ADMIN: 2,
    MemberRole.OWNER: 3,
}


def has_role_at_least(role: MemberRole, minimum: MemberRole) -> bool:
    return ROLE_RANK[role] >= ROLE_RANK[minimum]


@dataclass(frozen=True)
class OrgContext:
    """The organization this request is for + the current user's role in it."""

    organization: Organization
    role: MemberRole


async def get_current_org(
    current_user: CurrentUser,
    db: DbSession,
    organization_id: Annotated[uuid.UUID, Header(alias="X-Organization-Id")],
) -> OrgContext:
    membership = await organization_service.get_membership(db, current_user.id, organization_id)
    if membership is None:
        # Same answer for "org doesn't exist" and "not your org" → nothing to learn by guessing IDs
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You don't have access to this organization",
        )
    organization, role = membership
    return OrgContext(organization=organization, role=role)


CurrentOrg = Annotated[OrgContext, Depends(get_current_org)]


def require_role(minimum: MemberRole):
    """Dependency factory: `Depends(require_role(MemberRole.ADMIN))`."""

    async def checker(org: CurrentOrg) -> OrgContext:
        if not has_role_at_least(org.role, minimum):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"This action requires the {minimum} role or higher",
            )
        return org

    return checker


AdminOrg = Annotated[OrgContext, Depends(require_role(MemberRole.ADMIN))]
OwnerOrg = Annotated[OrgContext, Depends(require_role(MemberRole.OWNER))]
