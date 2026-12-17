import uuid
from enum import StrEnum

from sqlalchemy import Boolean, ForeignKey, Index, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin
from app.models.types import str_enum


class AssistantTone(StrEnum):
    """How answers sound. Each tone is one line in the system prompt (rag/prompts.py)."""

    FRIENDLY = "friendly"
    PROFESSIONAL = "professional"
    CONCISE = "concise"
    FORMAL = "formal"


class AssistantAvatar(StrEnum):
    """Preset icons (no image uploads to store or moderate); the frontend maps each one."""

    SPARKLES = "sparkles"
    BOT = "bot"
    HEADSET = "headset"
    MESSAGE = "message"
    SMILE = "smile"
    ZAP = "zap"


class Assistant(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """
    M43: a configurable support assistant. An organization can have several (e.g. "Sales"
    on the homepage, "Support" in the help center); exactly one is the DEFAULT, used by
    the dashboard chat and whenever no assistant is chosen. The website widget (M45-M48)
    takes its name, welcome message, colour and avatar from here.
    """

    __tablename__ = "assistants"
    __table_args__ = (
        # At most ONE default per organization, enforced by the database itself
        Index(
            "uq_assistants_one_default_per_org",
            "organization_id",
            unique=True,
            postgresql_where=text("is_default"),
        ),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(80))
    tone: Mapped[AssistantTone] = mapped_column(
        str_enum(AssistantTone), default=AssistantTone.FRIENDLY
    )
    # The company's own rules, ADDED to ours (never replacing them): see rag/prompts.py
    instructions: Mapped[str] = mapped_column(Text, default="", server_default="")
    welcome_message: Mapped[str] = mapped_column(String(300))
    theme_color: Mapped[str] = mapped_column(String(7), default="#0d9488")  # "#rrggbb"
    avatar: Mapped[AssistantAvatar] = mapped_column(
        str_enum(AssistantAvatar), default=AssistantAvatar.SPARKLES
    )
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")

    def __repr__(self) -> str:
        return f"<Assistant {self.name!r}>"
