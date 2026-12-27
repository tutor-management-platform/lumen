import base64
import re
from urllib.parse import parse_qs, urlparse

import pytest
import sqlalchemy as sa
from authlib.integrations.base_client import OAuthError

from lumen.core.config import get_settings
from lumen.core.db.session import get_engine
from lumen.identity.infrastructure.repositories import (
    SqlAlchemyOAuthConnectionRepository,
    SqlAlchemyUserRepository,
)
from lumen.identity.presentation.dependencies.adapters import get_google_oauth_client
from lumen.shared.errors import AuthenticationError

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


async def google_rows() -> list[tuple]:
    async with get_engine().begin() as connection:
        rows = await connection.execute(
            sa.text("SELECT provider_user_id, refresh_token_encrypted FROM oauth_connection")
        )
        return [tuple(row) for row in rows]


async def stored_account() -> sa.Row:
    async with get_engine().begin() as connection:
        return (await connection.execute(sa.text('SELECT * FROM "user"'))).one()


@pytest.fixture
async def signup_started(google_returns, client) -> None:
    google_returns()
    await client.get("/api/v1/auth/callback/google")


class TestStartingTheLogin:
    # GIVEN a visitor who is not signed in
    # WHEN the visitor starts to sign in with Google
    # THEN the request to Google has every parameter, and the state is in a short-lived cookie
    async def test_builds_the_google_authorization_request(self, offline_google, client):
        response = await client.get("/api/v1/auth/google")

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
            "redirect_uri": ["http://test/api/v1/auth/callback/google"],
            "scope": ["openid email profile"],
            "code_challenge_method": ["S256"],
            "access_type": ["offline"],
            "include_granted_scopes": ["true"],
        }
        assert state.pop("value")
        assert state == {"httponly": "", "max-age": "600", "path": "/", "samesite": "lax"}

    # GIVEN a callback address in the settings
    # WHEN the visitor starts to sign in with Google
    # THEN Google gets this address
    async def test_pins_the_callback_url_when_one_is_configured(
        self, offline_google, client, monkeypatch
    ):
        monkeypatch.setattr(
            get_settings(), "oauth_redirect_uri", "https://api.lumen.io/api/v1/auth/callback/google"
        )

        response = await client.get("/api/v1/auth/google")

        query = parse_qs(urlparse(response.headers["location"]).query)
        assert query["redirect_uri"] == ["https://api.lumen.io/api/v1/auth/callback/google"]

    # GIVEN Google that cannot be reached
    # WHEN the visitor starts to sign in with Google
    # THEN the visitor is sent back to the frontend with an error
    async def test_sends_the_visitor_back_to_the_frontend_when_google_cannot_be_reached(
        self, google_is_unreachable, client
    ):
        response = await client.get("/api/v1/auth/google")

        assert response.headers["location"] == f"{FRONTEND}?error=oauth_failed"


class TestCallbackSuccess:
    # GIVEN a user who signed up with Google
    # WHEN the user signs in with Google
    # THEN the cookies are the same as after a login with a password
    async def test_signs_in_with_the_same_cookies_as_the_password_login(
        self, google_account, client
    ):
        response = await client.get("/api/v1/auth/callback/google")

        access = cookie_attributes(response, "access_token")
        refresh = cookie_attributes(response, "refresh_token")
        assert (response.status_code, response.headers["location"]) == (302, FRONTEND)
        assert access.pop("value") and refresh.pop("value")
        assert access == {"httponly": "", "max-age": "900", "path": "/", "samesite": "lax"}
        assert refresh == {
            "httponly": "",
            "max-age": "604800",
            "path": "/api/v1/auth",
            "samesite": "lax",
        }

    # GIVEN a user who signed up with Google
    # WHEN the user signs in with Google twice
    # THEN both sessions belong to the same account
    async def test_signing_in_twice_reuses_the_same_account(self, google_account, client):
        await client.get("/api/v1/auth/callback/google")
        first = (await client.get("/api/v1/users/me")).json()["data"]["id"]
        await client.get("/api/v1/auth/callback/google")
        second = (await client.get("/api/v1/users/me")).json()["data"]["id"]

        assert first == second

    # GIVEN a tutor who started to connect Google in the settings and did not finish
    # WHEN the tutor signs in with Google
    # THEN the sign-in succeeds
    async def test_signs_in_while_an_integration_consent_is_pending(
        self, integration_consent_started, google_returns, client, info
    ):
        google_returns(info.model_copy(update={"email": integration_consent_started["email"]}))

        response = await client.get("/api/v1/auth/callback/google")

        assert response.headers["location"] == FRONTEND
        assert cookie_attributes(response, "access_token")["value"]


