import re

import pytest
import sqlalchemy as sa

from lumen.core.db.session import get_engine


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


class TestRegister:
    async def test_creates_the_account(self, client, credentials):
        response = await client.post(
            "/api/auth/register",
            json=credentials | {"fullName": "Ada Lovelace", "role": "TUTOR"},
        )

        assert response.status_code == 201
        assert response.content == b""

    async def test_lets_the_new_account_sign_in(self, client, registered):
        assert (await client.post("/api/auth/login", json=registered)).status_code == 204

    async def test_rejects_an_email_already_taken(self, client, registered):
        response = await client.post(
            "/api/auth/register",
            json=registered | {"fullName": "Ada King", "role": "STUDENT"},
        )

        assert response.status_code == 409

    async def test_rejects_an_email_taken_in_another_case(self, client, registered):
        response = await client.post(
            "/api/auth/register",
            json=registered | {"email": "Ada@LUMEN.io", "fullName": "Ada King", "role": "STUDENT"},
        )

        assert response.status_code == 409

    async def test_stores_the_email_in_lower_case(self, client, credentials):
        signup = credentials | {"email": "Ada@Lumen.IO"}
        await client.post(
            "/api/auth/register", json=signup | {"fullName": "Ada Lovelace", "role": "TUTOR"}
        )
        await client.post("/api/auth/login", json=signup)

        assert (await client.get("/api/users/me")).json()["email"] == "ada@lumen.io"

    async def test_rejects_a_password_too_short(self, client, credentials):
        response = await client.post(
            "/api/auth/register",
            json=credentials | {"password": "short", "fullName": "Ada", "role": "TUTOR"},
        )

        assert response.status_code == 400
        assert "password" in response.json()["message"]


class TestLogin:
    async def test_sets_both_cookies(self, client, registered):
        response = await client.post("/api/auth/login", json=registered)

        assert response.status_code == 204
        assert cookie_attributes(response, "access_token")["value"]
        assert cookie_attributes(response, "refresh_token")["value"]

    async def test_keeps_the_cookies_out_of_javascript(self, client, registered):
        response = await client.post("/api/auth/login", json=registered)

        for name in ("access_token", "refresh_token"):
            attributes = cookie_attributes(response, name)
            assert "httponly" in attributes
            assert attributes["samesite"] == "lax"

    async def test_scopes_the_refresh_cookie_to_the_auth_routes(self, client, registered):
        response = await client.post("/api/auth/login", json=registered)

        assert cookie_attributes(response, "access_token")["path"] == "/"
        assert cookie_attributes(response, "refresh_token")["path"] == "/api/auth"

    async def test_keeps_the_java_cookie_lifetimes(self, client, registered):
        response = await client.post("/api/auth/login", json=registered)

        assert cookie_attributes(response, "access_token")["max-age"] == "900"
        assert cookie_attributes(response, "refresh_token")["max-age"] == "604800"

    async def test_accepts_the_email_in_any_case(self, client, registered):
        response = await client.post("/api/auth/login", json=registered | {"email": "ADA@Lumen.io"})

        assert response.status_code == 204

    async def test_rejects_a_wrong_password(self, client, registered):
        response = await client.post(
            "/api/auth/login", json=registered | {"password": "not-the-password"}
        )

        assert response.status_code == 401
        assert response.json()["message"] == "Invalid email or password"

    async def test_rejects_an_unknown_email(self, client, credentials):
        response = await client.post(
            "/api/auth/login", json=credentials | {"email": "ghost@lumen.io"}
        )

        assert response.status_code == 401


class TestRefresh:
    async def test_hands_out_a_new_pair(self, client, signed_in):
        response = await client.post("/api/auth/refresh")

        assert response.status_code == 204
        assert cookie_attributes(response, "access_token")["value"]
        assert cookie_attributes(response, "refresh_token")["value"]

    async def test_rejects_a_request_without_the_cookie(self, client):
        response = await client.post("/api/auth/refresh")

        assert response.status_code == 400

    async def test_rejects_a_token_that_is_not_ours(self, client):
        client.cookies.set("refresh_token", "not.a.token", path="/api/auth")

        response = await client.post("/api/auth/refresh")

        assert response.status_code == 401

    async def test_rejects_an_access_token_used_as_a_refresh_token(self, client, signed_in):
        client.cookies.set("refresh_token", client.cookies.get("access_token"), path="/api/auth")

        response = await client.post("/api/auth/refresh")

        assert response.status_code == 401


