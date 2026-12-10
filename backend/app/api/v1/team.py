import uuid

from fastapi import APIRouter, HTTPException, status

from app.api.deps import AdminOrg, CurrentOrg, CurrentUser
from app.core.config import settings
from app.core.database import DbSession
from app.models.membership import MemberRole
from app.schemas.organization import OrganizationWithRole
from app.schemas.team import (
    InvitationCreate,
    InvitationCreated,
    InvitationRead,
    MemberRead,
    MemberRoleUpdate,
)
from app.services import team_service
from app.services.team_service import (
    ConflictError,
    ForbiddenActionError,
    NotFoundError,
    TeamError,
)

# Mounted at /orgs/current → all routes are scoped by the X-Organization-Id header
router = APIRouter(tags=["team"])
# Mounted at /invitations → only needs a logged-in user (the invitee isn't a member yet)
accept_router = APIRouter(tags=["team"])

_STATUS_BY_ERROR: dict[type[TeamError], int] = {
    NotFoundError: status.HTTP_404_NOT_FOUND,
    ConflictError: status.HTTP_409_CONFLICT,
    ForbiddenActionError: status.HTTP_403_FORBIDDEN,
}


def _http_error(error: TeamError) -> HTTPException:
    return HTTPException(status_code=_STATUS_BY_ERROR[type(error)], detail=str(error))


def _member_read(user, membership) -> MemberRead:
    return MemberRead(
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=membership.role,
        joined_at=membership.created_at,
    )


# ---------- Members ----------


@router.get("/members", response_model=list[MemberRead])
async def list_members(org: CurrentOrg, db: DbSession) -> list[MemberRead]:
    rows = await team_service.list_members(db, org.organization.id)
    return [_member_read(user, membership) for user, membership in rows]


@router.patch("/members/{user_id}", response_model=MemberRead)
async def change_member_role(
    user_id: uuid.UUID,
    data: MemberRoleUpdate,
    org: AdminOrg,
    current_user: CurrentUser,
    db: DbSession,
) -> MemberRead:
    try:
        user, membership = await team_service.change_member_role(
            db, org.organization.id, current_user.id, user_id, MemberRole(data.role)
        )
    except TeamError as error:
        raise _http_error(error) from None
    return _member_read(user, membership)


@router.delete("/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_member(
    user_id: uuid.UUID, org: AdminOrg, current_user: CurrentUser, db: DbSession
) -> None:
    try:
        await team_service.remove_member(db, org.organization.id, current_user.id, user_id)
    except TeamError as error:
        raise _http_error(error) from None


# ---------- Invitations ----------


@router.post("/invitations", response_model=InvitationCreated, status_code=status.HTTP_201_CREATED)
async def create_invitation(
    data: InvitationCreate, org: AdminOrg, current_user: CurrentUser, db: DbSession
) -> InvitationCreated:
    try:
        invitation, raw_token = await team_service.create_invitation(
            db, org.organization.id, current_user.id, data.email, MemberRole(data.role)
        )
    except TeamError as error:
        raise _http_error(error) from None

    return InvitationCreated(
        **InvitationRead.model_validate(invitation).model_dump(),
        invite_url=f"{settings.frontend_url}/invite/{raw_token}",
    )


@router.get("/invitations", response_model=list[InvitationRead])
async def list_invitations(org: AdminOrg, db: DbSession) -> list[InvitationRead]:
    invitations = await team_service.list_pending_invitations(db, org.organization.id)
    return [InvitationRead.model_validate(invitation) for invitation in invitations]


@router.delete("/invitations/{invitation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_invitation(invitation_id: uuid.UUID, org: AdminOrg, db: DbSession) -> None:
    try:
        await team_service.revoke_invitation(db, org.organization.id, invitation_id)
    except TeamError as error:
        raise _http_error(error) from None


# ---------- Accept (invitee) ----------


@accept_router.post("/{token}/accept", response_model=OrganizationWithRole)
async def accept_invitation(
    token: str, current_user: CurrentUser, db: DbSession
) -> OrganizationWithRole:
    try:
        organization, role = await team_service.accept_invitation(db, current_user, token)
    except TeamError as error:
        raise _http_error(error) from None
    return OrganizationWithRole(
        id=organization.id,
        name=organization.name,
        slug=organization.slug,
        created_at=organization.created_at,
        role=role,
    )
