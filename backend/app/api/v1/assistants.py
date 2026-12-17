import uuid

from fastapi import APIRouter, HTTPException, Response, status

from app.api.deps import AdminOrg, CurrentOrg
from app.core.database import DbSession
from app.models.assistant import Assistant
from app.schemas.assistant import AssistantCreate, AssistantRead, AssistantUpdate
from app.services import assistant_service
from app.services.assistant_service import DefaultAssistantError

router = APIRouter(tags=["assistants"])


async def _get_or_404(
    db: DbSession, organization_id: uuid.UUID, assistant_id: uuid.UUID
) -> Assistant:
    assistant = await assistant_service.get_assistant(db, organization_id, assistant_id)
    if assistant is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Assistant not found")
    return assistant


@router.get("", response_model=list[AssistantRead])
async def list_assistants(org: CurrentOrg, db: DbSession) -> list[Assistant]:
    """Every member can see (and chat with) the assistants; the default comes first."""
    return await assistant_service.list_assistants(db, org.organization.id)


@router.post("", response_model=AssistantRead, status_code=status.HTTP_201_CREATED)
async def create_assistant(data: AssistantCreate, org: AdminOrg, db: DbSession) -> Assistant:
    return await assistant_service.create_assistant(db, org.organization.id, data)


@router.get("/{assistant_id}", response_model=AssistantRead)
async def get_assistant(assistant_id: uuid.UUID, org: CurrentOrg, db: DbSession) -> Assistant:
    return await _get_or_404(db, org.organization.id, assistant_id)


@router.patch("/{assistant_id}", response_model=AssistantRead)
async def update_assistant(
    assistant_id: uuid.UUID, data: AssistantUpdate, org: AdminOrg, db: DbSession
) -> Assistant:
    assistant = await _get_or_404(db, org.organization.id, assistant_id)
    return await assistant_service.update_assistant(db, assistant, data)


@router.delete("/{assistant_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_assistant(assistant_id: uuid.UUID, org: AdminOrg, db: DbSession) -> Response:
    assistant = await _get_or_404(db, org.organization.id, assistant_id)
    try:
        await assistant_service.delete_assistant(db, assistant)
    except DefaultAssistantError:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail="This is the default assistant. Make another assistant the default first.",
        ) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)
