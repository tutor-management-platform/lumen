import logging
import re

import pytest
import sqlalchemy as sa

from lumen.core.db.session import get_engine
from lumen.core.google import GoogleClient
from lumen.identity.infrastructure.repositories import SqlAlchemyUserRepository
from lumen.identity.infrastructure.security import Argon2PasswordHasher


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


async def refresh_with(client, token: str):
    client.cookies.clear()
    client.cookies.set("refresh_token", token, path="/api/v1/auth")
    response = await client.post("/api/v1/auth/refresh")
    assert response.request.headers["cookie"] == f"refresh_token={token}"
    return response


class TestRegister:
    # GIVEN an email address that is not registered
    # WHEN a tutor registers with it
    # THEN the API answers 201 without a body
    async def test_creates_the_account(self, client, credentials):
        response = await client.post(
            "/api/v1/auth/register",
            json=credentials | {"fullName": "Ada Lovelace", "role": "TUTOR"},
        )

        assert response.status_code == 201
        assert response.content == b""

    # GIVEN an email address that is already registered
    # WHEN somebody registers with it again
    # THEN the API answers 409
    async def test_rejects_an_email_already_taken(self, client, registered):
        response = await client.post(
            "/api/v1/auth/register",
            json=registered | {"fullName": "Ada King", "role": "STUDENT"},
        )

        assert response.status_code == 409

    # GIVEN an email address that is already registered, found by the check or only by the database
    # WHEN somebody registers with it again
    # THEN the API answers 409, and the log tells about it without the address and the hash
    @pytest.mark.parametrize(
        ("found_by_the_check", "record"),
        [
            (True, "Already exists: User"),
            (False, "SQLSTATE 23505, constraint uq_user_lower_email"),
        ],
    )
    async def test_does_not_log_the_email_and_the_hash(
        self, client, registered, monkeypatch, caplog, found_by_the_check, record
    ):
        async def exists_by_email(*_):
            return found_by_the_check

        monkeypatch.setattr(SqlAlchemyUserRepository, "exists_by_email", exists_by_email)

        with caplog.at_level(logging.INFO):
            response = await client.post(
                "/api/v1/auth/register",
                json=registered | {"fullName": "Ada King", "role": "STUDENT"},
            )

        assert response.status_code == 409
        assert record in caplog.text
        assert registered["email"] not in caplog.text
        assert "$argon2" not in caplog.text

    # GIVEN a password that is too short
    # WHEN a tutor registers with it
    # THEN the API answers 400 and names the password
    async def test_rejects_a_password_too_short(self, client, credentials):
        response = await client.post(
            "/api/v1/auth/register",
            json=credentials | {"password": "short", "fullName": "Ada", "role": "TUTOR"},
        )

        assert response.status_code == 400
        assert [error["field"] for error in response.json()["errors"]] == ["password"]


class TestLogin:
    # GIVEN a registered user
    # WHEN the user logs in
    # THEN both tokens are set as HTTP-only cookies with their own lifetime and path
    async def test_sets_http_only_session_cookies(self, client, registered, settings):
        response = await client.post("/api/v1/auth/login", json=registered)

        cookies = {
            name: cookie_attributes(response, name) for name in ("access_token", "refresh_token")
        }
        assert response.status_code == 204
        assert all(attributes.pop("value") for attributes in cookies.values())
        assert cookies == {
            "access_token": {
                "httponly": "",
                "max-age": str(settings.cookie_access_token_max_age),
                "path": "/",
                "samesite": "lax",
            },
            "refresh_token": {
                "httponly": "",
                "max-age": str(settings.cookie_refresh_token_max_age),
                "path": "/api/v1/auth",
                "samesite": "lax",
            },
        }

    # GIVEN a registered user
    # WHEN the user logs in with the address in mixed case
    # THEN the API answers 204
    async def test_accepts_the_email_in_any_case(self, client, registered):
        response = await client.post(
            "/api/v1/auth/login", json=registered | {"email": "ADA@Lumen.io"}
        )

        assert response.status_code == 204

    # GIVEN a registered user
    # WHEN somebody logs in with a wrong password and with an unknown address
    # THEN both answers are the same 401
    async def test_answers_a_wrong_password_and_an_unknown_email_alike(self, client, registered):
        wrong = await client.post(
            "/api/v1/auth/login", json=registered | {"password": "not-the-password"}
        )
        unknown = await client.post(
            "/api/v1/auth/login", json=registered | {"email": "ghost@lumen.io"}
        )

        assert (wrong.status_code, wrong.json()["message"]) == (401, "Invalid email or password")
        assert (unknown.status_code, unknown.json()["message"]) == (
            401,
            "Invalid email or password",
        )


