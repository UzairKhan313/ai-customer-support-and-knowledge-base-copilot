import uuid
from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Computed,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.mixins import UUIDPrimaryKeyMixin
from app.services.embeddings import EMBEDDING_DIMENSIONS


class DocumentChunk(UUIDPrimaryKeyMixin, Base):
    """One searchable piece of a document: its text, its vector and its keywords."""

    __tablename__ = "chunks"
    __table_args__ = (
        # A document can't have two chunks at the same position
        UniqueConstraint("document_id", "chunk_index"),
        # Vector search (meaning): HNSW graph index, cosine distance (<=> operator)
        Index(
            "ix_chunks_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_with={"m": 16, "ef_construction": 64},
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
        # Keyword search (exact words, product codes, names): GIN index on the tsvector
        Index("ix_chunks_search_vector", "search_vector", postgresql_using="gin"),
    )

    # Copied from the document so every search can filter by tenant without a join
    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )

    chunk_index: Mapped[int] = mapped_column(Integer)  # 0, 1, 2... order in the document
    content: Mapped[str] = mapped_column(Text)
    page_number: Mapped[int | None] = mapped_column(Integer)  # for citations
    heading: Mapped[str | None] = mapped_column(String(500))
    token_count: Mapped[int] = mapped_column(Integer)  # approx (chars ÷ 4), for prompt budgets

    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIMENSIONS))

    # Filled by PostgreSQL itself on every insert/update — never set from Python
    search_vector: Mapped[str] = mapped_column(
        TSVECTOR,
        Computed(
            "to_tsvector('english', coalesce(heading, '') || ' ' || content)",
            persisted=True,
        ),
    )

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    def __repr__(self) -> str:
        return f"<DocumentChunk {self.document_id} #{self.chunk_index}>"
