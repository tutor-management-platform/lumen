class TestGetMe:
    async def test_returns_the_profile(self, client, signed_in):
        response = await client.get("/api/users/me")

        assert response.status_code == 200
        body = response.json()
        assert body["email"] == "ada@lumen.io"
        assert body["fullName"] == "Ada Lovelace"
        assert body["role"] == "TUTOR"
        assert body["isActive"] is True

    async def test_names_every_field_in_camel_case(self, client, signed_in):
        body = (await client.get("/api/users/me")).json()

        assert set(body) == {
            "id",
            "email",
            "fullName",
            "phone",
            "photoUrl",
            "bio",
            "role",
            "timezone",
            "locale",
            "isActive",
            "hasPassword",
            "createdAt",
        }

    async def test_defaults_the_timezone_and_locale(self, client, signed_in):
        body = (await client.get("/api/users/me")).json()

        assert body["timezone"] == "Europe/Warsaw"
        assert body["locale"] == "en"

    async def test_stamps_the_creation_time_in_utc(self, client, signed_in):
        body = (await client.get("/api/users/me")).json()

        assert body["createdAt"].endswith("Z")

    async def test_says_the_user_has_a_password(self, client, signed_in):
        assert (await client.get("/api/users/me")).json()["hasPassword"] is True

    async def test_never_exposes_the_password_hash(self, client, signed_in):
        assert "password" not in (await client.get("/api/users/me")).text

    async def test_rejects_a_caller_who_is_not_signed_in(self, client):
        response = await client.get("/api/users/me")

        assert response.status_code == 401
        assert set(response.json()) == {"status", "message", "timestamp"}

    async def test_rejects_a_forged_token(self, client):
        client.cookies.set("access_token", "not.a.token", path="/")

        assert (await client.get("/api/users/me")).status_code == 401

    async def test_accepts_the_token_from_the_authorization_header(self, client, signed_in):
        token = client.cookies.get("access_token")
        client.cookies.clear()

        response = await client.get("/api/users/me", headers={"Authorization": f"Bearer {token}"})

        assert response.status_code == 200


class TestUpdateMe:
    async def test_writes_every_field_given(self, client, signed_in):
        response = await client.put(
            "/api/users/me",
            json={
                "fullName": "Ada King",
                "phoneNumber": "+48221234567",
                "bio": "Mathematician",
                "timezone": "America/New_York",
                "locale": "pl",
            },
        )

        assert response.status_code == 200
        body = response.json()
        assert body["fullName"] == "Ada King"
        assert body["phone"] == "+48221234567"
        assert body["bio"] == "Mathematician"
        assert body["timezone"] == "America/New_York"
        assert body["locale"] == "pl"

    async def test_keeps_what_the_payload_leaves_out(self, client, signed_in):
        await client.put("/api/users/me", json={"bio": "Mathematician"})

        body = (await client.put("/api/users/me", json={"fullName": "Ada King"})).json()

        assert body["fullName"] == "Ada King"
        assert body["bio"] == "Mathematician"

    async def test_clears_what_the_payload_sends_as_null(self, client, signed_in):
        await client.put(
            "/api/users/me", json={"phoneNumber": "+48221234567", "bio": "Mathematician"}
        )

        body = (await client.put("/api/users/me", json={"phoneNumber": None, "bio": None})).json()

        assert body["phone"] is None
        assert body["bio"] is None
        assert body["fullName"] == "Ada Lovelace"

    async def test_survives_a_round_trip(self, client, signed_in):
        await client.put("/api/users/me", json={"fullName": "Ada King"})

        assert (await client.get("/api/users/me")).json()["fullName"] == "Ada King"

    async def test_rejects_an_unparsable_phone_number(self, client, signed_in):
        response = await client.put("/api/users/me", json={"phoneNumber": "not-a-phone"})

        assert response.status_code == 400

    async def test_rejects_an_unknown_timezone(self, client, signed_in):
        response = await client.put("/api/users/me", json={"timezone": "Mars/Olympus"})

        assert response.status_code == 400

    async def test_rejects_a_caller_who_is_not_signed_in(self, client):
        response = await client.put("/api/users/me", json={"fullName": "Ada King"})

        assert response.status_code == 401


class TestDeactivateMe:
    async def test_closes_the_account(self, client, signed_in):
        response = await client.delete("/api/users/me")

        assert response.status_code == 204
        assert (await client.get("/api/users/me")).json()["isActive"] is False

    async def test_locks_the_password_out(self, client, signed_in):
        await client.delete("/api/users/me")

        response = await client.post("/api/auth/login", json=signed_in)

        assert response.status_code == 401
        assert response.json()["message"] == "Account is deactivated"

    async def test_rejects_an_account_already_closed(self, client, signed_in):
        await client.delete("/api/users/me")

        assert (await client.delete("/api/users/me")).status_code == 409

    async def test_rejects_a_caller_who_is_not_signed_in(self, client):
        assert (await client.delete("/api/users/me")).status_code == 401


class TestReactivateMe:
    async def test_reopens_the_account(self, client, signed_in):
        await client.delete("/api/users/me")

        response = await client.post("/api/users/me/reactivate")

        assert response.status_code == 204
        assert (await client.get("/api/users/me")).json()["isActive"] is True

    async def test_lets_the_password_back_in(self, client, signed_in):
        await client.delete("/api/users/me")
        await client.post("/api/users/me/reactivate")

        assert (await client.post("/api/auth/login", json=signed_in)).status_code == 204

    async def test_rejects_an_account_that_is_already_open(self, client, signed_in):
        assert (await client.post("/api/users/me/reactivate")).status_code == 409

    async def test_rejects_a_caller_who_is_not_signed_in(self, client):
        assert (await client.post("/api/users/me/reactivate")).status_code == 401


class TestAvatar:
    async def upload(self, client, file_storage) -> str:
        response = await client.post(
            "/api/users/me/avatar/uploads",
            json={"mimeType": "image/png", "fileSizeBytes": 1024},
        )
        assert response.status_code == 201
        key: str = response.json()["key"]
        file_storage.finish_upload(key)
        return key

    async def test_shows_a_confirmed_avatar_on_the_profile(self, client, signed_in, file_storage):
        key = await self.upload(client, file_storage)

        response = await client.put("/api/users/me/avatar", json={"key": key})

        assert response.status_code == 200
        assert response.json()["photoUrl"] == f"https://storage.test/{key}?signature=download"
        assert (await client.get("/api/users/me")).json()["photoUrl"] is not None

    async def test_rejects_a_non_image_upload(self, client, signed_in):
        response = await client.post(
            "/api/users/me/avatar/uploads",
            json={"mimeType": "application/pdf", "fileSizeBytes": 1024},
        )

        assert response.status_code == 400

    async def test_rejects_a_key_reserved_for_another_user(self, client, signed_in):
        response = await client.put(
            "/api/users/me/avatar",
            json={"key": "avatars/019273a4-0000-7000-8000-000000000001/x.png"},
        )

        assert response.status_code == 400

    async def test_removes_the_avatar(self, client, signed_in, file_storage):
        key = await self.upload(client, file_storage)
        await client.put("/api/users/me/avatar", json={"key": key})

        response = await client.delete("/api/users/me/avatar")

        assert response.status_code == 204
        assert (await client.get("/api/users/me")).json()["photoUrl"] is None
        assert key in file_storage.deleted