class TestRefresh:
    # GIVEN a signed-in user
    # WHEN the session is refreshed
    # THEN the API sets a new pair of tokens
    async def test_hands_out_a_new_pair(self, client, signed_in):
        response = await client.post("/api/v1/auth/refresh")

        assert response.status_code == 204
        assert cookie_attributes(response, "access_token")["value"]
        assert cookie_attributes(response, "refresh_token")["value"]

    # GIVEN a visitor without a refresh cookie
    # WHEN the session is refreshed
    # THEN the API answers 400
    async def test_rejects_a_request_without_the_cookie(self, client):
        response = await client.post("/api/v1/auth/refresh")

        assert response.status_code == 400

    # GIVEN a refresh cookie that is empty or that the API did not issue
    # WHEN the session is refreshed
    # THEN the API answers 401
    @pytest.mark.parametrize("token", ["", "not.a.token"])
    async def test_rejects_a_token_that_is_not_ours(self, client, token):
        client.cookies.set("refresh_token", token, path="/api/v1/auth")

        response = await client.post("/api/v1/auth/refresh")

        assert response.status_code == 401

    # GIVEN a signed-in user
    # WHEN the session is refreshed with the access token instead of the refresh token
    # THEN the API answers 401
    async def test_rejects_an_access_token_used_as_a_refresh_token(self, client, signed_in):
        client.cookies.set("refresh_token", client.cookies.get("access_token"), path="/api/v1/auth")

        response = await client.post("/api/v1/auth/refresh")

        assert response.status_code == 401


