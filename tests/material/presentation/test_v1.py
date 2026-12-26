from unittest.mock import ANY
from uuid import uuid4

import pytest

MATERIAL_PAYLOAD = {
    "title": "Present perfect",
    "description": "Bring the workbook",
    "fileName": "present-perfect.pdf",
    "mimeType": "application/pdf",
    "fileSizeBytes": 24_576,
}
MINIMAL_PAYLOAD = {
    "title": "Present perfect",
    "fileName": "present-perfect.pdf",
    "mimeType": "application/pdf",
    "fileSizeBytes": 24_576,
}


@pytest.fixture
async def material(client, signed_in) -> dict:
    return (await client.post("/api/materials", json=MATERIAL_PAYLOAD)).json()["material"]


def material_routes(material_id) -> list[tuple[str, str, dict | None]]:
    return [
        ("GET", f"/api/materials/{material_id}", None),
        ("GET", f"/api/materials/{material_id}/download-url", None),
        ("PATCH", f"/api/materials/{material_id}", {"title": "Stolen"}),
        ("DELETE", f"/api/materials/{material_id}", None),
    ]


@pytest.fixture
async def category(client, signed_in) -> dict:
    return (await client.post("/api/material-categories", json={"name": "Grammar"})).json()


def category_routes(category_id) -> list[tuple[str, str, dict | None]]:
    return [
        ("GET", f"/api/material-categories/{category_id}", None),
        ("PATCH", f"/api/material-categories/{category_id}", {"name": "Stolen"}),
        ("DELETE", f"/api/material-categories/{category_id}", None),
    ]


class TestMaterialAccess:
    async def test_hides_a_missing_or_foreign_material_on_every_route(
        self, client, signed_in, material, file_storage, sign_in_as, answers
    ):
        actual, expected = await answers(material_routes(uuid4()), 404)
        assert actual == expected

        await sign_in_as("eve@lumen.io", "TUTOR")
        actual, expected = await answers(material_routes(material["id"]), 404)
        assert actual == expected
        assert (await client.get("/api/materials")).json()["totalElements"] == 0

        await client.post("/api/auth/login", json=signed_in)
        assert (await client.get(f"/api/materials/{material['id']}")).json() == material
        assert file_storage.deleted == []

    async def test_refuses_a_student_on_every_route(self, client, material, sign_in_as, answers):
        await sign_in_as("john@lumen.io", "STUDENT")
        table = [
            ("POST", "/api/materials", MATERIAL_PAYLOAD),
            ("GET", "/api/materials", None),
            *material_routes(material["id"]),
        ]

        actual, expected = await answers(table, 403)
        assert actual == expected


class TestCreateMaterial:
    async def test_hands_back_the_material_and_an_upload_ticket(self, client, signed_in):
        response = await client.post("/api/materials", json=MATERIAL_PAYLOAD)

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
        response = await client.post("/api/materials", json=MATERIAL_PAYLOAD | {"fileSizeBytes": 0})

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

    async def test_rejects_a_title_sent_as_null(self, client, material):
        """GIVEN a material
        WHEN the tutor sends its title as null
        THEN the API answers 400"""
        response = await client.patch(f"/api/materials/{material['id']}", json={"title": None})

        assert response.status_code == 400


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


