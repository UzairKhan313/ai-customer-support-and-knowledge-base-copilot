from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from pwdlib import PasswordHash

from app.core.config import settings

# ---------- Passwords ----------

# Argon2id with secure default parameters
password_hash = PasswordHash.recommended()

# Used when a login email doesn't exist, so the response takes the same time
# as a real password check (prevents discovering registered emails by timing)
DUMMY_PASSWORD_HASH = password_hash.hash("dummy-password-for-timing-safety")


def hash_password(password: str) -> str:
    """Hash a plain password. Each call uses a new random salt."""
    return password_hash.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Check a plain password against a stored hash."""
    return password_hash.verify(plain_password, hashed_password)


# ---------- JWT access tokens ----------


def create_access_token(subject: str, expires_delta: timedelta | None = None) -> str:
    """Create a signed JWT. `subject` is the user's id."""
    now = datetime.now(UTC)
    expire = now + (expires_delta or timedelta(minutes=settings.jwt_access_token_expire_minutes))
    payload = {
        "sub": subject,  # who the token belongs to
        "type": "access",  # distinguishes from refresh tokens (M10)
        "iat": now,  # issued at
        "exp": expire,  # expiry: PyJWT rejects the token after this
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict[str, Any]:
    """Verify and decode a token. Raises jwt.InvalidTokenError if invalid or expired."""
    payload = jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
    if payload.get("type") != "access":
        raise jwt.InvalidTokenError("Not an access token")
    return payload