class TestChangePassword:
    async def change(self, client, current_password: str):
        return await client.post(
            "/api/v1/auth/change-password",
            json={"currentPassword": current_password, "newPassword": "n3w-password"},
        )

    # GIVEN a signed-in user
    # WHEN the password is changed
    # THEN the old password no longer signs in, and the new one does
    async def test_swaps_the_password_and_retires_the_old_one(self, client, signed_in):
        response = await client.post(
            "/api/v1/auth/change-password",
            json={"currentPassword": signed_in["password"], "newPassword": "n3w-password"},
        )

        assert response.status_code == 204
        assert (await client.post("/api/v1/auth/login", json=signed_in)).status_code == 401
        assert (
            await client.post("/api/v1/auth/login", json=signed_in | {"password": "n3w-password"})
        ).status_code == 204

    # GIVEN a signed-in user
    # WHEN the password is changed with a wrong current one
    # THEN the API answers 400 and says that the current password is incorrect, with no field errors
    async def test_rejects_a_wrong_current_password(self, client, signed_in):
        response = await client.post(
            "/api/v1/auth/change-password",
            json={"currentPassword": "not-the-password", "newPassword": "n3w-password"},
        )

        assert response.status_code == 400
        assert response.json()["message"] == "Current password is incorrect"
        assert "errors" not in response.json()

    # GIVEN a session opened before a password change and another before a password reset
    # WHEN each of them is refreshed afterwards
    # THEN both get the same 401 about a revoked token
    async def test_ends_older_sessions_with_the_same_answer_as_a_reset(
        self, client, signed_in, email_sender
    ):
        before_change = client.cookies["refresh_token"]
        changed = await self.change(client, signed_in["password"])
        after_change = await refresh_with(client, before_change)

        await client.post("/api/v1/auth/password-reset/request", json={"email": signed_in["email"]})
        await client.post(
            "/api/v1/auth/password-reset/confirm",
            json={
                "token": await reset_token(email_sender, signed_in["email"]),
                "newPassword": "an0ther-password",
            },
        )
        after_reset = await refresh_with(client, changed.cookies["refresh_token"])

        assert [
            (response.status_code, response.json()["message"])
            for response in (after_change, after_reset)
        ] == [(401, "Token has been revoked")] * 2

    # GIVEN a signed-in user
    # WHEN the password is changed
    # THEN the cookies of the response alone are enough to refresh and to read the profile
    async def test_keeps_the_session_that_changed_the_password(self, client, signed_in):
        response = await self.change(client, signed_in["password"])

        assert (response.status_code, response.content) == (204, b"")
        client.cookies = response.cookies
        assert (await client.get("/api/v1/users/me")).json()["data"]["email"] == signed_in["email"]
        assert (await client.post("/api/v1/auth/refresh")).status_code == 204

    # GIVEN the cookies a login sets
    # WHEN the password is changed
    # THEN the response sets the same cookies with the same attributes
    async def test_sets_the_cookies_of_a_login(self, client, registered):
        login = await client.post("/api/v1/auth/login", json=registered)

        response = await self.change(client, registered["password"])

        for name in ("access_token", "refresh_token"):
            assert cookie_attributes(response, name) | {"value": ""} == (
                cookie_attributes(login, name) | {"value": ""}
            )

    # GIVEN a signed-in user who mistypes the current password
    # WHEN the password is changed
    # THEN no cookies are set, the open session refreshes and the old password still works
    async def test_a_wrong_current_password_leaves_the_session_alone(self, client, signed_in):
        opened = client.cookies["refresh_token"]

        response = await self.change(client, "not-the-password")

        assert response.status_code == 400
        assert response.headers.get_list("set-cookie") == []
        assert (await refresh_with(client, opened)).status_code == 204
        assert (await client.post("/api/v1/auth/login", json=signed_in)).status_code == 204

    # GIVEN a user signed in with Google who never had a password
    # WHEN the password is changed
    # THEN the change is refused, no cookies are set and the open session refreshes
    async def test_an_account_without_a_password_keeps_its_session(self, client, google_account):
        await client.get("/api/v1/auth/callback/google")
        opened = client.cookies["refresh_token"]

        response = await self.change(client, "s3cret-password")

        assert response.status_code == 400
        assert response.json()["message"] == "OAuth-only accounts cannot change password"
        assert response.headers.get_list("set-cookie") == []
        assert (await refresh_with(client, opened)).status_code == 204

    # GIVEN a user who deactivated the account and still has a live access token
    # WHEN the password is changed
    # THEN the answer is the one of a login to that account and no cookies are set
    async def test_a_deactivated_account_gets_no_new_session(self, client, signed_in):
        await client.delete("/api/v1/users/me")

        response = await self.change(client, signed_in["password"])

        assert (response.status_code, response.json()["message"]) == (401, "Account is deactivated")
        assert response.headers.get_list("set-cookie") == []

    # GIVEN a first Google sign-in that removes the password and is not committed yet
    # WHEN the password is changed with the old one
    # THEN the change is refused and the new password does not sign in
    async def test_is_refused_after_waiting_for_the_google_sign_in_of_the_owner(
        self, client, signed_in, google_returns, info, overlap
    ):
        google_returns(info.model_copy(update={"email": signed_in["email"]}))

        _, changed = await overlap(
            lambda: client.get("/api/v1/auth/callback/google"),
            lambda: self.change(client, signed_in["password"]),
        )

        assert changed.status_code == 400
        assert changed.json()["message"] == "OAuth-only accounts cannot change password"
        login = await client.post(
            "/api/v1/auth/login", json=signed_in | {"password": "n3w-password"}
        )
        assert login.status_code == 401


class TestLogout:
    # GIVEN a signed-in user
    # WHEN the user logs out
    # THEN both cookies are expired, and the profile answers 401
    async def test_expires_both_cookies_and_leaves_the_client_signed_out(self, client, signed_in):
        response = await client.post("/api/v1/auth/logout")

        assert response.status_code == 204
        assert cookie_attributes(response, "access_token")["max-age"] == "0"
        assert cookie_attributes(response, "refresh_token")["max-age"] == "0"
        assert (await client.get("/api/v1/users/me")).status_code == 401

    # GIVEN a visitor who is not signed in
    # WHEN the visitor logs out
    # THEN the API answers 204
    async def test_needs_no_session_of_its_own(self, client):
        assert (await client.post("/api/v1/auth/logout")).status_code == 204


