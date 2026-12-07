from sqlalchemy import String, true
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)

    # Nullable: users who sign up with Google (M14) have no password
    hashed_password: Mapped[str | None] = mapped_column(String(255))

    full_name: Mapped[str | None] = mapped_column(String(255))

    # Set when the user links a Google account (M14)
    google_id: Mapped[str | None] = mapped_column(String(255), unique=True)

    is_active: Mapped[bool] = mapped_column(default=True, server_default=true())

    def __repr__(self) -> str:
        return f"<User {self.email}>"
