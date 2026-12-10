from fastapi.testclient import TestClient

ORGS = "/api/v1/orgs"
TEAM = "/api/v1/orgs/current"
INVITES = "/api/v1/invitations"


def _with_first_org(client: TestClient, headers: dict) -> dict:
    """Add X-Organization-Id for the user's first (own) organization."""
    org_id = client.get(ORGS, headers=headers).json()[0]["id"]
    return {**headers, "X-Organization-Id": org_id}


def _invite(client: TestClient, admin: dict, email: str, role: str = "member") -> str:
    response = client.post(
        f"{TEAM}/invitations", headers=admin, json={"email": email, "role": role}
    )
    assert response.status_code == 201
    return response.json()["invite_url"].rsplit("/", 1)[-1]  # the token


def _join(client: TestClient, admin: dict, user: dict, email: str, role: str = "member") -> dict:
    """Invite `email` into admin's org, accept it, return `user` headers scoped to that org."""
    token = _invite(client, admin, email, role)
    assert client.post(f"{INVITES}/{token}/accept", headers=user).status_code == 200
    return {**user, "X-Organization-Id": admin["X-Organization-Id"]}


def _user_id(client: TestClient, headers: dict) -> str:
    return client.get("/api/v1/auth/me", headers=headers).json()["id"]


def test_invite_and_accept_flow(client, auth_headers):
    alice = _with_first_org(client, auth_headers("alice@test.com"))
    bob = auth_headers("bob@test.com")
    token = _invite(client, alice, "bob@test.com")

    response = client.post(f"{INVITES}/{token}/accept", headers=bob)

    assert response.status_code == 200
    assert response.json()["id"] == alice["X-Organization-Id"]
    assert response.json()["role"] == "member"
    members = client.get(f"{TEAM}/members", headers=alice).json()
    assert {(m["email"], m["role"]) for m in members} == {
        ("alice@test.com", "owner"),
        ("bob@test.com", "member"),
    }
    assert client.get(f"{TEAM}/invitations", headers=alice).json() == []  # no longer pending


def test_invite_link_works_only_once(client, auth_headers):
    alice = _with_first_org(client, auth_headers("alice@test.com"))
    bob = auth_headers("bob@test.com")
    token = _invite(client, alice, "bob@test.com")

    assert client.post(f"{INVITES}/{token}/accept", headers=bob).status_code == 200
    assert client.post(f"{INVITES}/{token}/accept", headers=bob).status_code == 404


def test_invite_for_another_email_is_rejected(client, auth_headers):
    alice = _with_first_org(client, auth_headers("alice@test.com"))
    bob = auth_headers("bob@test.com")
    token = _invite(client, alice, "carol@test.com")

    response = client.post(f"{INVITES}/{token}/accept", headers=bob)

    assert response.status_code == 403


def test_inviting_existing_member_conflicts(client, auth_headers):
    alice = _with_first_org(client, auth_headers("alice@test.com"))
    response = client.post(f"{TEAM}/invitations", headers=alice, json={"email": "alice@test.com"})
    assert response.status_code == 409


def test_member_cannot_invite(client, auth_headers):
    alice = _with_first_org(client, auth_headers("alice@test.com"))
    bob = _join(client, alice, auth_headers("bob@test.com"), "bob@test.com", role="member")

    response = client.post(f"{TEAM}/invitations", headers=bob, json={"email": "carol@test.com"})

    assert response.status_code == 403


def test_owner_cannot_be_removed_or_demoted(client, auth_headers):
    alice = _with_first_org(client, auth_headers("alice@test.com"))
    bob = _join(client, alice, auth_headers("bob@test.com"), "bob@test.com", role="admin")
    alice_id = _user_id(client, alice)

    assert client.delete(f"{TEAM}/members/{alice_id}", headers=bob).status_code == 403
    response = client.patch(f"{TEAM}/members/{alice_id}", headers=bob, json={"role": "member"})
    assert response.status_code == 403


def test_admin_changes_role_then_removes_member(client, auth_headers):
    alice = _with_first_org(client, auth_headers("alice@test.com"))
    bob = _join(client, alice, auth_headers("bob@test.com"), "bob@test.com")
    bob_id = _user_id(client, bob)

    response = client.patch(f"{TEAM}/members/{bob_id}", headers=alice, json={"role": "admin"})
    assert response.status_code == 200
    assert response.json()["role"] == "admin"

    assert client.delete(f"{TEAM}/members/{bob_id}", headers=alice).status_code == 204
    # Removed → Bob immediately loses access to Alice's org
    assert client.get(TEAM, headers=bob).status_code == 403


def test_cannot_revoke_another_orgs_invitation(client, auth_headers):
    alice = _with_first_org(client, auth_headers("alice@test.com"))
    bob = _with_first_org(client, auth_headers("bob@test.com"))
    response = client.post(f"{TEAM}/invitations", headers=alice, json={"email": "carol@test.com"})
    invitation_id = response.json()["id"]

    # Bob is an owner, but of a DIFFERENT org → can't touch Alice's invitation
    assert client.delete(f"{TEAM}/invitations/{invitation_id}", headers=bob).status_code == 404
    assert len(client.get(f"{TEAM}/invitations", headers=alice).json()) == 1

    assert client.delete(f"{TEAM}/invitations/{invitation_id}", headers=alice).status_code == 204
