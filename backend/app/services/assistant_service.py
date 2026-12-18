"""M43: an organization's assistants."""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.assistant import Assistant
from app.models.conversation import Conversation
from app.rag.prompts import Persona
from app.schemas.assistant import AssistantCreate, AssistantUpdate
from app.services.api_key_service import add_api_key

DEFAULT_NAME = "Copilot"
DEFAULT_WELCOME = "Hi! Ask me anything about our products and policies."


class DefaultAssistantError(Exception):
    """The default assistant can't be deleted: make another one the default first."""


async def add_default_assistant(db: AsyncSession, organization_id: uuid.UUID) -> Assistant:
    """Every organization starts with one assistant, so chat works with zero setup."""
    assistant = Assistant(
        organization_id=organization_id,
        name=DEFAULT_NAME,
        welcome_message=DEFAULT_WELCOME,
        is_default=True,
    )
    db.add(assistant)
    await db.flush()
    await add_api_key(db, assistant)  # its widget key (M45)
    return assistant


async def list_assistants(db: AsyncSession, organization_id: uuid.UUID) -> list[Assistant]:
    result = await db.execute(
        select(Assistant)
        .where(Assistant.organization_id == organization_id)
        .order_by(Assistant.is_default.desc(), Assistant.name, Assistant.created_at)
    )
    return list(result.scalars().all())


async def get_assistant(
    db: AsyncSession, organization_id: uuid.UUID, assistant_id: uuid.UUID
) -> Assistant | None:
    # Scoped by organization: another org's assistant looks like it doesn't exist
    result = await db.execute(
        select(Assistant).where(
            Assistant.id == assistant_id, Assistant.organization_id == organization_id
        )
    )
    return result.scalar_one_or_none()


async def get_default_assistant(db: AsyncSession, organization_id: uuid.UUID) -> Assistant:
    """The organization's default assistant (created on the spot if it somehow has none)."""
    result = await db.execute(
        select(Assistant).where(
            Assistant.organization_id == organization_id, Assistant.is_default.is_(True)
        )
    )
    return result.scalar_one_or_none() or await add_default_assistant(db, organization_id)


async def _make_default(db: AsyncSession, assistant: Assistant) -> None:
    current = await get_default_assistant(db, assistant.organization_id)
    if current.id != assistant.id:
        current.is_default = False
        await db.flush()  # first: the database allows only one default at a time
        assistant.is_default = True


async def create_assistant(
    db: AsyncSession, organization_id: uuid.UUID, data: AssistantCreate
) -> Assistant:
    assistant = Assistant(
        organization_id=organization_id, **data.model_dump(exclude={"is_default"})
    )
    db.add(assistant)
    await db.flush()
    await add_api_key(db, assistant)  # its widget key (M45)
    if data.is_default:
        await _make_default(db, assistant)
    await db.commit()
    await db.refresh(assistant)
    return assistant


async def update_assistant(
    db: AsyncSession, assistant: Assistant, data: AssistantUpdate
) -> Assistant:
    changes = data.model_dump(exclude_unset=True)  # only the fields that were sent
    if changes.pop("is_default", None):
        await _make_default(db, assistant)
    for field, value in changes.items():
        setattr(assistant, field, value)
    await db.commit()
    await db.refresh(assistant)
    return assistant


async def delete_assistant(db: AsyncSession, assistant: Assistant) -> None:
    if assistant.is_default:
        raise DefaultAssistantError
    # Its conversations keep their messages; assistant_id becomes NULL (default takes over)
    await db.delete(assistant)
    await db.commit()


async def assistant_for_chat(
    db: AsyncSession,
    organization_id: uuid.UUID,
    *,
    conversation: Conversation | None = None,
    requested_id: uuid.UUID | None = None,
) -> Assistant | None:
    """
    Who answers:
    - an existing conversation → its own assistant (the default if that one was deleted)
    - a new conversation → the requested assistant, or the default if none was requested
    None only when the requested assistant isn't one of this organization's (→ 404).
    """
    if conversation is not None:
        if conversation.assistant_id is not None:
            assistant = await get_assistant(db, organization_id, conversation.assistant_id)
            if assistant is not None:
                return assistant
        return await get_default_assistant(db, organization_id)
    if requested_id is not None:
        return await get_assistant(db, organization_id, requested_id)
    return await get_default_assistant(db, organization_id)


def persona(assistant: Assistant) -> Persona:
    """What the answer prompt needs from an assistant."""
    return Persona(name=assistant.name, tone=assistant.tone, instructions=assistant.instructions)
