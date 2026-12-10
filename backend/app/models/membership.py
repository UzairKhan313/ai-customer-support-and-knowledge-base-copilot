import uuid
from enum import StrEnum

from sqlalchemy import Enum, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class MemberRole(StrEnum):
    OWNER = "owner"  # full control, incl. deleting the org
    ADMIN = "admin"  # manage members, assistants, settings
    MEMBER = "member"  # manage documents, view analytics


def role_type() -> Enum:
    """MemberRole stored as VARCHAR(20) with the lowercase value ("owner"), not a Postgres ENUM."""
    return Enum(
        MemberRole,
        native_enum=False,
        length=20,
        values_callable=lambda enum: [member.value for member in enum],
    )


class Membership(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "memberships"
    __table_args__ = (
        # A user can join each organization only once
        UniqueConstraint("user_id", "organization_id", name="uq_memberships_user_org"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    role: Mapped[MemberRole] = mapped_column(role_type())
