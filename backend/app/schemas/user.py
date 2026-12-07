import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.schemas.common import NormalizedEmail


class UserCreate(BaseModel):
    """What the client sends to sign up."""

    email: NormalizedEmail
    password: str = Field(min_length=8, max_length=128)
    full_name: str | None = Field(default=None, max_length=255)


class UserRead(BaseModel):
    """What the API returns. Never includes the password hash."""

    model_config = ConfigDict(from_attributes=True)  # build from a SQLAlchemy User object

    id: uuid.UUID
    email: EmailStr
    full_name: str | None
    is_active: bool
    created_at: datetime