async def reset_token(email_sender, email: str) -> str:
    await email_sender.deliver()
    for message in reversed(email_sender.messages):
        if message.to == email:
            match = re.search(r"/reset-password/([A-Za-z0-9_.-]+)", message.text)
            assert match is not None
            return match.group(1)
    raise AssertionError(f"no email was sent to {email}")


@pytest.fixture
async def reset_link(client, registered, email_sender) -> str:
    await client.post("/api/v1/auth/password-reset/request", json={"email": registered["email"]})
    return await reset_token(email_sender, registered["email"])


class TestPasswordResetRequest:
    # GIVEN a registered user
    # WHEN a password reset is requested for the known address and for an unknown one
    # THEN both answers are the same 202
    async def test_answers_a_known_and_an_unknown_email_the_same_way(self, client, registered):
        known = await client.post(
            "/api/v1/auth/password-reset/request", json={"email": registered["email"]}
        )
        unknown = await client.post(
            "/api/v1/auth/password-reset/request", json={"email": "ghost@lumen.io"}
        )

        assert (known.status_code, known.content) == (202, b"")
        assert (unknown.status_code, unknown.content) == (known.status_code, known.content)

    # GIVEN a registered user
    # WHEN a password reset is requested for the address
    # THEN an email with a link to the reset page is sent to it
    async def test_emails_a_link_to_the_reset_page(self, client, registered, email_sender):
        await client.post(
            "/api/v1/auth/password-reset/request", json={"email": registered["email"]}
        )
        await email_sender.deliver()

        [message] = email_sender.messages
        assert message.to == "ada@lumen.io"
        assert message.subject == "Reset your Lumen password"
        assert "http://localhost:5173/reset-password/" in message.text

    # GIVEN an address without an account
    # WHEN a password reset is requested for it
    # THEN no email is sent
    async def test_sends_nothing_for_an_unknown_email(self, client, email_sender):
        await client.post("/api/v1/auth/password-reset/request", json={"email": "ghost@lumen.io"})
        await email_sender.deliver()

        assert email_sender.messages == []

    # GIVEN a deactivated account
    # WHEN a password reset is requested for its address
    # THEN the API answers 202, and no email is sent
    async def test_sends_nothing_to_a_deactivated_account(self, client, signed_in, email_sender):
        await client.delete("/api/v1/users/me")

        response = await client.post(
            "/api/v1/auth/password-reset/request", json={"email": signed_in["email"]}
        )
        await email_sender.deliver()

        assert response.status_code == 202
        assert email_sender.messages == []

    # GIVEN an email service that fails
    # WHEN a password reset is requested
    # THEN the API still answers 202
    async def test_accepts_the_request_when_the_email_cannot_be_sent(
        self, client, registered, email_sender
    ):
        email_sender.fail = True

        response = await client.post(
            "/api/v1/auth/password-reset/request", json={"email": registered["email"]}
        )

        assert response.status_code == 202

    # GIVEN a registered user
    # WHEN a password reset is requested twice before the outbox is processed
    # THEN only one email is sent
    async def test_a_second_request_before_delivery_sends_one_email(
        self, client, registered, email_sender
    ):
        for _ in range(2):
            await client.post(
                "/api/v1/auth/password-reset/request", json={"email": registered["email"]}
            )

        await email_sender.deliver()

        assert [message.to for message in email_sender.messages] == ["ada@lumen.io"]

    # GIVEN a registered user
    # WHEN a password reset is requested
    # THEN the message in the outbox carries neither the token nor the text of the email
    async def test_queues_no_token_and_no_body(self, client, registered):
        await client.post(
            "/api/v1/auth/password-reset/request", json={"email": registered["email"]}
        )

        async with get_engine().begin() as connection:
            payload = (await connection.execute(sa.text("SELECT payload::text FROM outbox"))).one()

        assert payload == ("{}",)


