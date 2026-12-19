"""
M58: the whole login journey over HTTP, with httpx's AsyncClient talking to the app
directly (ASGITransport: no server, no network). It keeps cookies like a browser, so the
refresh-token cookie travels exactly as it would in the dashboard.

signup → login → /me → refresh (rotation) → reuse of an old token (all sessions killed)
→ logout.
"""

import asyncio
from collections.abc import Awaitable, Callable

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app

AUTH = "/api/v1/auth"
CREDENTIALS = {"email": "Alice@Test.com", "password": "Password123"}
EXPIRED = "Session expired, please log in again"  # sent the cookie, but it's no good

Scenario = Callable[[AsyncClient], Awaitable[None]]


@pytest.fixture
def browser(client) -> Callable[[Scenario], None]:
    """
    Run a scenario in a fresh "browser" (its own cookie jar). Depends on `client`, which
    wipes the test database and points the app at it.
    """

    def _run(scenario: Scenario) -> None:
        async def main() -> None:
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://testserver") as http:
                await scenario(http)

        asyncio.run(main())

    return _run


async def _signup_and_login(http: AsyncClient) -> str:
    assert (await http.post(f"{AUTH}/signup", json=CREDENTIALS)).status_code == 201
    response = await http.post(f"{AUTH}/login", json=CREDENTIALS)
    assert response.status_code == 200
    return response.json()["access_token"]


def _refresh_cookie(http: AsyncClient) -> str | None:
    return http.cookies.get("refresh_token")


def _use_refresh_cookie(http: AsyncClient, token: str) -> None:
    """Put a (copied) refresh token in the browser, replacing the current one."""
    http.cookies.clear()
    http.cookies.set("refresh_token", token, path="/api/v1/auth")


def test_signup_login_and_me(browser):
    async def scenario(http: AsyncClient) -> None:
        token = await _signup_and_login(http)

        me = await http.get(f"{AUTH}/me", headers={"Authorization": f"Bearer {token}"})
        assert me.status_code == 200
        assert me.json()["email"] == "alice@test.com"  # stored lowercased
        assert "password" not in me.text and "hashed" not in me.text
        assert _refresh_cookie(http)  # the long-lived session lives in an httpOnly cookie

    browser(scenario)


def test_the_refresh_cookie_is_locked_down(browser):
    async def scenario(http: AsyncClient) -> None:
        await http.post(f"{AUTH}/signup", json=CREDENTIALS)
        response = await http.post(f"{AUTH}/login", json=CREDENTIALS)

        cookie = response.headers["set-cookie"].lower()
        assert "httponly" in cookie  # JavaScript (and XSS) can't read it
        assert "path=/api/v1/auth" in cookie  # only sent to the auth endpoints
        assert "samesite=lax" in cookie

    browser(scenario)


def test_signup_twice_is_a_conflict(browser):
    async def scenario(http: AsyncClient) -> None:
        await http.post(f"{AUTH}/signup", json=CREDENTIALS)
        again = await http.post(f"{AUTH}/signup", json={**CREDENTIALS, "email": "alice@test.com"})
        assert again.status_code == 409

    browser(scenario)


@pytest.mark.parametrize(
    "body",
    [
        {"email": "alice@test.com", "password": "WrongPassword"},
        {"email": "nobody@test.com", "password": "Password123"},
    ],
    ids=["wrong-password", "unknown-email"],
)
def test_bad_logins_get_the_same_answer(browser, body):
    """Same 401 and message either way: nobody can probe which emails have accounts."""

    async def scenario(http: AsyncClient) -> None:
        await http.post(f"{AUTH}/signup", json=CREDENTIALS)
        response = await http.post(f"{AUTH}/login", json=body)
        assert response.status_code == 401
        assert response.json()["detail"] == "Invalid email or password"
        assert _refresh_cookie(http) is None

    browser(scenario)


def test_short_passwords_are_refused(browser):
    async def scenario(http: AsyncClient) -> None:
        response = await http.post(f"{AUTH}/signup", json={**CREDENTIALS, "password": "short"})
        assert response.status_code == 422

    browser(scenario)


def test_refresh_rotates_the_session(browser):
    async def scenario(http: AsyncClient) -> None:
        await _signup_and_login(http)
        first = _refresh_cookie(http)

        response = await http.post(f"{AUTH}/refresh")

        assert response.status_code == 200
        new_token = response.json()["access_token"]
        me = await http.get(f"{AUTH}/me", headers={"Authorization": f"Bearer {new_token}"})
        assert me.status_code == 200
        assert _refresh_cookie(http) not in (None, first)  # a new refresh token every time

        # The same cookie, copied into another browser, works once (it's a valid session)
        _use_refresh_cookie(http, _refresh_cookie(http))
        assert (await http.post(f"{AUTH}/refresh")).status_code == 200

    browser(scenario)


def test_reusing_an_old_refresh_token_ends_every_session(browser):
    """A used token coming back means it was copied: lock everyone out, attacker included."""

    async def scenario(http: AsyncClient) -> None:
        await _signup_and_login(http)
        stolen = _refresh_cookie(http)
        assert (await http.post(f"{AUTH}/refresh")).status_code == 200  # the real user
        current = _refresh_cookie(http)

        _use_refresh_cookie(http, stolen)
        assert (await http.post(f"{AUTH}/refresh")).json()["detail"] == EXPIRED

        # The real user's current token was revoked too: they must log in again
        _use_refresh_cookie(http, current)
        assert (await http.post(f"{AUTH}/refresh")).json()["detail"] == EXPIRED

    browser(scenario)


def test_logout_revokes_the_refresh_token(browser):
    async def scenario(http: AsyncClient) -> None:
        await _signup_and_login(http)
        token = _refresh_cookie(http)

        assert (await http.post(f"{AUTH}/logout")).status_code == 204
        assert _refresh_cookie(http) is None  # cookie cleared in the browser

        # Even a copy of the old cookie no longer works
        _use_refresh_cookie(http, token)
        response = await http.post(f"{AUTH}/refresh")
        assert response.status_code == 401 and response.json()["detail"] == EXPIRED

    browser(scenario)


def test_refresh_without_a_session(browser):
    async def scenario(http: AsyncClient) -> None:
        assert (await http.post(f"{AUTH}/refresh")).status_code == 401
        _use_refresh_cookie(http, "made-up")
        assert (await http.post(f"{AUTH}/refresh")).json()["detail"] == EXPIRED
        assert (await http.post(f"{AUTH}/logout")).status_code == 204  # harmless

    browser(scenario)


def test_protected_routes_need_a_valid_access_token(browser):
    async def scenario(http: AsyncClient) -> None:
        assert (await http.get(f"{AUTH}/me")).status_code == 401
        bad = await http.get(f"{AUTH}/me", headers={"Authorization": "Bearer not-a-jwt"})
        assert bad.status_code == 401

    browser(scenario)
