import re

import pytest


class TestGetMe:
    # GIVEN a signed-in tutor
    # WHEN the tutor opens the own profile
    # THEN the API returns every field, and the password is not among them
    async def test_returns_the_full_profile(self, client, signed_in):
        response = await client.get("/api/v1/users/me")

        body = response.json()["data"]
        assert response.status_code == 200
        assert re.fullmatch(r"[0-9a-f-]{36}", body.pop("id"))
        assert body.pop("createdAt").endswith("Z")
        assert body == {
            "email": "ada@lumen.io",
            "fullName": "Ada Lovelace",
            "phone": None,
            "photoUrl": None,
            "bio": None,
            "role": "TUTOR",
            "timezone": "Europe/Warsaw",
            "locale": "en",
            "isActive": True,
            "hasPassword": True,
        }
        assert 'password"' not in response.text

    # GIVEN a visitor who is not signed in
    # WHEN the visitor opens the own profile
    # THEN the API answers 401 in the usual error body
    async def test_rejects_a_caller_who_is_not_signed_in(self, client):
        response = await client.get("/api/v1/users/me")

        assert response.status_code == 401
        assert set(response.json()) == {"status", "message", "timestamp"}

    # GIVEN a cookie with a forged access token
    # WHEN the profile is opened
    # THEN the API answers 401
    async def test_rejects_a_forged_token(self, client):
        client.cookies.set("access_token", "not.a.token", path="/")

        assert (await client.get("/api/v1/users/me")).status_code == 401

    # GIVEN an access token in the header instead of the cookie
    # WHEN the profile is opened
    # THEN the API answers 200
    async def test_accepts_the_token_from_the_authorization_header(self, client, signed_in):
        token = client.cookies.get("access_token")
        client.cookies.clear()

        response = await client.get(
            "/api/v1/users/me", headers={"Authorization": f"Bearer {token}"}
        )

        assert response.status_code == 200


class TestUpdateMe:
    # GIVEN a signed-in user
    # WHEN the user sends a new value for every field
    # THEN the API returns the new values and stores them
    async def test_writes_every_field_given(self, client, signed_in):
        fields = {
            "fullName": "Ada King",
            "phone": "+48221234567",
            "bio": "Mathematician",
            "timezone": "America/New_York",
            "locale": "pl",
        }

        response = await client.put(
            "/api/v1/users/me",
            json={key: value for key, value in fields.items() if key != "phone"}
            | {"phoneNumber": fields["phone"]},
        )

        assert response.status_code == 200
        assert {key: response.json()["data"][key] for key in fields} == fields
        stored = (await client.get("/api/v1/users/me")).json()["data"]
        assert {key: stored[key] for key in fields} == fields

    # GIVEN a user with a bio
    # WHEN the user sends only a new name
    # THEN the name changes, and the bio stays
    async def test_keeps_what_the_payload_leaves_out(self, client, signed_in):
        await client.put("/api/v1/users/me", json={"bio": "Mathematician"})

        body = (await client.put("/api/v1/users/me", json={"fullName": "Ada King"})).json()["data"]

        assert body["fullName"] == "Ada King"
        assert body["bio"] == "Mathematician"

    # GIVEN a user with a phone number and a bio
    # WHEN the user sends both as null
    # THEN both are cleared, and the name stays
    async def test_clears_what_the_payload_sends_as_null(self, client, signed_in):
        await client.put(
            "/api/v1/users/me", json={"phoneNumber": "+48221234567", "bio": "Mathematician"}
        )

        response = await client.put("/api/v1/users/me", json={"phoneNumber": None, "bio": None})
        body = response.json()["data"]

        assert body["phone"] is None
        assert body["bio"] is None
        assert body["fullName"] == "Ada Lovelace"

    # GIVEN a signed-in user
    # WHEN they send a value that is not valid, or null for a field that cannot be empty
    # THEN the API answers 400
    @pytest.mark.parametrize(
        "payload",
        [
            {"phoneNumber": "not-a-phone"},
            {"timezone": "Mars/Olympus"},
            {"fullName": None},
            {"timezone": None},
            {"locale": None},
        ],
        ids=["unparsable-phone", "unknown-timezone", "no-name", "no-timezone", "no-locale"],
    )
    async def test_rejects_an_invalid_field(self, client, signed_in, payload):
        response = await client.put("/api/v1/users/me", json=payload)

        assert response.status_code == 400