class TestPasswordResetConfirm:
    async def confirm(self, client, token: str, password: str):
        return await client.post(
            "/api/v1/auth/password-reset/confirm", json={"token": token, "newPassword": password}
        )

    # GIVEN a valid reset link
    # WHEN a new password is set through it
    # THEN only the new password signs in, and no session is opened
    async def test_sets_the_new_password_without_opening_a_session(
        self, client, registered, reset_link
    ):
        response = await self.confirm(client, reset_link, "n3w-password")

        assert response.status_code == 204
        assert response.headers.get_list("set-cookie") == []
        assert (await client.post("/api/v1/auth/login", json=registered)).status_code == 401
        assert (
            await client.post("/api/v1/auth/login", json=registered | {"password": "n3w-password"})
        ).status_code == 204

    # GIVEN a reset link that was already used
    # WHEN it is used again
    # THEN the API answers 400 and says that the link is invalid or has expired
    async def test_works_only_once(self, client, reset_link):
        await self.confirm(client, reset_link, "n3w-password")

        response = await self.confirm(client, reset_link, "an0ther-password")

        assert response.status_code == 400
        assert response.json()["message"] == "The reset link is invalid or has expired"

    # GIVEN a reset link sent before the user changed the password in the settings
    # WHEN the link is used
    # THEN it is refused and the password set in the settings still works
    async def test_rejects_a_link_sent_before_a_password_change(
        self, client, signed_in, reset_link
    ):
        await client.post(
            "/api/v1/auth/change-password",
            json={"currentPassword": signed_in["password"], "newPassword": "n3w-password"},
        )

        response = await self.confirm(client, reset_link, "an0ther-password")

        assert response.status_code == 400
        assert response.json()["message"] == "The reset link is invalid or has expired"
        assert (
            await client.post("/api/v1/auth/login", json=signed_in | {"password": "n3w-password"})
        ).status_code == 204

    # GIVEN a session opened before a password reset
    # WHEN the password is reset and the session is refreshed
    # THEN the API answers 401
    async def test_ends_the_sessions_opened_before_the_reset(self, client, signed_in, email_sender):
        await client.post("/api/v1/auth/password-reset/request", json={"email": signed_in["email"]})
        await self.confirm(
            client, await reset_token(email_sender, signed_in["email"]), "n3w-password"
        )

        response = await client.post("/api/v1/auth/refresh")

        assert response.status_code == 401

    # GIVEN a session opened after a password reset
    # WHEN it is refreshed
    # THEN the API answers 204
    async def test_keeps_sessions_opened_after_the_reset(self, client, registered, reset_link):
        await self.confirm(client, reset_link, "n3w-password")
        await client.post("/api/v1/auth/login", json=registered | {"password": "n3w-password"})

        assert (await client.post("/api/v1/auth/refresh")).status_code == 204

    # GIVEN a text that is not a token, or an access token
    # WHEN it is used as a reset link
    # THEN the API answers 400 and says that the link is invalid or has expired
    @pytest.mark.parametrize("kind", ["not-ours", "access-token"])
    async def test_rejects_a_token_that_is_not_a_reset_link(self, client, signed_in, kind):
        token = "not.a.token" if kind == "not-ours" else client.cookies.get("access_token")

        response = await self.confirm(client, token, "n3w-password")

        assert response.status_code == 400
        assert response.json()["message"] == "The reset link is invalid or has expired"

    # GIVEN a valid reset link
    # WHEN a password that is too short is set through it
    # THEN the API answers 400 and names the new password
    async def test_rejects_a_password_too_short(self, client, reset_link):
        response = await self.confirm(client, reset_link, "short")

        assert response.status_code == 400
        assert [error["field"] for error in response.json()["errors"]] == ["newPassword"]

    # GIVEN a login that has already checked the old password
    # WHEN a password reset commits before that login is saved
    # THEN only the new password signs in and the session of that login cannot be refreshed
    async def test_a_login_in_flight_does_not_bring_the_old_password_back(
        self, client, registered, reset_link, interrupt
    ):
        interrupt(
            Argon2PasswordHasher,
            "verify",
            lambda: self.confirm(client, reset_link, "n3w-password"),
        )

        login = await client.post("/api/v1/auth/login", json=registered)

        refreshed = await refresh_with(client, login.cookies["refresh_token"])
        old = await client.post("/api/v1/auth/login", json=registered)
        new = await client.post(
            "/api/v1/auth/login", json=registered | {"password": "n3w-password"}
        )
        assert (refreshed.status_code, old.status_code, new.status_code) == (401, 401, 204)