class TestCategoryAccess:
    async def test_hides_a_missing_or_foreign_category_on_every_route(
        self, client, signed_in, category, sign_in_as, answers
    ):
        actual, expected = await answers(category_routes(uuid4()), 404)
        assert actual == expected

        await sign_in_as("eve@lumen.io", "TUTOR")
        actual, expected = await answers(category_routes(category["id"]), 404)
        assert actual == expected
        filed = await client.post(
            "/api/materials", json=MINIMAL_PAYLOAD | {"categoryId": category["id"]}
        )
        assert filed.status_code == 404
        own = (await client.post("/api/materials", json=MINIMAL_PAYLOAD)).json()["material"]
        moved = await client.patch(
            f"/api/materials/{own['id']}", json={"categoryId": category["id"]}
        )
        assert moved.status_code == 404

        await client.post("/api/auth/login", json=signed_in)
        assert (await client.get("/api/material-categories")).json() == [category]

    async def test_a_foreign_category_filters_like_an_unknown_one(
        self, client, category, sign_in_as
    ):
        await client.post("/api/materials", json=MINIMAL_PAYLOAD | {"categoryId": category["id"]})
        await sign_in_as("eve@lumen.io", "TUTOR")

        foreign, unknown = [
            await client.get("/api/materials", params={"categoryId": category_id})
            for category_id in (category["id"], uuid4())
        ]

        assert (foreign.status_code, foreign.json()) == (200, unknown.json())

    async def test_refuses_a_student_on_every_route(self, client, category, sign_in_as, answers):
        await sign_in_as("john@lumen.io", "STUDENT")
        table = [
            ("POST", "/api/material-categories", {"name": "Grammar"}),
            ("GET", "/api/material-categories", None),
            *category_routes(category["id"]),
        ]

        actual, expected = await answers(table, 403)
        assert actual == expected


class TestCreateMaterialCategory:
    async def test_creates_and_lists_coloured_categories_by_name(self, client, signed_in):
        grammar = await client.post("/api/material-categories", json={"name": "Grammar"})
        history = await client.post(
            "/api/material-categories", json={"name": "Ancient history", "color": "teal"}
        )

        assert (grammar.status_code, history.status_code) == (201, 201)
        assert (grammar.json()["color"], history.json()["color"]) == ("SLATE", "TEAL")
        assert (await client.get("/api/material-categories")).json() == [
            history.json(),
            grammar.json(),
        ]

    async def test_rejects_a_duplicate_name_of_another_casing(self, client, category):
        response = await client.post("/api/material-categories", json={"name": "GRAMMAR"})

        assert response.status_code == 409

    @pytest.mark.parametrize(
        "body",
        [{"name": "   "}, {"name": "Vocabulary", "color": "CHARTREUSE"}],
        ids=["blank-name", "colour-outside-the-palette"],
    )
    async def test_rejects_an_invalid_body(self, client, signed_in, body):
        response = await client.post("/api/material-categories", json=body)

        assert response.status_code == 400


class TestGetMaterialCategory:
    async def test_returns_the_single_category(self, client, category):
        response = await client.get(f"/api/material-categories/{category['id']}")

        assert response.status_code == 200
        assert response.json() == category


class TestUpdateMaterialCategory:
    async def test_renames_and_keeps_the_colour(self, client, signed_in):
        created = (
            await client.post(
                "/api/material-categories", json={"name": "Grammar", "color": "AMBER"}
            )
        ).json()

        response = await client.patch(
            f"/api/material-categories/{created['id']}", json={"name": "Vocabulary"}
        )

        assert response.status_code == 200
        assert (response.json()["name"], response.json()["color"]) == ("Vocabulary", "AMBER")

    async def test_recolours_without_renaming(self, client, category):
        response = await client.patch(
            f"/api/material-categories/{category['id']}", json={"color": "PINK"}
        )

        assert response.status_code == 200
        assert (response.json()["name"], response.json()["color"]) == ("Grammar", "PINK")

    @pytest.mark.parametrize("field", ["name", "color"])
    async def test_rejects_a_field_sent_as_null(self, client, category, field):
        """GIVEN a material category
        WHEN the tutor sends its name or its colour as null
        THEN the API answers 400"""
        response = await client.patch(
            f"/api/material-categories/{category['id']}", json={field: None}
        )

        assert response.status_code == 400

    async def test_rejects_a_name_another_category_already_uses(self, client, category):
        await client.post("/api/material-categories", json={"name": "Vocabulary"})

        response = await client.patch(
            f"/api/material-categories/{category['id']}", json={"name": "Vocabulary"}
        )

        assert response.status_code == 409


class TestDeleteMaterialCategory:
    async def test_removes_the_category(self, client, category):
        response = await client.delete(f"/api/material-categories/{category['id']}")

        assert response.status_code == 204
        assert (await client.get("/api/material-categories")).json() == []
        assert (await client.get(f"/api/material-categories/{category['id']}")).status_code == 404