class TestDeactivateMe:
    # GIVEN a signed-in user
    # WHEN the user deactivates the account
    # THEN the profile shows it as inactive, and the password no longer signs in
    async def test_closes_the_account_and_locks_the_password_out(self, client, signed_in):
        response = await client.delete("/api/v1/users/me")

        me = (await client.get("/api/v1/users/me")).json()["data"]
        login = await client.post("/api/v1/auth/login", json=signed_in)

        assert response.status_code == 204
        assert me["isActive"] is False
        assert (login.status_code, login.json()["message"]) == (401, "Account is deactivated")

    # GIVEN a user who has already deactivated the account
    # WHEN the user deactivates it again
    # THEN the API answers 409
    async def test_rejects_an_account_already_closed(self, client, signed_in):
        await client.delete("/api/v1/users/me")

        assert (await client.delete("/api/v1/users/me")).status_code == 409


class TestReactivateMe:
    # GIVEN a user who has deactivated the account
    # WHEN the user reactivates it
    # THEN the account is active, and the password signs in again
    async def test_reopens_the_account_and_lets_the_password_back_in(self, client, signed_in):
        await client.delete("/api/v1/users/me")

        response = await client.post("/api/v1/users/me/reactivate")

        assert response.status_code == 204
        assert (await client.get("/api/v1/users/me")).json()["data"]["isActive"] is True
        assert (await client.post("/api/v1/auth/login", json=signed_in)).status_code == 204

    # GIVEN an active user
    # WHEN the user reactivates the account
    # THEN the API answers 409
    async def test_rejects_an_account_that_is_already_open(self, client, signed_in):
        assert (await client.post("/api/v1/users/me/reactivate")).status_code == 409


class TestAvatar:
    async def upload(self, client, file_storage) -> str:
        response = await client.post(
            "/api/v1/users/me/avatar/uploads",
            json={"mimeType": "image/png", "fileSizeBytes": 1024},
        )
        assert response.status_code == 201
        key: str = response.json()["data"]["key"]
        file_storage.finish_upload(key)
        return key

    # GIVEN an image that the user has uploaded
    # WHEN the user confirms it as the avatar
    # THEN the profile has a link to this image
    async def test_shows_a_confirmed_avatar_on_the_profile(self, client, signed_in, file_storage):
        key = await self.upload(client, file_storage)

        response = await client.put("/api/v1/users/me/avatar", json={"key": key})

        assert response.status_code == 200
        assert (
            response.json()["data"]["photoUrl"] == f"https://storage.test/{key}?signature=download"
        )
        assert (await client.get("/api/v1/users/me")).json()["data"]["photoUrl"] is not None

    # GIVEN a signed-in user
    # WHEN the user reserves an upload for a file that is not an image
    # THEN the API answers 400
    async def test_rejects_a_non_image_upload(self, client, signed_in):
        response = await client.post(
            "/api/v1/users/me/avatar/uploads",
            json={"mimeType": "application/pdf", "fileSizeBytes": 1024},
        )

        assert response.status_code == 400

    # GIVEN a key in the folder of another user
    # WHEN the user confirms it as the avatar
    # THEN the API answers 400
    async def test_rejects_a_key_reserved_for_another_user(self, client, signed_in):
        response = await client.put(
            "/api/v1/users/me/avatar",
            json={"key": "avatars/019273a4-0000-7000-8000-000000000001/x.png"},
        )

        assert response.status_code == 400

    # GIVEN a user with an avatar
    # WHEN the user deletes it
    # THEN the profile has no photo, and the file is deleted
    async def test_removes_the_avatar(self, client, signed_in, file_storage, outbox_relay):
        key = await self.upload(client, file_storage)
        await client.put("/api/v1/users/me/avatar", json={"key": key})

        response = await client.delete("/api/v1/users/me/avatar")

        assert response.status_code == 204
        assert (await client.get("/api/v1/users/me")).json()["data"]["photoUrl"] is None
        await outbox_relay()
        assert file_storage.deleted == [key]

    # GIVEN a user who has changed the avatar twice in a row
    # WHEN the outbox is processed
    # THEN the files of both replaced avatars are deleted, and the current one stays
    async def test_deletes_every_replaced_avatar(
        self, client, signed_in, file_storage, outbox_relay
    ):
        keys = [await self.upload(client, file_storage) for _ in range(3)]
        for key in keys:
            await client.put("/api/v1/users/me/avatar", json={"key": key})

        await outbox_relay()

        assert file_storage.deleted == keys[:2]