class TestPasswordResetForGoogleAccount:
    async def reset(self, client, email_sender) -> None:
        await client.post("/api/v1/auth/password-reset/request", json={"email": "ada@gmail.com"})
        response = await client.post(
            "/api/v1/auth/password-reset/confirm",
            json={
                "token": await reset_token(email_sender, "ada@gmail.com"),
                "newPassword": "n3w-password",
            },
        )
        assert response.status_code == 204

    # GIVEN a user who signed up with Google and has no password
    # WHEN the user sets a password through a reset
    # THEN Google and the password sign in to the same account
    async def test_adds_a_password_and_both_ways_sign_into_the_same_account(
        self, client, google_account, email_sender
    ):
        await self.reset(client, email_sender)
        via_google = await client.get("/api/v1/auth/callback/google")
        google_id = (await client.get("/api/v1/users/me")).json()["data"]["id"]
        client.cookies.clear()
        login = await client.post(
            "/api/v1/auth/login", json={"email": "ada@gmail.com", "password": "n3w-password"}
        )

        assert via_google.status_code == 302
        assert cookie_attributes(via_google, "access_token")["value"]
        assert login.status_code == 204
        assert (await client.get("/api/v1/users/me")).json()["data"]["id"] == google_id

    # GIVEN a Google user with a password whose Google sign-in is in flight
    # WHEN the password is changed on another device before that sign-in is saved
    # THEN the new password signs in and the old one is refused
    async def test_a_google_sign_in_in_flight_does_not_bring_the_old_password_back(
        self, client, google_account, email_sender, sign_in_elsewhere, interrupt
    ):
        await self.reset(client, email_sender)
        old = {"email": "ada@gmail.com", "password": "n3w-password"}
        elsewhere = await sign_in_elsewhere(old)
        interrupt(
            SqlAlchemyUserRepository,
            "get_by_id",
            lambda: client.post(
                "/api/v1/auth/change-password",
                json={"currentPassword": "n3w-password", "newPassword": "an0ther-password"},
                headers=elsewhere,
            ),
        )

        await client.get("/api/v1/auth/callback/google")

        new = old | {"password": "an0ther-password"}
        assert (await client.post("/api/v1/auth/login", json=new)).status_code == 204
        assert (await client.post("/api/v1/auth/login", json=old)).status_code == 401

    # GIVEN a Google sign-up that is still downloading the photo of the new account
    # WHEN the owner sets a password through a reset before the photo is saved
    # THEN the password signs in and the profile shows the photo
    async def test_a_photo_import_in_flight_does_not_remove_the_new_password(
        self, client, google_returns, email_sender, interrupt
    ):
        google_returns()
        await client.get("/api/v1/auth/callback/google")
        interrupt(GoogleClient, "download_photo", lambda: self.reset(client, email_sender))

        await client.post("/api/v1/auth/google/signup", json={"role": "TUTOR"})

        client.cookies.clear()
        login = await client.post(
            "/api/v1/auth/login", json={"email": "ada@gmail.com", "password": "n3w-password"}
        )
        assert login.status_code == 204
        assert (await client.get("/api/v1/users/me")).json()["data"]["photoUrl"] is not None


LOGIN_LIMIT = 5
REGISTER_LIMIT = 10
REFRESH_LIMIT = 30
RESET_REQUEST_LIMIT = 5
RESET_CONFIRM_LIMIT = 10


def from_ip(ip: str) -> dict[str, str]:
    return {"X-Forwarded-For": ip}


