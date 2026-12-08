import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.models.membership import MemberRole


class OrganizationCreate(BaseModel):
    # Strip spaces FIRST, then check length → "   " is rejected
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]


class OrganizationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    created_at: datetime


class OrganizationWithRole(OrganizationRead):
    """An organization + the current user's role in it."""

    role: MemberRole
