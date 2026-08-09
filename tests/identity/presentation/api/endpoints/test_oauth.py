from datetime import timedelta
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
import sqlalchemy as sa
from authlib.integrations.base_client import OAuthError
from authlib.integrations.starlette_client import OAuth

from lumen.core.config import get_settings
from lumen.core.db.session import get_engine
from lumen.core.errors import AuthenticationError
from lumen.identity.application.dto.oauth import OAuthUserInfo
from lumen.identity.domain.enums import OAuthProvider
from lumen.identity.infrastructure.db.repositories import SqlAlchemyOAuthConnectionRepository
from lumen.identity.presentation.api.dependencies import get_google_oauth_client
from lumen.shared.domain.mixins import utcnow

AUTHORIZE_URL = "https://accounts.google.test/o/oauth2/v2/auth"
FRONTEND = "http://localhost:5173/auth/callback"


@pytest.fixture
def offline_google(app):
    registry = OAuth()
    registry.register(
        name="google",
        client_id="client-id",
        client_secret="client-secret",
        authorize_url=AUTHORIZE_URL,
        access_token_url="https://oauth2.google.test/token",
        client_kwargs={"scope": "openid email profile", "code_challenge_method": "S256"},
    )
    app.state.oauth = registry
    return app


@pytest.fixture
def info() -> OAuthUserInfo:
    return OAuthUserInfo(
        provider=OAuthProvider.GOOGLE,
        provider_user_id="108371829371",
        email="ada@gmail.com",
        full_name="Ada Lovelace",
        avatar_url="https://lh3.googleusercontent.com/ada",
        access_token="ya29.a0-access",
        refresh_token="1//0e-refresh",
        token_expires_at=utcnow() + timedelta(hours=1),
        scope="openid email profile",
    )


@pytest.fixture
def google_returns(app, info):
    def stub(result=info):
        class FakeClient:
            async def complete(self, request):
                if isinstance(result, Exception):
                    raise result
                return result

        app.dependency_overrides[get_google_oauth_client] = FakeClient
        return app

    return stub


@pytest.fixture
def google_is_unreachable(app):
    class FakeClient:
        async def start(self, request, redirect_uri):
            raise httpx.ConnectError("google is unreachable")

    app.dependency_overrides[get_google_oauth_client] = FakeClient
    return app


def cookie_attributes(response, name: str) -> dict[str, str]:
    for header in response.headers.get_list("set-cookie"):
        parts = [part.strip() for part in header.split(";")]
        if parts[0].startswith(f"{name}="):
            attributes = {"value": parts[0].split("=", 1)[1]}
            for part in parts[1:]:
                key, _, value = part.partition("=")
                attributes[key.lower()] = value
            return attributes
    raise AssertionError(f"{name} cookie was not set")


class TestStartingTheLogin:
    async def test_redirects_to_google(self, offline_google, client):
        response = await client.get("/api/auth/google")

        assert response.status_code == 302
        assert response.headers["location"].startswith(AUTHORIZE_URL)

    async def test_asks_google_for_the_scopes_the_profile_needs(self, offline_google, client):
        response = await client.get("/api/auth/google")

        query = parse_qs(urlparse(response.headers["location"]).query)
        assert query["scope"] == ["openid email profile"]
        assert query["client_id"] == ["client-id"]

    async def test_asks_for_a_refresh_token(self, offline_google, client):
        response = await client.get("/api/auth/google")

        query = parse_qs(urlparse(response.headers["location"]).query)
        assert query["access_type"] == ["offline"]

    async def test_points_google_back_at_the_callback_route(self, offline_google, client):
        response = await client.get("/api/auth/google")

        query = parse_qs(urlparse(response.headers["location"]).query)
        assert query["redirect_uri"] == ["http://test/api/auth/callback/google"]

    async def test_carries_a_state_parameter(self, offline_google, client):
        response = await client.get("/api/auth/google")

        query = parse_qs(urlparse(response.headers["location"]).query)
        assert query["state"][0]

    async def test_remembers_the_state_in_a_cookie(self, offline_google, client):
        response = await client.get("/api/auth/google")

        cookie = cookie_attributes(response, "oauth_state")
        assert cookie["value"]
        assert "httponly" in cookie
        assert cookie["samesite"] == "lax"

    async def test_expires_the_state_cookie_with_the_login_attempt(self, offline_google, client):
        response = await client.get("/api/auth/google")

        assert cookie_attributes(response, "oauth_state")["max-age"] == "600"

    async def test_binds_the_code_to_this_browser_with_pkce(self, offline_google, client):
        response = await client.get("/api/auth/google")

        query = parse_qs(urlparse(response.headers["location"]).query)
        assert query["code_challenge_method"] == ["S256"]
        assert query["code_challenge"][0]

    async def test_pins_the_callback_url_when_one_is_configured(
        self, offline_google, client, monkeypatch
    ):
        monkeypatch.setattr(
            get_settings(), "oauth_redirect_uri", "https://api.lumen.io/api/auth/callback/google"
        )

        response = await client.get("/api/auth/google")

        query = parse_qs(urlparse(response.headers["location"]).query)
        assert query["redirect_uri"] == ["https://api.lumen.io/api/auth/callback/google"]

    async def test_sends_the_visitor_back_to_the_frontend_when_google_cannot_be_reached(
        self, google_is_unreachable, client
    ):
        response = await client.get("/api/auth/google")

        assert response.headers["location"] == f"{FRONTEND}?error=oauth_failed"


