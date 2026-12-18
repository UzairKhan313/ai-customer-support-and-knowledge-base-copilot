import logging
import uuid

from fastapi import APIRouter, HTTPException, Response, status

from app.api.deps import AdminOrg, CurrentOrg
from app.core.database import DbSession
from app.models.api_key import ApiKey
from app.models.assistant import Assistant
from app.rag.answer import AnswerResult, answer_question
from app.rag.prompts import Persona
from app.schemas.assistant import (
    AllowedDomainsUpdate,
    ApiKeyRead,
    AssistantCreate,
    AssistantPreviewRequest,
    AssistantRead,
    AssistantUpdate,
)
from app.schemas.chat import AskResponse
from app.services import api_key_service, assistant_service
from app.services.assistant_service import DefaultAssistantError
from app.services.llm import LLMError

logger = logging.getLogger(__name__)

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


@router.post("/preview", response_model=AskResponse)
async def preview_answer(
    data: AssistantPreviewRequest, org: AdminOrg, db: DbSession
) -> AnswerResult:
    """
    Answer one question as an assistant with these (maybe unsaved) settings, so admins can
    try a tone or instructions before saving (M44 live preview). Nothing is saved or logged.
    """
    persona = Persona(name=data.name, tone=data.tone, instructions=data.instructions)
    try:
        return await answer_question(
            db, org.organization.id, data.question.strip(), persona=persona
        )
    except LLMError:
        logger.exception("No LLM provider could answer the preview")
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The assistant is unavailable right now, please try again in a minute",
        ) from None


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


# ---------- website access (M45) ----------


@router.get("/{assistant_id}/api-key", response_model=ApiKeyRead)
async def get_api_key(assistant_id: uuid.UUID, org: CurrentOrg, db: DbSession) -> ApiKey:
    """The public key for the website snippet, and the websites allowed to use it."""
    assistant = await _get_or_404(db, org.organization.id, assistant_id)
    api_key = await api_key_service.get_for_assistant(db, assistant)
    await db.commit()  # in case it was just created (assistants made before M45)
    return api_key


@router.post("/{assistant_id}/api-key/regenerate", response_model=ApiKeyRead)
async def regenerate_api_key(assistant_id: uuid.UUID, org: AdminOrg, db: DbSession) -> ApiKey:
    """New key: the old one stops working at once, so websites need the new snippet."""
    assistant = await _get_or_404(db, org.organization.id, assistant_id)
    api_key = await api_key_service.get_for_assistant(db, assistant)
    return await api_key_service.regenerate(db, api_key)


@router.put("/{assistant_id}/api-key/allowed-domains", response_model=ApiKeyRead)
async def set_allowed_domains(
    assistant_id: uuid.UUID, data: AllowedDomainsUpdate, org: AdminOrg, db: DbSession
) -> ApiKey:
    """Replace the list of websites that may show this assistant's widget."""
    assistant = await _get_or_404(db, org.organization.id, assistant_id)
    api_key = await api_key_service.get_for_assistant(db, assistant)
    return await api_key_service.set_allowed_domains(db, api_key, data.allowed_domains)
