from datetime import timedelta

import jwt
import pytest

from app.core.config import settings
from app.core.security import create_access_token, decode_access_token
from app.schemas.auth import LoginRequest


def test_token_roundtrip():
    token = create_access_token("user-123")
    payload = decode_access_token(token)
    assert payload["sub"] == "user-123"
    assert payload["type"] == "access"


def test_expired_token_is_rejected():
    token = create_access_token("user-123", expires_delta=timedelta(seconds=-1))
    with pytest.raises(jwt.ExpiredSignatureError):
        decode_access_token(token)


def test_token_signed_with_wrong_secret_is_rejected():
    attacker_secret = "attacker-secret-that-is-long-enough-for-hs256"  # ≥ 32 bytes, no warning
    forged = jwt.encode(
        {"sub": "user-123", "type": "access"}, attacker_secret, algorithm=settings.jwt_algorithm
    )
    with pytest.raises(jwt.InvalidSignatureError):
        decode_access_token(forged)


def test_login_email_is_lowercased():
    data = LoginRequest(email="Uzair@Example.COM", password="x")
    assert data.email == "uzair@example.com"
