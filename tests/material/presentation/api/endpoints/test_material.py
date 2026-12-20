from unittest.mock import ANY
from uuid import uuid4

import pytest

PAYLOAD = {
    "title": "Present perfect",
    "description": "Bring the workbook",
    "fileName": "present-perfect.pdf",
    "mimeType": "application/pdf",
    "fileSizeBytes": 24_576,
}


@pytest.fixture
async def material(client, signed_in) -> dict:
    return (await client.post("/api/materials", json=PAYLOAD)).json()["material"]


def routes(material_id) -> list[tuple[str, str, dict | None]]:
    return [
        ("GET", f"/api/materials/{material_id}", None),
        ("GET", f"/api/materials/{material_id}/download-url", None),
        ("PATCH", f"/api/materials/{material_id}", {"title": "Stolen"}),
        ("DELETE", f"/api/materials/{material_id}", None),
    ]


class TestAccess:
    async def test_hides_a_missing_or_foreign_material_on_every_route(
        self, client, signed_in, material, file_storage, sign_in_as, answers
    ):
        actual, expected = await answers(routes(uuid4()), 404)
        assert actual == expected

        await sign_in_as("eve@lumen.io", "TUTOR")
        actual, expected = await answers(routes(material["id"]), 404)
        assert actual == expected
        assert (await client.get("/api/materials")).json()["totalElements"] == 0

        await client.post("/api/auth/login", json=signed_in)
        assert (await client.get(f"/api/materials/{material['id']}")).json() == material
        assert file_storage.deleted == []

    async def test_refuses_a_student_on_every_route(self, client, material, sign_in_as, answers):
        await sign_in_as("john@lumen.io", "STUDENT")
        table = [
            ("POST", "/api/materials", PAYLOAD),
            ("GET", "/api/materials", None),
            *routes(material["id"]),
        ]

        actual, expected = await answers(table, 403)
        assert actual == expected


class TestCreateMaterial:
    async def test_hands_back_the_material_and_an_upload_ticket(self, client, signed_in):
        response = await client.post("/api/materials", json=PAYLOAD)

        assert response.status_code == 201
        body = response.json()
        assert body["material"] == {
            "id": ANY,
            "tutorId": ANY,
            "title": "Present perfect",
            "description": "Bring the workbook",
            "fileName": "present-perfect.pdf",
            "mimeType": "application/pdf",
            "fileSizeBytes": 24_576,
            "categoryId": None,
            "createdAt": ANY,
            "updatedAt": ANY,
        }
        assert body["upload"]["url"].startswith("http")
        assert body["upload"]["requiredHeaders"]["Content-Type"] == "application/pdf"

    async def test_rejects_a_non_positive_size(self, client, signed_in):
        response = await client.post("/api/materials", json=PAYLOAD | {"fileSizeBytes": 0})

        assert response.status_code == 400


class TestGetMaterials:
    async def test_lists_and_returns_the_material(self, client, material):
        listed = (await client.get("/api/materials")).json()
        single = (await client.get(f"/api/materials/{material['id']}")).json()

        assert listed["totalElements"] == 1
        assert listed["content"][0]["description"] == "Bring the workbook"
        assert single == material


class TestUpdateMaterial:
    async def test_writes_what_is_sent_keeps_what_is_left_out_and_clears_a_null(
        self, client, material
    ):
        path = f"/api/materials/{material['id']}"

        described = (await client.patch(path, json={"description": "Updated note"})).json()
        retitled = (await client.patch(path, json={"title": "Past simple"})).json()
        cleared = (await client.patch(path, json={"description": None})).json()

        assert (described["title"], described["description"]) == (
            "Present perfect",
            "Updated note",
        )
        assert (retitled["title"], retitled["description"]) == ("Past simple", "Updated note")
        assert (cleared["title"], cleared["description"]) == ("Past simple", None)
        listed = (await client.get("/api/materials")).json()["content"][0]
        assert (listed["title"], listed["description"]) == ("Past simple", None)


class TestDownloadUrl:
    async def test_signs_a_link_for_the_stored_file(self, client, material):
        response = await client.get(f"/api/materials/{material['id']}/download-url")

        assert response.status_code == 200
        assert response.json()["url"].startswith("https://storage.test/")


class TestDeleteMaterial:
    async def test_removes_the_row_and_the_stored_file(self, client, material, file_storage):
        response = await client.delete(f"/api/materials/{material['id']}")

        assert response.status_code == 204
        assert len(file_storage.deleted) == 1
        assert file_storage.deleted == list(file_storage.reserved)
        assert (await client.get("/api/materials")).json()["totalElements"] == 0
