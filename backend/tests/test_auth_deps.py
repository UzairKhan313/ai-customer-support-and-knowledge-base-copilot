from datetime import timedelta

from fastapi.testclient import TestClient

from app.core.security import create_access_token
from app.main import app

client = TestClient(app)
ME_URL = "/api/v1/auth/me"


def test_me_without_token_returns_401():
    response = client.get(ME_URL)
    assert response.status_code == 401
    assert response.json()["detail"] == "Not authenticated"
    assert response.headers["www-authenticate"] == "Bearer"


def test_me_with_garbage_token_returns_401():
    response = client.get(ME_URL, headers={"Authorization": "Bearer not-a-real-token"})
    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid token"


def test_me_with_expired_token_returns_401_token_expired():
    token = create_access_token(
        "00000000-0000-0000-0000-000000000000", expires_delta=timedelta(seconds=-1)
    )
    response = client.get(ME_URL, headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401
    assert response.json()["detail"] == "Token expired"


def test_me_with_non_uuid_subject_returns_401():
    token = create_access_token("not-a-uuid")
    response = client.get(ME_URL, headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid token"
