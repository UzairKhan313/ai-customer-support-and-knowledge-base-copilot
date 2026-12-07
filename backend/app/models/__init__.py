# Import every model here so Alembic (and Base.metadata) can see it.
from app.models.user import User

__all__ = ["User"]