class TestCallbackWithoutAnAccount:
    # GIVEN a Google account without an account in Lumen
    # WHEN its owner signs in with Google
    # THEN the owner is asked for a role, and neither an account nor a session is created
    async def test_sends_the_visitor_to_pick_a_role_without_creating_anything(
        self, google_returns, client
    ):
        google_returns()

        response = await client.get("/api/v1/auth/callback/google")

        assert (response.status_code, response.headers["location"]) == (302, ROLE_PICKER)
        assert "access_token" not in response.headers.get("set-cookie", "")
        assert await count_rows("user") == 0
        assert await count_rows("oauth_connection") == 0

    # GIVEN a Google account without an account in Lumen
    # WHEN its owner signs in with Google
    # THEN the cookie of the pending sign-up does not show the address or the tokens
    async def test_keeps_the_google_profile_and_tokens_unreadable_in_the_cookie(
        self, google_returns, client
    ):
        google_returns()

        response = await client.get("/api/v1/auth/callback/google")

        payload = cookie_attributes(response, "oauth_state")["value"].split(".")[0]
        session = base64.b64decode(payload + "==").decode()
        assert "ada@gmail.com" not in session
        assert "ya29" not in session
        assert "1//0e-refresh" not in session


class TestSignupWithARole:
    # GIVEN a Google account without an account in Lumen
    # WHEN its owner signs in with a role chosen before
    # THEN an account with this role is created without the page for the choice
    async def test_a_new_google_user_with_a_role_skips_the_picker(
        self, offline_google, google_returns, client
    ):
        await client.get("/api/v1/auth/google?role=STUDENT")
        google_returns()

        response = await client.get("/api/v1/auth/callback/google")

        assert response.status_code == 302
        assert response.headers["location"] == FRONTEND
        assert cookie_attributes(response, "access_token")["value"]
        assert (await client.get("/api/v1/users/me")).json()["data"]["role"] == "STUDENT"

    # GIVEN a tutor who signed up with Google
    # WHEN the tutor signs in and chooses the role of a student
    # THEN the account keeps the role of a tutor
    async def test_an_existing_account_ignores_the_role(
        self, offline_google, google_account, google_returns, client
    ):
        await client.get("/api/v1/auth/google?role=STUDENT")
        google_returns()

        await client.get("/api/v1/auth/callback/google")

        assert (await client.get("/api/v1/users/me")).json()["data"]["role"] == "TUTOR"

    # GIVEN a Google account without an account in Lumen
    # WHEN its owner signs in without a role
    # THEN the owner is sent to the page for the choice
    async def test_without_a_role_a_new_user_still_goes_to_the_picker(
        self, offline_google, google_returns, client
    ):
        await client.get("/api/v1/auth/google")
        google_returns()

        response = await client.get("/api/v1/auth/callback/google")

        assert response.headers["location"] == ROLE_PICKER

    # GIVEN a role that does not exist
    # WHEN the visitor starts to sign in with Google and this role
    # THEN the API answers 400
    async def test_an_unknown_role_is_rejected(self, offline_google, client):
        response = await client.get("/api/v1/auth/google?role=ADMIN")

        assert response.status_code == 400


class TestPendingSignup:
    # GIVEN a sign-up that waits for a role
    # WHEN the visitor opens it
    # THEN the API returns the address, the name and the photo from Google
    async def test_shows_the_google_profile(self, signup_started, client):
        response = await client.get("/api/v1/auth/google/signup")

        assert response.status_code == 200
        assert response.json()["data"] == {
            "email": "ada@gmail.com",
            "fullName": "Ada Lovelace",
            "photoUrl": "https://lh3.googleusercontent.com/ada",
        }

    # GIVEN a visitor who has not signed in with Google
    # WHEN the visitor opens the pending sign-up
    # THEN the API answers 401
    async def test_refuses_without_a_google_login(self, client):
        response = await client.get("/api/v1/auth/google/signup")

        assert response.status_code == 401