class TestLoginRateLimit:
    async def login(self, client, credentials, times, headers=None):
        for _ in range(times):
            await client.post("/api/v1/auth/login", json=credentials, headers=headers)

    # GIVEN a user who has used up the login attempts with a wrong password
    # WHEN the user logs in with the right one
    # THEN the API answers 429 and says when to try again
    async def test_throttles_after_the_limit(self, client, registered):
        await self.login(client, registered | {"password": "not-the-password"}, LOGIN_LIMIT)

        response = await client.post("/api/v1/auth/login", json=registered)

        assert response.status_code == 429
        assert set(response.json()) == {"status", "message", "timestamp"}
        assert 0 < int(response.headers["retry-after"]) <= 900

    # GIVEN a user who has used up the login attempts with the right password
    # WHEN the user logs in once more
    # THEN the API answers 429
    async def test_counts_successful_logins_too(self, client, registered):
        await self.login(client, registered, LOGIN_LIMIT)

        assert (await client.post("/api/v1/auth/login", json=registered)).status_code == 429

    # GIVEN one address of a client that has used up the login attempts
    # WHEN the same user logs in from another address
    # THEN the API answers 204
    async def test_keeps_addresses_isolated(self, client, registered):
        await self.login(client, registered, LOGIN_LIMIT, headers=from_ip("203.0.113.7"))

        response = await client.post(
            "/api/v1/auth/login", json=registered, headers=from_ip("198.51.100.9")
        )

        assert response.status_code == 204


class TestRegisterRateLimit:
    async def register(self, client, email, headers=None):
        return await client.post(
            "/api/v1/auth/register",
            json={
                "email": email,
                "password": "s3cret-password",
                "fullName": "Ada",
                "role": "TUTOR",
            },
            headers=headers,
        )

    # GIVEN a client that has used up the registrations
    # WHEN it registers one more account
    # THEN the API answers 429 and says when to try again
    async def test_throttles_after_the_limit(self, client):
        for n in range(REGISTER_LIMIT):
            await self.register(client, f"{n}@lumen.io")

        response = await self.register(client, "late@lumen.io")

        assert response.status_code == 429
        assert set(response.json()) == {"status", "message", "timestamp"}
        assert 0 < int(response.headers["retry-after"]) <= 3600

    # GIVEN a client that has used up the registrations with an address already taken
    # WHEN it registers a new account
    # THEN the API answers 429
    async def test_counts_failed_attempts_too(self, client):
        for _ in range(REGISTER_LIMIT):
            await self.register(client, "a@lumen.io")

        assert (await self.register(client, "b@lumen.io")).status_code == 429

    # GIVEN a client that has used up the login attempts
    # WHEN it registers a new account
    # THEN the API answers 201
    async def test_is_independent_of_the_login_limit(self, client, registered):
        await TestLoginRateLimit().login(client, registered, LOGIN_LIMIT)

        assert (await self.register(client, "b@lumen.io")).status_code == 201


class TestRefreshRateLimit:
    # GIVEN a client that has used up the refreshes
    # WHEN it refreshes the session once more
    # THEN the API answers 429 and says when to try again
    async def test_throttles_after_the_limit(self, client, signed_in):
        for _ in range(REFRESH_LIMIT):
            await client.post("/api/v1/auth/refresh")

        response = await client.post("/api/v1/auth/refresh")

        assert response.status_code == 429
        assert set(response.json()) == {"status", "message", "timestamp"}
        assert 0 < int(response.headers["retry-after"]) <= 60


class TestPasswordResetRateLimit:
    # GIVEN a client that has used up the requests for a password reset
    # WHEN it requests one more
    # THEN the API answers 429 and says when to try again
    async def test_throttles_requests_after_the_limit(self, client):
        for _ in range(RESET_REQUEST_LIMIT):
            await client.post("/api/v1/auth/password-reset/request", json={"email": "a@lumen.io"})

        response = await client.post(
            "/api/v1/auth/password-reset/request", json={"email": "a@lumen.io"}
        )

        assert response.status_code == 429
        assert 0 < int(response.headers["retry-after"]) <= 3600

    # GIVEN a client that has used up the attempts to confirm a password reset
    # WHEN it confirms one more
    # THEN the API answers 429 and says when to try again
    async def test_throttles_confirmations_after_the_limit(self, client):
        body = {"token": "not.a.token", "newPassword": "n3w-password"}
        for _ in range(RESET_CONFIRM_LIMIT):
            await client.post("/api/v1/auth/password-reset/confirm", json=body)

        response = await client.post("/api/v1/auth/password-reset/confirm", json=body)

        assert response.status_code == 429
        assert 0 < int(response.headers["retry-after"]) <= 3600
