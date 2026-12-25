import base64
import re
from urllib.parse import parse_qs, urlparse

import pytest
import sqlalchemy as sa
from authlib.integrations.base_client import OAuthError

from lumen.core.config import get_settings
from lumen.core.db.session import get_engine
from lumen.core.errors import AuthenticationError
from lumen.identity.infrastructure.repositories import SqlAlchemyOAuthConnectionRepository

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


async def stored_account() -> sa.Row:
    async with get_engine().begin() as connection:
        return (await connection.execute(sa.text('SELECT * FROM "user"'))).one()


@pytest.fixture
async def signup_started(google_returns, client) -> None:
    google_returns()
    await client.get("/api/auth/callback/google")


class TestStartingTheLogin:
    async def test_builds_the_google_authorization_request(self, offline_google, client):
        response = await client.get("/api/auth/google")

        location = urlparse(response.headers["location"])
        query = parse_qs(location.query)
        state = cookie_attributes(response, "oauth_state")
        assert response.status_code == 302
        assert f"{location.scheme}://{location.netloc}{location.path}" == AUTHORIZE_URL
        assert query.pop("state")[0]
        assert query.pop("code_challenge")[0]
        assert query.pop("nonce")[0]
        assert query == {
            "response_type": ["code"],
            "client_id": ["client-id"],
            "redirect_uri": ["http://test/api/auth/callback/google"],
            "scope": ["openid email profile"],
            "code_challenge_method": ["S256"],
            "access_type": ["offline"],
            "include_granted_scopes": ["true"],
        }
        assert state.pop("value")
        assert state == {"httponly": "", "max-age": "600", "path": "/", "samesite": "lax"}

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
    async def test_signs_in_with_the_same_cookies_as_the_password_login(
        self, google_account, client
    ):
        response = await client.get("/api/auth/callback/google")

        access = cookie_attributes(response, "access_token")
        refresh = cookie_attributes(response, "refresh_token")
        assert (response.status_code, response.headers["location"]) == (302, FRONTEND)
        assert access.pop("value") and refresh.pop("value")
        assert access == {"httponly": "", "max-age": "900", "path": "/", "samesite": "lax"}
        assert refresh == {
            "httponly": "",
            "max-age": "604800",
            "path": "/api/auth",
            "samesite": "lax",
        }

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
    async def test_sends_the_visitor_to_pick_a_role_without_creating_anything(
        self, google_returns, client
    ):
        google_returns()

        response = await client.get("/api/auth/callback/google")

        assert (response.status_code, response.headers["location"]) == (302, ROLE_PICKER)
        assert "access_token" not in response.headers.get("set-cookie", "")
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
    @pytest.mark.parametrize(("role", "profiles"), [("TUTOR", 1), ("STUDENT", 0)], ids=str)
    async def test_signs_the_visitor_into_an_account_with_the_chosen_role(
        self, signup_started, client, role, profiles
    ):
        response = await client.post("/api/auth/google/signup", json={"role": role})

        me = (await client.get("/api/users/me")).json()
        assert response.status_code == 204
        assert cookie_attributes(response, "access_token")["value"]
        assert cookie_attributes(response, "refresh_token")["value"]
        assert (me["role"], me["email"], me["fullName"]) == (role, "ada@gmail.com", "Ada Lovelace")
        assert me["photoUrl"].startswith("https://storage.test/avatars/")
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

    async def test_refuses_an_unknown_role_and_lets_the_visitor_retry(self, signup_started, client):
        refused = await client.post("/api/auth/google/signup", json={"role": "ADMIN"})
        users_after_refusal = await count_rows("user")

        retried = await client.post("/api/auth/google/signup", json={"role": "STUDENT"})

        assert (refused.status_code, users_after_refusal) == (400, 0)
        assert retried.status_code == 204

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
    async def test_links_to_a_password_account_and_keeps_its_profile(
        self, google_returns, client, registered, info
    ):
        """GIVEN an account registered with a password
        WHEN its owner signs in with a Google account that has another name and a photo
        THEN they are in that account and its name and missing photo stay"""
        google_returns(
            info.model_copy(update={"email": registered["email"], "full_name": "Ada King"})
        )

        await client.get("/api/auth/callback/google")

        me = (await client.get("/api/users/me")).json()
        assert (me["email"], me["fullName"], me["photoUrl"]) == (
            registered["email"],
            "Ada Lovelace",
            None,
        )

    async def test_links_to_an_account_registered_in_another_case(
        self, google_returns, client, registered, info
    ):
        google_returns(info.model_copy(update={"email": registered["email"].upper()}))

        await client.get("/api/auth/callback/google")

        me = await client.get("/api/users/me")
        assert me.status_code == 200
        assert me.json()["email"] == registered["email"]