class TestChangePassword:
    async def test_swaps_the_password(self, client, signed_in):
        response = await client.post(
            "/api/auth/change-password",
            json={"currentPassword": signed_in["password"], "newPassword": "n3w-password"},
        )

        assert response.status_code == 204
        assert (
            await client.post("/api/auth/login", json=signed_in | {"password": "n3w-password"})
        ).status_code == 204

    async def test_retires_the_old_password(self, client, signed_in):
        await client.post(
            "/api/auth/change-password",
            json={"currentPassword": signed_in["password"], "newPassword": "n3w-password"},
        )

        assert (await client.post("/api/auth/login", json=signed_in)).status_code == 401

    async def test_rejects_a_wrong_current_password(self, client, signed_in):
        response = await client.post(
            "/api/auth/change-password",
            json={"currentPassword": "not-the-password", "newPassword": "n3w-password"},
        )

        assert response.status_code == 400
        assert response.json()["message"] == "Current password is incorrect"

    async def test_rejects_a_caller_who_is_not_signed_in(self, client, registered):
        response = await client.post(
            "/api/auth/change-password",
            json={"currentPassword": registered["password"], "newPassword": "n3w-password"},
        )

        assert response.status_code == 401


class TestLogout:
    async def test_expires_both_cookies(self, client, signed_in):
        response = await client.post("/api/auth/logout")

        assert response.status_code == 204
        assert cookie_attributes(response, "access_token")["max-age"] == "0"
        assert cookie_attributes(response, "refresh_token")["max-age"] == "0"

    async def test_leaves_the_client_signed_out(self, client, signed_in):
        await client.post("/api/auth/logout")

        assert (await client.get("/api/users/me")).status_code == 401

    async def test_needs_no_session_of_its_own(self, client):
        assert (await client.post("/api/auth/logout")).status_code == 204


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
    await client.post("/api/auth/password-reset/request", json={"email": registered["email"]})
    return await reset_token(email_sender, registered["email"])


class TestPasswordResetRequest:
    async def test_accepts_a_known_email(self, client, registered):
        response = await client.post(
            "/api/auth/password-reset/request", json={"email": registered["email"]}
        )

        assert response.status_code == 202
        assert response.content == b""

    async def test_answers_an_unknown_email_the_same_way(self, client, registered):
        known = await client.post(
            "/api/auth/password-reset/request", json={"email": registered["email"]}
        )
        unknown = await client.post(
            "/api/auth/password-reset/request", json={"email": "ghost@lumen.io"}
        )

        assert (unknown.status_code, unknown.content) == (known.status_code, known.content)

    async def test_emails_a_link_to_the_reset_page(self, client, registered, email_sender):
        await client.post("/api/auth/password-reset/request", json={"email": registered["email"]})
        await email_sender.deliver()

        [message] = email_sender.messages
        assert message.to == "ada@lumen.io"
        assert message.subject == "Reset your Lumen password"
        assert "http://localhost:5173/reset-password/" in message.text

    async def test_matches_the_email_in_any_case(self, client, registered, email_sender):
        await client.post("/api/auth/password-reset/request", json={"email": "ADA@Lumen.io"})
        await email_sender.deliver()

        assert [message.to for message in email_sender.messages] == ["ada@lumen.io"]

    async def test_sends_nothing_for_an_unknown_email(self, client, email_sender):
        await client.post("/api/auth/password-reset/request", json={"email": "ghost@lumen.io"})
        await email_sender.deliver()

        assert email_sender.messages == []

    async def test_sends_nothing_to_a_deactivated_account(self, client, signed_in, email_sender):
        await client.delete("/api/users/me")

        response = await client.post(
            "/api/auth/password-reset/request", json={"email": signed_in["email"]}
        )
        await email_sender.deliver()

        assert response.status_code == 202
        assert email_sender.messages == []

    async def test_accepts_the_request_when_the_email_cannot_be_sent(
        self, client, registered, email_sender
    ):
        email_sender.fail = True

        response = await client.post(
            "/api/auth/password-reset/request", json={"email": registered["email"]}
        )

        assert response.status_code == 202

    async def test_a_second_request_before_delivery_sends_one_email(
        self, client, registered, email_sender
    ):
        for _ in range(2):
            await client.post(
                "/api/auth/password-reset/request", json={"email": registered["email"]}
            )

        await email_sender.deliver()

        assert [message.to for message in email_sender.messages] == ["ada@lumen.io"]

    async def test_queues_no_token_and_no_body(self, client, registered):
        await client.post("/api/auth/password-reset/request", json={"email": registered["email"]})

        async with get_engine().begin() as connection:
            payload = (await connection.execute(sa.text("SELECT payload::text FROM outbox"))).one()

        assert payload == ("{}",)

    async def test_rejects_an_invalid_email(self, client):
        response = await client.post(
            "/api/auth/password-reset/request", json={"email": "not-an-email"}
        )

        assert response.status_code == 400


