import uuid
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Any

from sqlalchemy import BigInteger, DateTime, ForeignKey, Index, Integer, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin
from app.models.types import str_enum

# An update that takes longer than this was lost (the worker was stopped, or gave up)
UPDATE_TIMEOUT = timedelta(hours=1)


class DocumentSourceType(StrEnum):
    PDF = "pdf"
    DOCX = "docx"
    TXT = "txt"
    URL = "url"  # web pages (M24)


class DocumentStatus(StrEnum):
    PENDING = "pending"  # stored, waiting to be processed
    PROCESSING = "processing"  # being parsed/chunked/embedded (M29)
    READY = "ready"  # searchable
    FAILED = "failed"  # see `error`
    DUPLICATE = "duplicate"  # same content as another document in this org (M26)


class Document(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "documents"
    __table_args__ = (
        # At most ONE active document per content per organization (the DB guarantees it,
        # even if two workers process identical uploads at the same moment)
        Index(
            "uq_documents_org_content_hash_active",
            "organization_id",
            "content_hash",
            unique=True,
            postgresql_where=text(
                "content_hash IS NOT NULL AND status NOT IN ('failed', 'duplicate')"
            ),
        ),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    uploaded_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )

    title: Mapped[str] = mapped_column(String(500))
    source_type: Mapped[DocumentSourceType] = mapped_column(str_enum(DocumentSourceType))
    status: Mapped[DocumentStatus] = mapped_column(
        str_enum(DocumentStatus), default=DocumentStatus.PENDING, index=True
    )

    # Files (pdf/docx/txt)
    filename: Mapped[str | None] = mapped_column(String(255))  # original name, for display
    storage_key: Mapped[str | None] = mapped_column(String(1024))  # where the bytes live (M19)
    content_type: Mapped[str | None] = mapped_column(String(100))
    size_bytes: Mapped[int | None] = mapped_column(BigInteger)

    # Web pages (M24)
    source_url: Mapped[str | None] = mapped_column(String(2048))

    # Filled in later modules
    content_hash: Mapped[str | None] = mapped_column(String(64), index=True)  # M26 duplicates
    # Set when status=duplicate: the document this one duplicates (NULL if that one is deleted)
    duplicate_of_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("documents.id", ondelete="SET NULL")
    )
    error: Mapped[str | None] = mapped_column(Text)  # why processing failed (M29)
    chunk_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")

    # Updates of a READY document (M62): a replaced file or a re-checked web page. The old
    # chunks stay searchable (status stays "ready") until the new ones take their place.
    # update_started_at also identifies the update: a newer one gets a newer value.
    update_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    update_error: Mapped[str | None] = mapped_column(Text)  # why the last update failed
    # The replacement file while it waits: storage_key, filename, content_type, ...
    pending_file: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # pages
    content_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    @property
    def is_updating(self) -> bool:
        started = self.update_started_at
        return started is not None and datetime.now(UTC) - started < UPDATE_TIMEOUT

    def __repr__(self) -> str:
        return f"<Document {self.title!r} {self.status}>"