class TestOwnerTakesBackAnAccountRegisteredByAStranger:
    @pytest.fixture
    def stranger_google(self, meet_info):
        return meet_info.model_copy(
            update={
                "provider_user_id": "stranger-sub",
                "email": "stranger@gmail.com",
                "refresh_token": "1//0e-stranger",
            }
        )

    @pytest.fixture
    async def stranger(self, integration_consent_started, google_returns, stranger_google, client):
        google_returns(stranger_google)
        connected = await client.get("/api/integrations/GOOGLE/callback")
        assert connected.headers["location"].endswith("connected=GOOGLE")
        session = {
            "user_id": (await client.get("/api/users/me")).json()["id"],
            "refresh_token": client.cookies.get("refresh_token"),
        }
        client.cookies.clear()
        return integration_consent_started | session

    @pytest.fixture
    async def taken_back(self, stranger, google_returns, client, info):
        google_returns(info.model_copy(update={"email": stranger["email"], "refresh_token": None}))
        return await client.get("/api/auth/callback/google")

    async def test_the_owner_is_signed_into_the_account(self, stranger, taken_back, client):
        """GIVEN an account that a stranger registered under the address of the owner
        WHEN the owner signs in with Google
        THEN they are in that same account"""
        me = await client.get("/api/users/me")

        assert taken_back.headers["location"] == FRONTEND
        assert me.json()["id"] == stranger["user_id"]

    async def test_the_session_of_the_owner_can_be_refreshed(self, taken_back, client):
        """GIVEN an owner who took the account back with Google
        WHEN their browser refreshes the session
        THEN it gets a new pair of tokens"""
        response = await client.post("/api/auth/refresh")

        assert response.status_code == 204
        assert cookie_attributes(response, "refresh_token")["value"]

    async def test_the_password_of_the_stranger_is_rejected(self, stranger, taken_back, client):
        """GIVEN an account the owner took back with Google
        WHEN the stranger logs in with the password they registered with
        THEN the API answers 401 as for any wrong password"""
        response = await client.post(
            "/api/auth/login",
            json={"email": stranger["email"], "password": stranger["password"]},
        )

        assert response.status_code == 401
        assert response.json()["message"] == "Invalid email or password"

    async def test_the_session_of_the_stranger_cannot_be_refreshed(
        self, stranger, taken_back, client
    ):
        """GIVEN an account the owner took back with Google
        WHEN the stranger refreshes the session they opened before
        THEN the API answers 401 because the token is revoked"""
        client.cookies.clear()
        client.cookies.set("refresh_token", stranger["refresh_token"], path="/api/auth")

        response = await client.post("/api/auth/refresh")

        assert response.status_code == 401
        assert response.json()["message"] == "Token has been revoked"

    async def test_the_google_account_of_the_stranger_no_longer_opens_the_account(
        self, taken_back, google_returns, stranger_google, client
    ):
        """GIVEN an account the owner took back with another Google account
        WHEN the stranger signs in with the Google account they had connected
        THEN they are asked to choose a role for a new account and get no session"""
        client.cookies.clear()
        google_returns(stranger_google)

        response = await client.get("/api/auth/callback/google")

        assert response.headers["location"] == ROLE_PICKER
        assert "access_token" not in response.headers.get("set-cookie", "")

    async def test_the_integrations_show_the_google_account_of_the_owner_without_permissions(
        self, stranger, taken_back, client
    ):
        """GIVEN a stranger who had connected their Google account with Meet
        WHEN the owner takes the account back and opens the integrations
        THEN they see their own Google account and every permission is off"""
        response = await client.get("/api/integrations")

        assert response.status_code == 200
        [google] = [item for item in response.json() if item["provider"] == "GOOGLE"]
        assert (google["connected"], google["accountEmail"]) == (True, stranger["email"])
        assert [item["enabled"] for item in google["permissions"]] == [False, False]

    async def test_the_only_google_row_keeps_no_refresh_token_of_the_stranger(self, taken_back):
        """GIVEN a stranger whose Google refresh token was stored with the account
        WHEN the owner takes the account back and Google sends no refresh token for them
        THEN the account has one Google row and no refresh token in it"""
        async with get_engine().begin() as connection:
            rows = await connection.execute(
                sa.text("SELECT provider_user_id, refresh_token_encrypted FROM oauth_connection")
            )

        assert rows.all() == [("108371829371", None)]

    async def test_the_owner_sets_their_own_password_through_the_reset(
        self, stranger, taken_back, client, email_sender
    ):
        """GIVEN an owner who took the account back and has no password
        WHEN they follow the link of the password reset
        THEN they can log in with the password they chose"""
        await client.post("/api/auth/password-reset/request", json={"email": stranger["email"]})
        await email_sender.deliver()
        [message] = email_sender.messages
        token = re.search(r"/reset-password/([A-Za-z0-9_.-]+)", message.text)
        chosen = {"email": stranger["email"], "password": "0wner-password"}

        reset = await client.post(
            "/api/auth/password-reset/confirm",
            json={"token": token.group(1), "newPassword": chosen["password"]},
        )

        assert reset.status_code == 204
        assert (await client.post("/api/auth/login", json=chosen)).status_code == 204