class TestPasswordResetConfirm:
    async def confirm(self, client, token: str, password: str):
        return await client.post(
            "/api/auth/password-reset/confirm", json={"token": token, "newPassword": password}
        )

    async def test_sets_the_new_password(self, client, registered, reset_link):
        response = await self.confirm(client, reset_link, "n3w-password")

        assert response.status_code == 204
        assert (
            await client.post("/api/auth/login", json=registered | {"password": "n3w-password"})
        ).status_code == 204

    async def test_retires_the_old_password(self, client, registered, reset_link):
        await self.confirm(client, reset_link, "n3w-password")

        assert (await client.post("/api/auth/login", json=registered)).status_code == 401

    async def test_opens_no_session(self, client, reset_link):
        response = await self.confirm(client, reset_link, "n3w-password")

        assert response.headers.get_list("set-cookie") == []

    async def test_works_only_once(self, client, reset_link):
        await self.confirm(client, reset_link, "n3w-password")

        response = await self.confirm(client, reset_link, "an0ther-password")

        assert response.status_code == 400
        assert response.json()["message"] == "The reset link is invalid or has expired"

    async def test_ends_the_sessions_opened_before_the_reset(self, client, signed_in, email_sender):
        await client.post("/api/auth/password-reset/request", json={"email": signed_in["email"]})
        await self.confirm(
            client, await reset_token(email_sender, signed_in["email"]), "n3w-password"
        )

        response = await client.post("/api/auth/refresh")

        assert response.status_code == 401

    async def test_keeps_sessions_opened_after_the_reset(self, client, registered, reset_link):
        await self.confirm(client, reset_link, "n3w-password")
        await client.post("/api/auth/login", json=registered | {"password": "n3w-password"})

        assert (await client.post("/api/auth/refresh")).status_code == 204

    async def test_rejects_a_token_that_is_not_ours(self, client):
        response = await self.confirm(client, "not.a.token", "n3w-password")

        assert response.status_code == 400
        assert response.json()["message"] == "The reset link is invalid or has expired"

    async def test_rejects_an_access_token_used_as_a_reset_link(self, client, signed_in):
        response = await self.confirm(client, client.cookies.get("access_token"), "n3w-password")

        assert response.status_code == 400
        assert response.json()["message"] == "The reset link is invalid or has expired"

    async def test_rejects_a_password_too_short(self, client, reset_link):
        response = await self.confirm(client, reset_link, "short")

        assert response.status_code == 400
        assert "newPassword" in response.json()["message"]