class TestCallbackSuccess:
    async def test_sends_the_visitor_to_the_frontend(self, google_returns, client):
        google_returns()

        response = await client.get("/api/auth/callback/google")

        assert response.status_code == 307
        assert response.headers["location"] == FRONTEND

    async def test_sets_both_auth_cookies(self, google_returns, client):
        google_returns()

        response = await client.get("/api/auth/callback/google")

        assert cookie_attributes(response, "access_token")["value"]
        assert cookie_attributes(response, "refresh_token")["value"]

    async def test_the_cookies_match_the_password_login(self, google_returns, client):
        google_returns()

        response = await client.get("/api/auth/callback/google")

        access = cookie_attributes(response, "access_token")
        refresh = cookie_attributes(response, "refresh_token")
        assert access["path"] == "/"
        assert access["max-age"] == "900"
        assert refresh["path"] == "/api/auth"
        assert refresh["max-age"] == "604800"
        assert "httponly" in access

    async def test_the_new_account_can_use_the_api(self, google_returns, client):
        google_returns()

        await client.get("/api/auth/callback/google")

        me = await client.get("/api/users/me")
        assert me.status_code == 200
        assert me.json()["email"] == "ada@gmail.com"

    async def test_creates_a_tutor_without_a_password(self, google_returns, client):
        google_returns()
        await client.get("/api/auth/callback/google")

        me = (await client.get("/api/users/me")).json()

        assert me["role"] == "TUTOR"
        assert me["fullName"] == "Ada Lovelace"
        assert me["avatarUrl"] == "https://lh3.googleusercontent.com/ada"

    async def test_signing_in_twice_reuses_the_same_account(self, google_returns, client):
        google_returns()

        await client.get("/api/auth/callback/google")
        first = (await client.get("/api/users/me")).json()["id"]
        await client.get("/api/auth/callback/google")
        second = (await client.get("/api/users/me")).json()["id"]

        assert first == second


class TestCallbackLinking:
    async def test_links_to_an_account_registered_with_a_password(
        self, google_returns, client, registered, info
    ):
        google_returns(info.model_copy(update={"email": registered["email"]}))

        await client.get("/api/auth/callback/google")

        me = (await client.get("/api/users/me")).json()
        assert me["email"] == registered["email"]

    async def test_leaves_the_linked_profile_as_it_was(
        self, google_returns, client, registered, info
    ):
        google_returns(
            info.model_copy(update={"email": registered["email"], "full_name": "Ada King"})
        )

        await client.get("/api/auth/callback/google")

        me = (await client.get("/api/users/me")).json()
        assert me["fullName"] == "Ada Lovelace"
        assert me["avatarUrl"] is None

    async def test_the_password_still_works_after_linking(
        self, google_returns, client, registered, info
    ):
        google_returns(info.model_copy(update={"email": registered["email"]}))
        await client.get("/api/auth/callback/google")

        response = await client.post("/api/auth/login", json=registered)

        assert response.status_code == 204


class TestCallbackFailure:
    @pytest.mark.parametrize(
        "error",
        [
            AuthenticationError("Google has not verified this email address"),
            AuthenticationError("Google did not return an id token"),
            RuntimeError("mismatching_state"),
        ],
    )
    async def test_sends_the_visitor_back_to_the_frontend(self, google_returns, client, error):
        google_returns(error)

        response = await client.get("/api/auth/callback/google")

        assert response.status_code == 307
        assert response.headers["location"] == f"{FRONTEND}?error=oauth_failed"

    async def test_sets_no_auth_cookies(self, google_returns, client):
        google_returns(AuthenticationError("nope"))

        response = await client.get("/api/auth/callback/google")

        assert "access_token" not in response.headers.get("set-cookie", "")

    async def test_leaves_the_caller_signed_out(self, google_returns, client):
        google_returns(AuthenticationError("nope"))

        await client.get("/api/auth/callback/google")

        assert (await client.get("/api/users/me")).status_code == 401

    async def test_refuses_a_deactivated_account(self, google_returns, client, info):
        google_returns()
        await client.get("/api/auth/callback/google")
        await client.delete("/api/users/me")
        client.cookies.clear()

        response = await client.get("/api/auth/callback/google")

        assert response.headers["location"] == f"{FRONTEND}?error=oauth_failed"

    async def test_tells_the_frontend_the_visitor_declined(self, google_returns, client):
        google_returns(OAuthError(error="access_denied"))

        response = await client.get("/api/auth/callback/google")

        assert response.headers["location"] == f"{FRONTEND}?error=cancelled"

    async def test_writes_nothing_when_the_login_fails_halfway(
        self, google_returns, client, monkeypatch
    ):
        google_returns()

        async def boom(self, connection):
            raise RuntimeError("connection store is down")

        monkeypatch.setattr(SqlAlchemyOAuthConnectionRepository, "create", boom)

        await client.get("/api/auth/callback/google")

        async with get_engine().begin() as connection:
            rows = (await connection.execute(sa.text('SELECT id FROM "user"'))).scalars().all()
        assert list(rows) == []