class TestCompletingTheSignup:
    # GIVEN a sign-up that waits for a role
    # WHEN the visitor chooses the role of a tutor or a student
    # THEN an account with this role, name and photo is created, and the visitor is signed in
    @pytest.mark.parametrize(("role", "profiles"), [("TUTOR", 1), ("STUDENT", 0)], ids=str)
    async def test_signs_the_visitor_into_an_account_with_the_chosen_role(
        self, signup_started, client, role, profiles
    ):
        response = await client.post("/api/v1/auth/google/signup", json={"role": role})

        me = (await client.get("/api/v1/users/me")).json()["data"]
        assert response.status_code == 204
        assert cookie_attributes(response, "access_token")["value"]
        assert cookie_attributes(response, "refresh_token")["value"]
        assert (me["role"], me["email"], me["fullName"]) == (role, "ada@gmail.com", "Ada Lovelace")
        assert me["photoUrl"].startswith("https://storage.test/avatars/")
        assert await count_rows("tutor_profile") == profiles

    # GIVEN an account created with Google
    # WHEN its owner changes the password
    # THEN the API answers 400, because there is no password
    async def test_leaves_the_account_without_a_password(self, signup_started, client):
        await client.post("/api/v1/auth/google/signup", json={"role": "STUDENT"})

        response = await client.post(
            "/api/v1/auth/change-password",
            json={"currentPassword": "anything", "newPassword": "s3cret-password"},
        )
        assert response.status_code == 400

    # GIVEN an account created with Google
    # WHEN its owner signs in with Google again
    # THEN the sign-in succeeds without a choice of a role
    async def test_the_account_signs_in_with_google_afterwards(self, signup_started, client):
        await client.post("/api/v1/auth/google/signup", json={"role": "STUDENT"})
        client.cookies.clear()

        response = await client.get("/api/v1/auth/callback/google")

        assert response.headers["location"] == FRONTEND
        assert cookie_attributes(response, "access_token")["value"]

    # GIVEN a sign-up that is already completed
    # WHEN the visitor completes it again with another role
    # THEN the API answers 401, and the account keeps the first role
    async def test_the_google_login_completes_only_one_signup(self, signup_started, client):
        await client.post("/api/v1/auth/google/signup", json={"role": "TUTOR"})

        response = await client.post("/api/v1/auth/google/signup", json={"role": "STUDENT"})

        assert response.status_code == 401
        assert (await client.get("/api/v1/users/me")).json()["data"]["role"] == "TUTOR"

    # GIVEN a visitor who has not signed in with Google
    # WHEN the visitor completes a sign-up
    # THEN the API answers 401, and no account is created
    async def test_refuses_without_a_google_login(self, client):
        response = await client.post("/api/v1/auth/google/signup", json={"role": "TUTOR"})

        assert response.status_code == 401
        assert await count_rows("user") == 0

    # GIVEN a sign-up that waits for a role
    # WHEN the visitor sends a role that does not exist and then a valid one
    # THEN the first answer is 400 without an account, and the second creates it
    async def test_refuses_an_unknown_role_and_lets_the_visitor_retry(self, signup_started, client):
        refused = await client.post("/api/v1/auth/google/signup", json={"role": "ADMIN"})
        users_after_refusal = await count_rows("user")

        retried = await client.post("/api/v1/auth/google/signup", json={"role": "STUDENT"})

        assert (refused.status_code, users_after_refusal) == (400, 0)
        assert retried.status_code == 204

    # GIVEN a database that fails to store the Google connection
    # WHEN the visitor completes the sign-up
    # THEN the API answers 500, and no account is left
    async def test_writes_nothing_when_the_signup_fails_halfway(
        self, signup_started, client, monkeypatch
    ):
        async def boom(self, connection):
            raise RuntimeError("connection store is down")

        monkeypatch.setattr(SqlAlchemyOAuthConnectionRepository, "create", boom)

        response = await client.post("/api/v1/auth/google/signup", json={"role": "TUTOR"})

        assert response.status_code == 500
        assert await count_rows("user") == 0