class TestCallbackFailure:
    @pytest.mark.parametrize(
        "error",
        [
            AuthenticationError("Google has not verified this email address"),
            AuthenticationError("Google did not return an id token"),
            RuntimeError("mismatching_state"),
        ],
        ids=["unverified-email", "no-id-token", "state-mismatch"],
    )
    async def test_sends_the_visitor_back_signed_out(self, google_returns, client, error):
        google_returns(error)

        response = await client.get("/api/auth/callback/google")

        assert response.status_code == 302
        assert response.headers["location"] == f"{FRONTEND}?error=oauth_failed"
        assert "access_token" not in response.headers.get("set-cookie", "")
        assert (await client.get("/api/users/me")).status_code == 401

    async def test_refuses_a_deactivated_account(self, google_account, client):
        await client.get("/api/auth/callback/google")
        await client.delete("/api/users/me")
        client.cookies.clear()

        response = await client.get("/api/auth/callback/google")

        assert response.headers["location"] == f"{FRONTEND}?error=oauth_failed"

    async def test_leaves_a_deactivated_password_account_as_it_was(
        self, google_returns, client, signed_in, info
    ):
        """GIVEN a deactivated account with a password and no Google account
        WHEN somebody signs in with a Google account of the same address
        THEN they are refused and neither the account nor its connections change"""
        await client.delete("/api/users/me")
        client.cookies.clear()
        before = await stored_account()
        google_returns(info.model_copy(update={"email": signed_in["email"]}))

        response = await client.get("/api/auth/callback/google")

        assert response.headers["location"] == f"{FRONTEND}?error=oauth_failed"
        assert await stored_account() == before
        assert await count_rows("oauth_connection") == 0

    async def test_tells_the_frontend_the_visitor_declined(self, google_returns, client):
        google_returns(OAuthError(error="access_denied"))

        response = await client.get("/api/auth/callback/google")

        assert response.headers["location"] == f"{FRONTEND}?error=cancelled"
