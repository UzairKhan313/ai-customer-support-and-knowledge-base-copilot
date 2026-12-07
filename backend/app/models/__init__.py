# Import every model here so Alembic (and Base.metadata) can see it.
from app.models.refresh_token import RefreshToken
from app.models.user import User

__all__ = ["RefreshToken", "User"]
