import uuid

from sqlalchemy import ForeignKey, String
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.assistant import Assistant
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class ApiKey(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """
    M45: how a website's chat widget identifies the assistant it talks to.

    The key is PUBLIC by design: it sits in the page's HTML for anyone to read. What keeps
    other websites from using it is `allowed_domains` (checked on every request), and the
    rate limits on the public chat (M46). One key per assistant; "regenerate" replaces it.
    """

    __tablename__ = "api_keys"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    assistant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("assistants.id", ondelete="CASCADE"), unique=True
    )
    public_key: Mapped[str] = mapped_column(String(64), unique=True)
    # Hostnames like "techstore.com" or "*.techstore.com"; empty = no website allowed yet
    allowed_domains: Mapped[list[str]] = mapped_column(
        ARRAY(String(253)), default=list, server_default="{}"
    )

    assistant: Mapped[Assistant] = relationship(lazy="raise")  # load it explicitly

    def __repr__(self) -> str:
        return f"<ApiKey {self.public_key[:10]}…>"
