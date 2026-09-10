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


class TestCreateMaterial:
    async def test_hands_back_the_material_and_an_upload_ticket(self, client, signed_in):
        response = await client.post("/api/materials", json=PAYLOAD)

        assert response.status_code == 201
        body = response.json()
        assert body["material"]["title"] == "Present perfect"
        assert body["material"]["description"] == "Bring the workbook"
        assert body["upload"]["url"].startswith("http")
        assert body["upload"]["requiredHeaders"]["Content-Type"] == "application/pdf"

    async def test_rejects_an_anonymous_caller(self, client):
        response = await client.post("/api/materials", json=PAYLOAD)

        assert response.status_code == 401

    async def test_rejects_a_non_positive_size(self, client, signed_in):
        response = await client.post("/api/materials", json=PAYLOAD | {"fileSizeBytes": 0})

        assert response.status_code == 400


class TestGetMaterials:
    async def test_lists_the_material_with_its_description(self, client, material):
        response = await client.get("/api/materials")

        assert response.status_code == 200
        body = response.json()
        assert body["totalElements"] == 1
        # The card list renders the description, so the summary has to carry it.
        assert body["content"][0]["description"] == "Bring the workbook"

    async def test_returns_the_single_material(self, client, material):
        response = await client.get(f"/api/materials/{material['id']}")

        assert response.status_code == 200
        assert response.json()["fileName"] == "present-perfect.pdf"

    async def test_reports_an_unknown_material_as_missing(self, client, signed_in):
        response = await client.get(f"/api/materials/{uuid4()}")

        assert response.status_code == 404


class TestUpdateMaterial:
    async def test_saves_a_new_description(self, client, material):
        response = await client.patch(
            f"/api/materials/{material['id']}", json={"description": "Updated note"}
        )

        assert response.status_code == 200
        assert response.json()["description"] == "Updated note"
        listed = (await client.get("/api/materials")).json()["content"][0]
        assert listed["description"] == "Updated note"

    async def test_clears_the_description_when_it_is_sent_as_null(self, client, material):
        response = await client.patch(
            f"/api/materials/{material['id']}", json={"description": None}
        )

        assert response.json()["description"] is None

    async def test_keeps_the_description_a_title_only_request_omits(self, client, material):
        response = await client.patch(
            f"/api/materials/{material['id']}", json={"title": "Past simple"}
        )

        body = response.json()
        assert body["title"] == "Past simple"
        assert body["description"] == "Bring the workbook"


class TestDownloadUrl:
    async def test_signs_a_link_for_the_stored_file(self, client, material):
        response = await client.get(f"/api/materials/{material['id']}/download-url")

        assert response.status_code == 200
        assert response.json()["url"].startswith("https://storage.test/")

    async def test_reports_an_unknown_material_as_missing(self, client, signed_in):
        response = await client.get(f"/api/materials/{uuid4()}/download-url")

        assert response.status_code == 404


class TestDeleteMaterial:
    async def test_removes_the_row_and_the_stored_file(self, client, material, file_storage):
        response = await client.delete(f"/api/materials/{material['id']}")

        assert response.status_code == 204
        assert len(file_storage.deleted) == 1
        assert file_storage.deleted[0].endswith("present-perfect.pdf")
        assert (await client.get("/api/materials")).json()["totalElements"] == 0

    async def test_reports_an_unknown_material_as_missing(self, client, signed_in):
        response = await client.delete(f"/api/materials/{uuid4()}")

        assert response.status_code == 404
