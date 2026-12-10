import uuid

from app.api.deps import has_role_at_least
from app.models.membership import MemberRole

ORGS = "/api/v1/orgs"


def _first_org_id(client, headers) -> str:
    return client.get(ORGS, headers=headers).json()[0]["id"]


def test_role_hierarchy():
    assert has_role_at_least(MemberRole.OWNER, MemberRole.ADMIN)
    assert has_role_at_least(MemberRole.ADMIN, MemberRole.ADMIN)
    assert not has_role_at_least(MemberRole.MEMBER, MemberRole.ADMIN)


def test_member_can_read_own_org(client, auth_headers):
    alice = auth_headers("alice@test.com")
    org_id = _first_org_id(client, alice)

    response = client.get(f"{ORGS}/current", headers={**alice, "X-Organization-Id": org_id})

    assert response.status_code == 200
    assert response.json()["id"] == org_id
    assert response.json()["role"] == "owner"


def test_missing_org_header_returns_422(client, auth_headers):
    alice = auth_headers("alice@test.com")
    assert client.get(f"{ORGS}/current", headers=alice).status_code == 422


def test_cannot_access_another_users_org(client, auth_headers):
    """THE multi-tenancy test: Bob must never see Alice's organization."""
    alice = auth_headers("alice@test.com")
    bob = auth_headers("bob@test.com")
    alice_org = _first_org_id(client, alice)

    response = client.get(f"{ORGS}/current", headers={**bob, "X-Organization-Id": alice_org})

    assert response.status_code == 403


def test_unknown_org_gives_same_403(client, auth_headers):
    alice = auth_headers("alice@test.com")
    response = client.get(
        f"{ORGS}/current", headers={**alice, "X-Organization-Id": str(uuid.uuid4())}
    )
    assert response.status_code == 403
    assert response.json()["detail"] == "You don't have access to this organization"


def test_member_cannot_rename_but_owner_can(client, auth_headers, add_member):
    alice = auth_headers("alice@test.com")
    bob = auth_headers("bob@test.com")
    alice_org = _first_org_id(client, alice)
    add_member("bob@test.com", alice_org, MemberRole.MEMBER)

    # Bob is now a MEMBER of Alice's org: he can read it...
    bob_in_org = {**bob, "X-Organization-Id": alice_org}
    assert client.get(f"{ORGS}/current", headers=bob_in_org).status_code == 200
    # ...but not rename it
    response = client.patch(f"{ORGS}/current", headers=bob_in_org, json={"name": "Hacked"})
    assert response.status_code == 403

    # Alice (owner) can
    response = client.patch(
        f"{ORGS}/current",
        headers={**alice, "X-Organization-Id": alice_org},
        json={"name": "TechStore"},
    )
    assert response.status_code == 200
    assert response.json()["name"] == "TechStore"
