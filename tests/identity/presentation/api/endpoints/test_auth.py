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


LOGIN_LIMIT = 5
REGISTER_LIMIT = 10
REFRESH_LIMIT = 30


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
