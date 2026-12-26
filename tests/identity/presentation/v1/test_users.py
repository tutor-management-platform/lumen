import re

import pytest
import sqlalchemy as sa

from lumen.core.db.session import get_engine
from lumen.identity.infrastructure.models import UserModel
from lumen.identity.infrastructure.repositories import SqlAlchemyUserRepository
from lumen.shared.domain.mixins import utcnow


class TestGetMe:
    async def test_returns_the_full_profile(self, client, signed_in):
        response = await client.get("/api/users/me")

        body = response.json()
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
        fields = {
            "fullName": "Ada King",
            "phone": "+48221234567",
            "bio": "Mathematician",
            "timezone": "America/New_York",
            "locale": "pl",
        }

        response = await client.put(
            "/api/users/me",
            json={key: value for key, value in fields.items() if key != "phone"}
            | {"phoneNumber": fields["phone"]},
        )

        assert response.status_code == 200
        assert {key: response.json()[key] for key in fields} == fields
        stored = (await client.get("/api/users/me")).json()
        assert {key: stored[key] for key in fields} == fields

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

    @pytest.mark.parametrize(
        "payload",
        [{"phoneNumber": "not-a-phone"}, {"timezone": "Mars/Olympus"}],
        ids=["unparsable-phone", "unknown-timezone"],
    )
    async def test_rejects_an_invalid_field(self, client, signed_in, payload):
        response = await client.put("/api/users/me", json=payload)

        assert response.status_code == 400

    async def test_is_saved_when_another_tab_signs_in_in_the_meantime(
        self, client, signed_in, interrupt
    ):
        """GIVEN a profile save that has read the user
        WHEN the user signs in in another tab before the profile is written
        THEN the profile is saved and the time of that login stays"""
        before = utcnow()
        interrupt(
            SqlAlchemyUserRepository,
            "get_by_id",
            lambda: client.post("/api/auth/login", json=signed_in),
        )

        response = await client.put("/api/users/me", json={"bio": "Mathematician"})

        assert response.status_code == 200
        assert response.json()["bio"] == "Mathematician"
        async with get_engine().connect() as connection:
            assert await connection.scalar(sa.select(UserModel.last_login_at)) > before


class TestDeactivateMe:
    async def test_closes_the_account_and_locks_the_password_out(self, client, signed_in):
        response = await client.delete("/api/users/me")

        me = (await client.get("/api/users/me")).json()
        login = await client.post("/api/auth/login", json=signed_in)

        assert response.status_code == 204
        assert me["isActive"] is False
        assert (login.status_code, login.json()["message"]) == (401, "Account is deactivated")

    async def test_rejects_an_account_already_closed(self, client, signed_in):
        await client.delete("/api/users/me")

        assert (await client.delete("/api/users/me")).status_code == 409


class TestReactivateMe:
    async def test_reopens_the_account_and_lets_the_password_back_in(self, client, signed_in):
        await client.delete("/api/users/me")

        response = await client.post("/api/users/me/reactivate")

        assert response.status_code == 204
        assert (await client.get("/api/users/me")).json()["isActive"] is True
        assert (await client.post("/api/auth/login", json=signed_in)).status_code == 204

    async def test_rejects_an_account_that_is_already_open(self, client, signed_in):
        assert (await client.post("/api/users/me/reactivate")).status_code == 409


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

    async def test_refuses_to_overwrite_a_change_saved_in_the_meantime(
        self, client, signed_in, file_storage, interrupt
    ):
        """GIVEN an avatar request that has read the user and is still asking storage for the file
        WHEN the user saves a new name in another request before the avatar is written
        THEN the avatar request answers 409, the name stays, and a second try sets the avatar"""
        key = await self.upload(client, file_storage)
        interrupt(
            type(file_storage),
            "get_object_info",
            lambda: client.put("/api/users/me", json={"fullName": "Ada King"}),
        )

        refused = await client.put("/api/users/me/avatar", json={"key": key})
        me = (await client.get("/api/users/me")).json()
        repeated = await client.put("/api/users/me/avatar", json={"key": key})

        body = refused.json()
        assert refused.status_code == 409
        assert body.pop("timestamp").endswith("Z")
        assert body == {"status": 409, "message": "The data has changed, load it again"}
        assert (me["fullName"], me["photoUrl"]) == ("Ada King", None)
        assert repeated.status_code == 200
        assert repeated.json()["fullName"] == "Ada King"
        assert repeated.json()["photoUrl"] is not None
