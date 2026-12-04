import base64
from urllib.parse import parse_qs, urlparse

import pytest
import sqlalchemy as sa
from authlib.integrations.base_client import OAuthError

from lumen.core.config import get_settings
from lumen.core.db.session import get_engine
from lumen.core.errors import AuthenticationError
from lumen.identity.infrastructure.db.repositories import SqlAlchemyOAuthConnectionRepository

AUTHORIZE_URL = "https://accounts.google.test/o/oauth2/v2/auth"
FRONTEND = "http://localhost:5173/auth/callback"
ROLE_PICKER = "http://localhost:5173/auth/choose-role"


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


async def count_rows(table: str) -> int:
    async with get_engine().begin() as connection:
        query = sa.select(sa.func.count()).select_from(sa.table(table))
        return (await connection.execute(query)).scalar_one()


@pytest.fixture
async def google_account(google_returns, client) -> None:
    google_returns()
    await client.get("/api/auth/callback/google")
    await client.post("/api/auth/google/signup", json={"role": "TUTOR"})
    client.cookies.clear()


@pytest.fixture
async def signup_started(google_returns, client) -> None:
    google_returns()
    await client.get("/api/auth/callback/google")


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

    async def test_keeps_the_scopes_granted_earlier(self, offline_google, client):
        response = await client.get("/api/auth/google")

        query = parse_qs(urlparse(response.headers["location"]).query)
        assert query["include_granted_scopes"] == ["true"]


class TestCallbackSuccess:
    async def test_sends_the_visitor_to_the_frontend(self, google_account, client):
        response = await client.get("/api/auth/callback/google")

        assert response.status_code == 302
        assert response.headers["location"] == FRONTEND

    async def test_sets_both_auth_cookies(self, google_account, client):
        response = await client.get("/api/auth/callback/google")

        assert cookie_attributes(response, "access_token")["value"]
        assert cookie_attributes(response, "refresh_token")["value"]

    async def test_the_cookies_match_the_password_login(self, google_account, client):
        response = await client.get("/api/auth/callback/google")

        access = cookie_attributes(response, "access_token")
        refresh = cookie_attributes(response, "refresh_token")
        assert access["path"] == "/"
        assert access["max-age"] == "900"
        assert refresh["path"] == "/api/auth"
        assert refresh["max-age"] == "604800"
        assert "httponly" in access

    async def test_signing_in_twice_reuses_the_same_account(self, google_account, client):
        await client.get("/api/auth/callback/google")
        first = (await client.get("/api/users/me")).json()["id"]
        await client.get("/api/auth/callback/google")
        second = (await client.get("/api/users/me")).json()["id"]

        assert first == second

    async def test_signs_in_while_an_integration_consent_is_pending(
        self, integration_consent_started, google_returns, client, info
    ):
        google_returns(info.model_copy(update={"email": integration_consent_started["email"]}))

        response = await client.get("/api/auth/callback/google")

        assert response.headers["location"] == FRONTEND
        assert cookie_attributes(response, "access_token")["value"]


class TestCallbackWithoutAnAccount:
    async def test_sends_the_visitor_to_pick_a_role(self, google_returns, client):
        google_returns()

        response = await client.get("/api/auth/callback/google")

        assert response.status_code == 302
        assert response.headers["location"] == ROLE_PICKER

    async def test_sets_no_auth_cookies(self, google_returns, client):
        google_returns()

        response = await client.get("/api/auth/callback/google")

        assert "access_token" not in response.headers.get("set-cookie", "")

    async def test_creates_no_account(self, google_returns, client):
        google_returns()

        await client.get("/api/auth/callback/google")

        assert await count_rows("user") == 0
        assert await count_rows("oauth_connection") == 0

    async def test_keeps_the_google_profile_and_tokens_unreadable_in_the_cookie(
        self, google_returns, client
    ):
        google_returns()

        response = await client.get("/api/auth/callback/google")

        payload = cookie_attributes(response, "oauth_state")["value"].split(".")[0]
        session = base64.b64decode(payload + "==").decode()
        assert "ada@gmail.com" not in session
        assert "ya29" not in session
        assert "1//0e-refresh" not in session


class TestSignupWithARole:
    async def test_a_new_google_user_with_a_role_skips_the_picker(
        self, offline_google, google_returns, client
    ):
        await client.get("/api/auth/google?role=STUDENT")
        google_returns()

        response = await client.get("/api/auth/callback/google")

        assert response.status_code == 302
        assert response.headers["location"] == FRONTEND
        assert cookie_attributes(response, "access_token")["value"]
        assert (await client.get("/api/users/me")).json()["role"] == "STUDENT"

    async def test_an_existing_account_ignores_the_role(
        self, offline_google, google_account, google_returns, client
    ):
        await client.get("/api/auth/google?role=STUDENT")
        google_returns()

        await client.get("/api/auth/callback/google")

        assert (await client.get("/api/users/me")).json()["role"] == "TUTOR"

    async def test_without_a_role_a_new_user_still_goes_to_the_picker(
        self, offline_google, google_returns, client
    ):
        await client.get("/api/auth/google")
        google_returns()

        response = await client.get("/api/auth/callback/google")

        assert response.headers["location"] == ROLE_PICKER

    async def test_an_unknown_role_is_rejected(self, offline_google, client):
        response = await client.get("/api/auth/google?role=ADMIN")

        assert response.status_code == 400


class TestPendingSignup:
    async def test_shows_the_google_profile(self, signup_started, client):
        response = await client.get("/api/auth/google/signup")

        assert response.status_code == 200
        assert response.json() == {
            "email": "ada@gmail.com",
            "fullName": "Ada Lovelace",
            "photoUrl": "https://lh3.googleusercontent.com/ada",
        }

    async def test_refuses_without_a_google_login(self, client):
        response = await client.get("/api/auth/google/signup")

        assert response.status_code == 401


