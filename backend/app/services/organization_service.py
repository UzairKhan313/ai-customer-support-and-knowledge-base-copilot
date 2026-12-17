import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.membership import MemberRole, Membership
from app.models.organization import Organization
from app.services.assistant_service import add_default_assistant
from app.utils.slug import unique_slug


async def add_organization(db: AsyncSession, owner_id: uuid.UUID, name: str) -> Organization:
    """
    Create an organization with `owner_id` as OWNER.
    Does NOT commit: the caller decides when the transaction ends,
    so signup can create user + org + membership atomically.
    """
    organization = Organization(name=name, slug=unique_slug(name))
    db.add(organization)
    await db.flush()  # send the INSERT now so organization.id exists

    db.add(Membership(user_id=owner_id, organization_id=organization.id, role=MemberRole.OWNER))
    await add_default_assistant(db, organization.id)  # chat works right away (M43)
    return organization


async def create_organization(db: AsyncSession, owner_id: uuid.UUID, name: str) -> Organization:
    """Create an organization and commit (used by POST /orgs)."""
    organization = await add_organization(db, owner_id, name)
    await db.commit()
    await db.refresh(organization)
    return organization


async def list_user_organizations(
    db: AsyncSession, user_id: uuid.UUID
) -> list[tuple[Organization, MemberRole]]:
    """All organizations the user belongs to, with their role in each."""
    result = await db.execute(
        select(Organization, Membership.role)
        .join(Membership, Membership.organization_id == Organization.id)
        .where(Membership.user_id == user_id)
        .order_by(Organization.created_at)
    )
    return [(organization, role) for organization, role in result.all()]


async def get_membership(
    db: AsyncSession, user_id: uuid.UUID, organization_id: uuid.UUID
) -> tuple[Organization, MemberRole] | None:
    """The organization + the user's role in it, or None if the user isn't a member."""
    result = await db.execute(
        select(Organization, Membership.role)
        .join(Membership, Membership.organization_id == Organization.id)
        .where(Membership.user_id == user_id, Organization.id == organization_id)
    )
    row = result.one_or_none()
    return (row[0], row[1]) if row else None


async def rename_organization(
    db: AsyncSession, organization: Organization, name: str
) -> Organization:
    organization.name = name
    await db.commit()
    await db.refresh(organization)
    return organization