class TestCallbackLinking:
    # GIVEN an account registered with a password
    # WHEN its owner signs in with a Google account that has another name and a photo
    # THEN they are in that account and its name and missing photo stay
    async def test_links_to_a_password_account_and_keeps_its_profile(
        self, google_returns, client, registered, info
    ):
        google_returns(
            info.model_copy(update={"email": registered["email"], "full_name": "Ada King"})
        )

        await client.get("/api/v1/auth/callback/google")

        me = (await client.get("/api/v1/users/me")).json()["data"]
        assert (me["email"], me["fullName"], me["photoUrl"]) == (
            registered["email"],
            "Ada Lovelace",
            None,
        )

    # GIVEN a registered user and a Google account with the same address in upper case
    # WHEN the user signs in with Google
    # THEN the user is in the account that was registered before
    async def test_links_to_an_account_registered_in_another_case(
        self, google_returns, client, registered, info
    ):
        google_returns(info.model_copy(update={"email": registered["email"].upper()}))

        await client.get("/api/v1/auth/callback/google")

        me = await client.get("/api/v1/users/me")
        assert me.status_code == 200
        assert me.json()["data"]["email"] == registered["email"]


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
        connected = await client.get("/api/v1/integrations/GOOGLE/callback")
        assert connected.headers["location"].endswith("connected=GOOGLE")
        session = {
            "user_id": (await client.get("/api/v1/users/me")).json()["data"]["id"],
            "refresh_token": client.cookies.get("refresh_token"),
        }
        client.cookies.clear()
        return integration_consent_started | session

    @pytest.fixture
    def owner_signs_in(self, stranger, google_returns, client, info):
        async def sign_in():
            google_returns(
                info.model_copy(update={"email": stranger["email"], "refresh_token": None})
            )
            return await client.get("/api/v1/auth/callback/google")

        return sign_in

    @pytest.fixture
    async def taken_back(self, owner_signs_in):
        return await owner_signs_in()

    @pytest.fixture
    def stranger_signs_in(self, stranger, google_returns, stranger_google, client):
        async def sign_in():
            google_returns(stranger_google)
            return await client.get("/api/v1/auth/callback/google")

        return sign_in

    # GIVEN an account that a stranger registered under the address of the owner
    # WHEN the owner signs in with Google
    # THEN they are in that same account
    async def test_the_owner_is_signed_into_the_account(self, stranger, taken_back, client):
        me = await client.get("/api/v1/users/me")

        assert taken_back.headers["location"] == FRONTEND
        assert me.json()["data"]["id"] == stranger["user_id"]

    # GIVEN an owner who took the account back with Google
    # WHEN their browser refreshes the session
    # THEN it gets a new pair of tokens
    async def test_the_session_of_the_owner_can_be_refreshed(self, taken_back, client):
        response = await client.post("/api/v1/auth/refresh")

        assert response.status_code == 204
        assert cookie_attributes(response, "refresh_token")["value"]

    # GIVEN an account the owner took back with Google
    # WHEN the stranger logs in with the password they registered with
    # THEN the API answers 401 as for any wrong password
    async def test_the_password_of_the_stranger_is_rejected(self, stranger, taken_back, client):
        response = await client.post(
            "/api/v1/auth/login",
            json={"email": stranger["email"], "password": stranger["password"]},
        )

        assert response.status_code == 401
        assert response.json()["message"] == "Invalid email or password"

    # GIVEN an account the owner took back with Google
    # WHEN the stranger refreshes the session they opened before
    # THEN the API answers 401 because the token is revoked
    async def test_the_session_of_the_stranger_cannot_be_refreshed(
        self, stranger, taken_back, client
    ):
        client.cookies.clear()
        client.cookies.set("refresh_token", stranger["refresh_token"], path="/api/v1/auth")

        response = await client.post("/api/v1/auth/refresh")

        assert response.status_code == 401
        assert response.json()["message"] == "Token has been revoked"

    # GIVEN an account the owner took back with another Google account
    # WHEN the stranger signs in with the Google account they had connected
    # THEN they are asked to choose a role for a new account and get no session
    async def test_the_google_account_of_the_stranger_no_longer_opens_the_account(
        self, taken_back, google_returns, stranger_google, client
    ):
        client.cookies.clear()
        google_returns(stranger_google)

        response = await client.get("/api/v1/auth/callback/google")

        assert response.headers["location"] == ROLE_PICKER
        assert "access_token" not in response.headers.get("set-cookie", "")

    # GIVEN a stranger who had connected their Google account with Meet
    # WHEN the owner takes the account back and opens the integrations
    # THEN they see their own Google account and every permission is off
    async def test_the_integrations_show_the_google_account_of_the_owner_without_permissions(
        self, stranger, taken_back, client
    ):
        response = await client.get("/api/v1/integrations")

        assert response.status_code == 200
        [google] = [item for item in response.json()["data"] if item["provider"] == "GOOGLE"]
        assert (google["connected"], google["accountEmail"]) == (True, stranger["email"])
        assert [item["enabled"] for item in google["permissions"]] == [False, False]

    # GIVEN a stranger whose Google refresh token was stored with the account
    # WHEN the owner takes the account back and Google sends no refresh token for them
    # THEN the account has one Google row and no refresh token in it
    async def test_the_only_google_row_keeps_no_refresh_token_of_the_stranger(self, taken_back):
        assert await google_rows() == [("108371829371", None)]

    # GIVEN an owner who took the account back and has no password
    # WHEN they follow the link of the password reset
    # THEN they can log in with the password they chose
    async def test_the_owner_sets_their_own_password_through_the_reset(
        self, stranger, taken_back, client, email_sender
    ):
        await client.post("/api/v1/auth/password-reset/request", json={"email": stranger["email"]})
        await email_sender.deliver()
        [message] = email_sender.messages
        token = re.search(r"/reset-password/([A-Za-z0-9_.-]+)", message.text)
        chosen = {"email": stranger["email"], "password": "0wner-password"}

        reset = await client.post(
            "/api/v1/auth/password-reset/confirm",
            json={"token": token.group(1), "newPassword": chosen["password"]},
        )

        assert reset.status_code == 204
        assert (await client.post("/api/v1/auth/login", json=chosen)).status_code == 204

    # GIVEN the owner signing in with Google to take the account back
    # WHEN the stranger changes the password after that sign-in has read the account
    # THEN neither the new password nor the session opened by the change works
    async def test_a_password_change_of_the_stranger_does_not_survive_the_sign_in_of_the_owner(
        self, stranger, owner_signs_in, client, sign_in_elsewhere, interrupt
    ):
        elsewhere = await sign_in_elsewhere(stranger)
        changed = []

        async def change_password():
            changed.append(
                await client.post(
                    "/api/v1/auth/change-password",
                    json={
                        "currentPassword": stranger["password"],
                        "newPassword": "n3w-password",
                    },
                    headers=elsewhere,
                )
            )

        interrupt(SqlAlchemyUserRepository, "get_by_email", change_password)

        assert (await owner_signs_in()).headers["location"] == FRONTEND

        client.cookies = changed[0].cookies
        assert (await client.post("/api/v1/auth/refresh")).status_code == 401
        login = {"email": stranger["email"], "password": "n3w-password"}
        assert (await client.post("/api/v1/auth/login", json=login)).status_code == 401

    # GIVEN the owner signing in with Google for the first time
    # WHEN the profile is saved after that sign-in has read the account
    # THEN the saved profile stays
    async def test_the_sign_in_of_the_owner_keeps_a_profile_saved_meanwhile(
        self, stranger, owner_signs_in, client, sign_in_elsewhere, interrupt
    ):
        elsewhere = await sign_in_elsewhere(stranger)
        interrupt(
            SqlAlchemyUserRepository,
            "get_by_email",
            lambda: client.put(
                "/api/v1/users/me", json={"bio": "Mathematician"}, headers=elsewhere
            ),
        )

        await owner_signs_in()

        assert (await client.get("/api/v1/users/me")).json()["data"]["bio"] == "Mathematician"

    # GIVEN the owner replacing the Google account of the stranger, not committed yet
    # WHEN the stranger signs in with the Google account that is being replaced
    # THEN they are asked to choose a role and the row keeps the account of the owner
    async def test_a_sign_in_of_the_stranger_in_flight_does_not_bring_their_account_back(
        self, owner_signs_in, stranger_signs_in, overlap
    ):
        owner, late = await overlap(owner_signs_in, stranger_signs_in)

        assert owner.headers["location"] == FRONTEND
        assert late.headers["location"] == ROLE_PICKER
        assert "access_token" not in late.headers.get("set-cookie", "")
        assert await google_rows() == [("108371829371", None)]

    # GIVEN a sign-in of the stranger that holds their Google row but not yet the user row
    # WHEN the owner signs in with their own Google account
    # THEN both answers arrive, the row is of the owner and the session of the stranger is over
    async def test_the_owner_waits_for_a_sign_in_of_the_stranger_and_then_replaces_it(
        self, owner_signs_in, stranger_signs_in, client, overlap
    ):
        late, owner = await overlap(
            stranger_signs_in,
            owner_signs_in,
            at=(SqlAlchemyUserRepository, "get_by_id"),
            before=False,
        )

        assert (late.headers["location"], owner.headers["location"]) == (FRONTEND, FRONTEND)
        assert await google_rows() == [("108371829371", None)]
        client.cookies = late.cookies
        assert (await client.post("/api/v1/auth/refresh")).status_code == 401

    # GIVEN the owner replacing the Google account of the stranger, not committed yet
    # WHEN the stranger finishes connecting the replaced account in the settings again
    # THEN the settings show the account conflict and the row keeps the account of the owner
    async def test_a_reconnection_of_the_stranger_in_flight_does_not_bring_their_account_back(
        self,
        app,
        stranger,
        stranger_google,
        owner_signs_in,
        google_returns,
        client,
        overlap,
        sign_in_elsewhere,
    ):
        del app.dependency_overrides[get_google_oauth_client]
        await client.get(
            "/api/v1/integrations/GOOGLE/connect", headers=await sign_in_elsewhere(stranger)
        )

        async def reconnect():
            google_returns(stranger_google)
            return await client.get("/api/v1/integrations/GOOGLE/callback")

        _, reconnected = await overlap(owner_signs_in, reconnect)

        assert reconnected.headers["location"].endswith("error=account_conflict")
        assert await google_rows() == [("108371829371", None)]

    # GIVEN the owner replacing the Google account of the stranger, not committed yet
    # WHEN the stranger disables the Meet permission of the replaced account
    # THEN there is nothing to disable and the row keeps the account of the owner
    async def test_a_permission_disabled_in_flight_does_not_bring_the_stranger_back(
        self, stranger, owner_signs_in, client, overlap, sign_in_elsewhere
    ):
        elsewhere = await sign_in_elsewhere(stranger)

        _, disabled = await overlap(
            owner_signs_in,
            lambda: client.delete(
                "/api/v1/integrations/GOOGLE/permissions/MEET", headers=elsewhere
            ),
        )

        assert disabled.status_code == 204
        assert await google_rows() == [("108371829371", None)]