class TestCompletingTheSignup:
    async def test_signs_the_visitor_in(self, signup_started, client):
        response = await client.post("/api/auth/google/signup", json={"role": "TUTOR"})

        assert response.status_code == 204
        assert cookie_attributes(response, "access_token")["value"]
        assert cookie_attributes(response, "refresh_token")["value"]

    @pytest.mark.parametrize("role", ["TUTOR", "STUDENT"])
    async def test_creates_the_account_with_the_chosen_role(self, signup_started, client, role):
        await client.post("/api/auth/google/signup", json={"role": role})

        me = (await client.get("/api/users/me")).json()
        assert me["role"] == role
        assert me["email"] == "ada@gmail.com"
        assert me["fullName"] == "Ada Lovelace"
        assert me["photoUrl"] == "https://lh3.googleusercontent.com/ada"

    @pytest.mark.parametrize(("role", "profiles"), [("TUTOR", 1), ("STUDENT", 0)])
    async def test_gives_only_a_tutor_a_tutor_profile(self, signup_started, client, role, profiles):
        await client.post("/api/auth/google/signup", json={"role": role})

        assert await count_rows("tutor_profile") == profiles

    async def test_leaves_the_account_without_a_password(self, signup_started, client):
        await client.post("/api/auth/google/signup", json={"role": "STUDENT"})

        response = await client.post(
            "/api/auth/change-password",
            json={"currentPassword": "anything", "newPassword": "s3cret-password"},
        )
        assert response.status_code == 400

    async def test_the_account_signs_in_with_google_afterwards(self, signup_started, client):
        await client.post("/api/auth/google/signup", json={"role": "STUDENT"})
        client.cookies.clear()

        response = await client.get("/api/auth/callback/google")

        assert response.headers["location"] == FRONTEND
        assert cookie_attributes(response, "access_token")["value"]

    async def test_the_google_login_completes_only_one_signup(self, signup_started, client):
        await client.post("/api/auth/google/signup", json={"role": "TUTOR"})

        response = await client.post("/api/auth/google/signup", json={"role": "STUDENT"})

        assert response.status_code == 401
        assert (await client.get("/api/users/me")).json()["role"] == "TUTOR"

    async def test_refuses_without_a_google_login(self, client):
        response = await client.post("/api/auth/google/signup", json={"role": "TUTOR"})

        assert response.status_code == 401
        assert await count_rows("user") == 0

    async def test_refuses_an_unknown_role(self, signup_started, client):
        response = await client.post("/api/auth/google/signup", json={"role": "ADMIN"})

        assert response.status_code == 400
        assert await count_rows("user") == 0

    async def test_lets_the_visitor_retry_after_a_bad_request(self, signup_started, client):
        await client.post("/api/auth/google/signup", json={"role": "ADMIN"})

        response = await client.post("/api/auth/google/signup", json={"role": "STUDENT"})

        assert response.status_code == 204

    async def test_writes_nothing_when_the_signup_fails_halfway(
        self, signup_started, client, monkeypatch
    ):
        async def boom(self, connection):
            raise RuntimeError("connection store is down")

        monkeypatch.setattr(SqlAlchemyOAuthConnectionRepository, "create", boom)

        response = await client.post("/api/auth/google/signup", json={"role": "TUTOR"})

        assert response.status_code == 500
        assert await count_rows("user") == 0


class TestCallbackLinking:
    async def test_links_to_an_account_registered_with_a_password(
        self, google_returns, client, registered, info
    ):
        google_returns(info.model_copy(update={"email": registered["email"]}))

        await client.get("/api/auth/callback/google")

        me = (await client.get("/api/users/me")).json()
        assert me["email"] == registered["email"]

    async def test_links_to_an_account_registered_in_another_case(
        self, google_returns, client, registered, info
    ):
        google_returns(info.model_copy(update={"email": registered["email"].upper()}))

        await client.get("/api/auth/callback/google")

        me = await client.get("/api/users/me")
        assert me.status_code == 200
        assert me.json()["email"] == registered["email"]

    async def test_leaves_the_linked_profile_as_it_was(
        self, google_returns, client, registered, info
    ):
        google_returns(
            info.model_copy(update={"email": registered["email"], "full_name": "Ada King"})
        )

        await client.get("/api/auth/callback/google")

        me = (await client.get("/api/users/me")).json()
        assert me["fullName"] == "Ada Lovelace"
        assert me["photoUrl"] is None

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

        assert response.status_code == 302
        assert response.headers["location"] == f"{FRONTEND}?error=oauth_failed"

    async def test_sets_no_auth_cookies(self, google_returns, client):
        google_returns(AuthenticationError("nope"))

        response = await client.get("/api/auth/callback/google")

        assert "access_token" not in response.headers.get("set-cookie", "")

    async def test_leaves_the_caller_signed_out(self, google_returns, client):
        google_returns(AuthenticationError("nope"))

        await client.get("/api/auth/callback/google")

        assert (await client.get("/api/users/me")).status_code == 401

    async def test_refuses_a_deactivated_account(self, google_account, client):
        await client.get("/api/auth/callback/google")
        await client.delete("/api/users/me")
        client.cookies.clear()

        response = await client.get("/api/auth/callback/google")

        assert response.headers["location"] == f"{FRONTEND}?error=oauth_failed"

    async def test_tells_the_frontend_the_visitor_declined(self, google_returns, client):
        google_returns(OAuthError(error="access_denied"))

        response = await client.get("/api/auth/callback/google")

        assert response.headers["location"] == f"{FRONTEND}?error=cancelled"
