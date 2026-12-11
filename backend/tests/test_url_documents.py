import pytest

from app.services import url_safety

DOCS = "/api/v1/documents"


@pytest.fixture(autouse=True)
def public_dns(monkeypatch):
    async def fake_resolve(host):
        return ["93.184.216.34"]

    monkeypatch.setattr(url_safety, "resolve_host", fake_resolve)


def _with_first_org(client, headers):
    org_id = client.get("/api/v1/orgs", headers=headers).json()[0]["id"]
    return {**headers, "X-Organization-Id": org_id}


def test_add_url_creates_pending_document(client, auth_headers):
    alice = _with_first_org(client, auth_headers("alice@test.com"))

    response = client.post(
        f"{DOCS}/url", headers=alice, json={"url": "https://techstore.example/help/faq/"}
    )

    assert response.status_code == 201
    doc = response.json()
    assert doc["source_type"] == "url"
    assert doc["status"] == "pending"
    assert doc["source_url"] == "https://techstore.example/help/faq/"
    assert doc["title"] == "techstore.example/help/faq"
    assert doc["filename"] is None
    assert [d["id"] for d in client.get(DOCS, headers=alice).json()] == [doc["id"]]


def test_add_url_with_custom_title(client, auth_headers):
    alice = _with_first_org(client, auth_headers("alice@test.com"))
    response = client.post(
        f"{DOCS}/url", headers=alice, json={"url": "https://techstore.example/", "title": "Home"}
    )
    assert response.json()["title"] == "Home"


def test_private_url_is_rejected(client, auth_headers):
    alice = _with_first_org(client, auth_headers("alice@test.com"))

    response = client.post(
        f"{DOCS}/url", headers=alice, json={"url": "http://169.254.169.254/latest/meta-data/"}
    )

    assert response.status_code == 400
    assert "private" in response.json()["detail"]
    assert client.get(DOCS, headers=alice).json() == []
