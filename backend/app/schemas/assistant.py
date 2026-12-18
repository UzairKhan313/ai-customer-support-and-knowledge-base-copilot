import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
)

from app.models.assistant import AssistantAvatar, AssistantTone
from app.utils.domains import normalize_domain

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
WelcomeMessage = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)
]
Instructions = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]
# "#RRGGBB" → stored lowercase, so "#0D9488" and "#0d9488" are the same colour
ThemeColor = Annotated[
    str,
    StringConstraints(strip_whitespace=True, pattern=r"^#[0-9a-fA-F]{6}$"),
    AfterValidator(str.lower),
]


class AssistantCreate(BaseModel):
    name: Name
    tone: AssistantTone = AssistantTone.FRIENDLY
    instructions: Instructions = ""
    welcome_message: WelcomeMessage
    theme_color: ThemeColor = "#0d9488"
    avatar: AssistantAvatar = AssistantAvatar.SPARKLES
    is_default: bool = False


class AssistantUpdate(BaseModel):
    """Every field optional: send only what changes (PATCH)."""

    name: Name | None = None
    tone: AssistantTone | None = None
    instructions: Instructions | None = None
    welcome_message: WelcomeMessage | None = None
    theme_color: ThemeColor | None = None
    avatar: AssistantAvatar | None = None
    # Only True: to stop being the default, make ANOTHER assistant the default
    is_default: Literal[True] | None = None


class AssistantPreviewRequest(BaseModel):
    """M44: try a question with UNSAVED settings (the editor's live preview)."""

    question: str = Field(min_length=1, max_length=2000)
    name: Name
    tone: AssistantTone = AssistantTone.FRIENDLY
    instructions: Instructions = ""


class AssistantRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    tone: AssistantTone
    instructions: str
    welcome_message: str
    theme_color: str = Field(examples=["#0d9488"])
    avatar: AssistantAvatar
    is_default: bool
    created_at: datetime
    updated_at: datetime


# ---------- website access (M45) ----------


class ApiKeyRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    public_key: str
    allowed_domains: list[str]
    updated_at: datetime


class AllowedDomainsUpdate(BaseModel):
    allowed_domains: list[str] = Field(max_length=20)

    @field_validator("allowed_domains")
    @classmethod
    def normalize(cls, domains: list[str]) -> list[str]:
        # "https://Shop.com/help" → "shop.com"; duplicates removed, order kept
        return list(dict.fromkeys(normalize_domain(domain) for domain in domains))