class TestCallbackFailure:
    # GIVEN Google returning an error or a profile that cannot be trusted
    # WHEN the visitor is sent back to the API
    # THEN the frontend shows an error, and the visitor is not signed in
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

        response = await client.get("/api/v1/auth/callback/google")

        assert response.status_code == 302
        assert response.headers["location"] == f"{FRONTEND}?error=oauth_failed"
        assert "access_token" not in response.headers.get("set-cookie", "")
        assert (await client.get("/api/v1/users/me")).status_code == 401

    # GIVEN a user who signed up with Google and deactivated the account
    # WHEN the user signs in with Google
    # THEN the frontend shows an error
    async def test_refuses_a_deactivated_account(self, google_account, client):
        await client.get("/api/v1/auth/callback/google")
        await client.delete("/api/v1/users/me")
        client.cookies.clear()

        response = await client.get("/api/v1/auth/callback/google")

        assert response.headers["location"] == f"{FRONTEND}?error=oauth_failed"

    # GIVEN a deactivated account with a password and no Google account
    # WHEN somebody signs in with a Google account of the same address
    # THEN they are refused and neither the account nor its connections change
    async def test_leaves_a_deactivated_password_account_as_it_was(
        self, google_returns, client, signed_in, info
    ):
        await client.delete("/api/v1/users/me")
        client.cookies.clear()
        before = await stored_account()
        google_returns(info.model_copy(update={"email": signed_in["email"]}))

        response = await client.get("/api/v1/auth/callback/google")

        assert response.headers["location"] == f"{FRONTEND}?error=oauth_failed"
        assert await stored_account() == before
        assert await count_rows("oauth_connection") == 0

    # GIVEN a first Google sign-in to an account with a password
    # WHEN the account is deactivated after that sign-in has read it
    # THEN the sign-in is refused, the account stays deactivated and Google is not linked
    async def test_an_account_deactivated_during_the_sign_in_stays_as_it_was(
        self, google_returns, client, signed_in, info, interrupt
    ):
        deactivated = []

        async def deactivate():
            deactivated.append(await client.delete("/api/v1/users/me"))
            deactivated.append(await stored_account())

        google_returns(info.model_copy(update={"email": signed_in["email"]}))
        interrupt(SqlAlchemyUserRepository, "get_by_email", deactivate)

        response = await client.get("/api/v1/auth/callback/google")

        assert response.headers["location"] == f"{FRONTEND}?error=oauth_failed"
        assert deactivated[0].status_code == 204
        assert await stored_account() == deactivated[1]
        assert await count_rows("oauth_connection") == 0

    # GIVEN a visitor who started to sign in with Google
    # WHEN the visitor declines the consent
    # THEN the frontend shows that it was cancelled
    async def test_tells_the_frontend_the_visitor_declined(self, google_returns, client):
        google_returns(OAuthError(error="access_denied"))

        response = await client.get("/api/v1/auth/callback/google")

        assert response.headers["location"] == f"{FRONTEND}?error=cancelled"