class TestPasswordResetForGoogleAccount:
    async def reset(self, client, email_sender) -> None:
        await client.post("/api/auth/password-reset/request", json={"email": "ada@gmail.com"})
        response = await client.post(
            "/api/auth/password-reset/confirm",
            json={
                "token": await reset_token(email_sender, "ada@gmail.com"),
                "newPassword": "n3w-password",
            },
        )
        assert response.status_code == 204

    async def test_emails_a_reset_link_to_an_account_without_a_password(
        self, client, google_account, email_sender
    ):
        await client.post("/api/auth/password-reset/request", json={"email": "ada@gmail.com"})

        assert await reset_token(email_sender, "ada@gmail.com")

    async def test_adds_a_password_to_the_google_account(
        self, client, google_account, email_sender
    ):
        await self.reset(client, email_sender)

        response = await client.post(
            "/api/auth/login", json={"email": "ada@gmail.com", "password": "n3w-password"}
        )

        assert response.status_code == 204

    async def test_keeps_google_sign_in_working(self, client, google_account, email_sender):
        await self.reset(client, email_sender)

        response = await client.get("/api/auth/callback/google")

        assert response.status_code == 302
        assert cookie_attributes(response, "access_token")["value"]

    async def test_signs_both_ways_into_the_same_account(
        self, client, google_account, email_sender
    ):
        await self.reset(client, email_sender)
        await client.get("/api/auth/callback/google")
        via_google = (await client.get("/api/users/me")).json()["id"]
        client.cookies.clear()
        await client.post(
            "/api/auth/login", json={"email": "ada@gmail.com", "password": "n3w-password"}
        )
        via_password = (await client.get("/api/users/me")).json()["id"]

        assert via_google == via_password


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
            await client.post("/api/auth/login", json=credentials, headers=headers)

    async def test_throttles_after_the_limit(self, client, registered):
        await self.login(client, registered | {"password": "not-the-password"}, LOGIN_LIMIT)

        response = await client.post("/api/auth/login", json=registered)

        assert response.status_code == 429
        assert set(response.json()) == {"status", "message", "timestamp"}
        assert 0 < int(response.headers["retry-after"]) <= 900

    async def test_counts_successful_logins_too(self, client, registered):
        await self.login(client, registered, LOGIN_LIMIT)

        assert (await client.post("/api/auth/login", json=registered)).status_code == 429

    async def test_keeps_addresses_isolated(self, client, registered):
        await self.login(client, registered, LOGIN_LIMIT, headers=from_ip("203.0.113.7"))

        response = await client.post(
            "/api/auth/login", json=registered, headers=from_ip("198.51.100.9")
        )

        assert response.status_code == 204


class TestRegisterRateLimit:
    async def register(self, client, email, headers=None):
        return await client.post(
            "/api/auth/register",
            json={
                "email": email,
                "password": "s3cret-password",
                "fullName": "Ada",
                "role": "TUTOR",
            },
            headers=headers,
        )

    async def test_throttles_after_the_limit(self, client):
        for n in range(REGISTER_LIMIT):
            await self.register(client, f"{n}@lumen.io")

        response = await self.register(client, "late@lumen.io")

        assert response.status_code == 429
        assert set(response.json()) == {"status", "message", "timestamp"}
        assert 0 < int(response.headers["retry-after"]) <= 3600

    async def test_counts_failed_attempts_too(self, client):
        for _ in range(REGISTER_LIMIT):
            await self.register(client, "a@lumen.io")

        assert (await self.register(client, "b@lumen.io")).status_code == 429

    async def test_keeps_addresses_isolated(self, client):
        for n in range(REGISTER_LIMIT):
            await self.register(client, f"{n}@lumen.io", headers=from_ip("203.0.113.7"))

        response = await self.register(client, "c@lumen.io", headers=from_ip("198.51.100.9"))

        assert response.status_code == 201

    async def test_is_independent_of_the_login_limit(self, client, registered):
        await TestLoginRateLimit().login(client, registered, LOGIN_LIMIT)

        assert (await self.register(client, "b@lumen.io")).status_code == 201


class TestRefreshRateLimit:
    async def test_throttles_after_the_limit(self, client, signed_in):
        for _ in range(REFRESH_LIMIT):
            await client.post("/api/auth/refresh")

        response = await client.post("/api/auth/refresh")

        assert response.status_code == 429
        assert set(response.json()) == {"status", "message", "timestamp"}
        assert 0 < int(response.headers["retry-after"]) <= 60

    async def test_keeps_addresses_isolated(self, client, signed_in):
        for _ in range(REFRESH_LIMIT):
            await client.post("/api/auth/refresh", headers=from_ip("203.0.113.7"))

        response = await client.post("/api/auth/refresh", headers=from_ip("198.51.100.9"))

        assert response.status_code == 204


class TestPasswordResetRateLimit:
    async def test_throttles_requests_after_the_limit(self, client):
        for _ in range(RESET_REQUEST_LIMIT):
            await client.post("/api/auth/password-reset/request", json={"email": "a@lumen.io"})

        response = await client.post(
            "/api/auth/password-reset/request", json={"email": "a@lumen.io"}
        )

        assert response.status_code == 429
        assert 0 < int(response.headers["retry-after"]) <= 3600

    async def test_throttles_confirmations_after_the_limit(self, client):
        body = {"token": "not.a.token", "newPassword": "n3w-password"}
        for _ in range(RESET_CONFIRM_LIMIT):
            await client.post("/api/auth/password-reset/confirm", json=body)

        response = await client.post("/api/auth/password-reset/confirm", json=body)

        assert response.status_code == 429
        assert 0 < int(response.headers["retry-after"]) <= 3600
