import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr

from app.models.membership import MemberRole
from app.schemas.common import NormalizedEmail

# Roles you can give someone: there is exactly one owner, so "owner" isn't allowed here
AssignableRole = Literal["admin", "member"]


class MemberRead(BaseModel):
    user_id: uuid.UUID
    email: EmailStr
    full_name: str | None
    role: MemberRole
    joined_at: datetime


class MemberRoleUpdate(BaseModel):
    role: AssignableRole


class InvitationCreate(BaseModel):
    email: NormalizedEmail
    role: AssignableRole = "member"


class InvitationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    role: MemberRole
    expires_at: datetime
    created_at: datetime


class InvitationCreated(InvitationRead):
    """Returned once, right after creating:
    the link can't be shown again (only its hash is stored)."""

    invite_url: str
