import secrets
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.invitation import Invitation
from app.models.membership import MemberRole, Membership
from app.models.organization import Organization
from app.models.user import User
from app.services.token_service import hash_token

# ---------- Errors (the route turns each kind into an HTTP status) ----------


class TeamError(Exception):
    """Base class. str(error) is a message safe to show to the user."""


class NotFoundError(TeamError):
    pass


class ConflictError(TeamError):
    pass


class ForbiddenActionError(TeamError):
    pass


# ---------- Members ----------


async def list_members(
    db: AsyncSession, organization_id: uuid.UUID
) -> list[tuple[User, Membership]]:
    result = await db.execute(
        select(User, Membership)
        .join(Membership, Membership.user_id == User.id)
        .where(Membership.organization_id == organization_id)
        .order_by(Membership.created_at)
    )
    return [(user, membership) for user, membership in result.all()]


async def _get_member(
    db: AsyncSession, organization_id: uuid.UUID, user_id: uuid.UUID
) -> tuple[User, Membership]:
    result = await db.execute(
        select(User, Membership)
        .join(Membership, Membership.user_id == User.id)
        .where(Membership.organization_id == organization_id, Membership.user_id == user_id)
    )
    row = result.one_or_none()
    if row is None:
        raise NotFoundError("Member not found")
    return row[0], row[1]


async def change_member_role(
    db: AsyncSession,
    organization_id: uuid.UUID,
    actor_id: uuid.UUID,
    user_id: uuid.UUID,
    role: MemberRole,
) -> tuple[User, Membership]:
    if user_id == actor_id:
        raise ForbiddenActionError("You can't change your own role")
    user, membership = await _get_member(db, organization_id, user_id)
    if membership.role == MemberRole.OWNER:
        raise ForbiddenActionError("The owner's role can't be changed")

    membership.role = role
    await db.commit()
    return user, membership


async def remove_member(
    db: AsyncSession, organization_id: uuid.UUID, actor_id: uuid.UUID, user_id: uuid.UUID
) -> None:
    _, membership = await _get_member(db, organization_id, user_id)
    if membership.role == MemberRole.OWNER:
        raise ForbiddenActionError("The owner can't be removed")
    if user_id == actor_id:
        raise ForbiddenActionError("You can't remove yourself")

    await db.delete(membership)
    await db.commit()


# ---------- Invitations ----------


async def create_invitation(
    db: AsyncSession,
    organization_id: uuid.UUID,
    inviter_id: uuid.UUID,
    email: str,
    role: MemberRole,
) -> tuple[Invitation, str]:
    """Create an invitation. Returns it + the RAW token (to build the link once)."""
    already_member = await db.execute(
        select(Membership.id)
        .join(User, User.id == Membership.user_id)
        .where(Membership.organization_id == organization_id, User.email == email)
    )
    if already_member.first() is not None:
        raise ConflictError("This person is already a member of the organization")

    raw_token = secrets.token_urlsafe(32)
    invitation = Invitation(
        organization_id=organization_id,
        email=email,
        role=role,
        token_hash=hash_token(raw_token),
        invited_by_id=inviter_id,
        expires_at=datetime.now(UTC) + timedelta(days=settings.invitation_expire_days),
    )
    db.add(invitation)
    await db.commit()
    await db.refresh(invitation)
    return invitation, raw_token


async def list_pending_invitations(
    db: AsyncSession, organization_id: uuid.UUID
) -> list[Invitation]:
    result = await db.execute(
        select(Invitation)
        .where(
            Invitation.organization_id == organization_id,
            Invitation.accepted_at.is_(None),
            Invitation.expires_at > datetime.now(UTC),
        )
        .order_by(Invitation.created_at.desc())
    )
    return list(result.scalars().all())


async def revoke_invitation(
    db: AsyncSession, organization_id: uuid.UUID, invitation_id: uuid.UUID
) -> None:
    # Filter by organization_id too: an admin of org A must not delete org B's invites
    result = await db.execute(
        select(Invitation).where(
            Invitation.id == invitation_id,
            Invitation.organization_id == organization_id,
            Invitation.accepted_at.is_(None),
        )
    )
    invitation = result.scalar_one_or_none()
    if invitation is None:
        raise NotFoundError("Invitation not found")
    await db.delete(invitation)
    await db.commit()


async def accept_invitation(
    db: AsyncSession, user: User, raw_token: str
) -> tuple[Organization, MemberRole]:
    now = datetime.now(UTC)
    result = await db.execute(
        select(Invitation).where(
            Invitation.token_hash == hash_token(raw_token),
            Invitation.accepted_at.is_(None),
            Invitation.expires_at > now,
        )
    )
    invitation = result.scalar_one_or_none()
    if invitation is None:
        raise NotFoundError("This invitation is invalid, already used, or expired")
    if invitation.email != user.email:
        raise ForbiddenActionError("This invitation was sent to a different email address")

    existing = await db.execute(
        select(Membership.id).where(
            Membership.organization_id == invitation.organization_id,
            Membership.user_id == user.id,
        )
    )
    if existing.first() is not None:
        raise ConflictError("You're already a member of this organization")

    # Join + mark used in ONE transaction
    db.add(
        Membership(
            user_id=user.id, organization_id=invitation.organization_id, role=invitation.role
        )
    )
    invitation.accepted_at = now
    await db.commit()

    organization = await db.get(Organization, invitation.organization_id)
    assert organization is not None  # FK guarantees it exists
    return organization, invitation.role
