from fastapi import APIRouter, status

from app.api.deps import CurrentUser
from app.core.database import DbSession
from app.models.membership import MemberRole
from app.schemas.organization import OrganizationCreate, OrganizationWithRole
from app.services import organization_service

router = APIRouter(tags=["organizations"])


@router.get("", response_model=list[OrganizationWithRole])
async def list_my_organizations(
    current_user: CurrentUser, db: DbSession
) -> list[OrganizationWithRole]:
    rows = await organization_service.list_user_organizations(db, current_user.id)
    return [
        OrganizationWithRole(
            id=org.id, name=org.name, slug=org.slug, created_at=org.created_at, role=role
        )
        for org, role in rows
    ]


@router.post("", response_model=OrganizationWithRole, status_code=status.HTTP_201_CREATED)
async def create_organization(
    data: OrganizationCreate, current_user: CurrentUser, db: DbSession
) -> OrganizationWithRole:
    org = await organization_service.create_organization(db, current_user.id, data.name)
    return OrganizationWithRole(
        id=org.id, name=org.name, slug=org.slug, created_at=org.created_at, role=MemberRole.OWNER
    )
