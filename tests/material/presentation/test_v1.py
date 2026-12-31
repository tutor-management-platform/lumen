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
    return (await client.post("/api/v1/materials", json=MATERIAL_PAYLOAD)).json()["data"][
        "material"
    ]


def material_routes(material_id) -> list[tuple[str, str, dict | None]]:
    return [
        ("GET", f"/api/v1/materials/{material_id}", None),
        ("GET", f"/api/v1/materials/{material_id}/download-url", None),
        ("PATCH", f"/api/v1/materials/{material_id}", {"title": "Stolen"}),
        ("DELETE", f"/api/v1/materials/{material_id}", None),
    ]


@pytest.fixture
async def category(client, signed_in) -> dict:
    return (await client.post("/api/v1/material-categories", json={"name": "Grammar"})).json()[
        "data"
    ]


def category_routes(category_id) -> list[tuple[str, str, dict | None]]:
    return [
        ("GET", f"/api/v1/material-categories/{category_id}", None),
        ("PATCH", f"/api/v1/material-categories/{category_id}", {"name": "Stolen"}),
        ("DELETE", f"/api/v1/material-categories/{category_id}", None),
    ]


class TestMaterialAccess:
    # GIVEN a material of the tutor
    # WHEN a missing material is requested on every route, then this one by another tutor
    # THEN the API answers 404 each time, and the material and its file do not change
    async def test_hides_a_missing_or_foreign_material_on_every_route(
        self, client, signed_in, material, file_storage, outbox_relay, sign_in_as, answers
    ):
        actual, expected = await answers(material_routes(uuid4()), 404)
        assert actual == expected

        await sign_in_as("eve@lumen.io", "TUTOR")
        actual, expected = await answers(material_routes(material["id"]), 404)
        assert actual == expected
        assert (await client.get("/api/v1/materials")).json()["data"]["totalElements"] == 0

        await client.post("/api/v1/auth/login", json=signed_in)
        assert (await client.get(f"/api/v1/materials/{material['id']}")).json()["data"] == material
        await outbox_relay()
        assert file_storage.deleted == []

    # GIVEN a material of the tutor
    # WHEN a student requests every material route
    # THEN the API answers 403 each time
    async def test_refuses_a_student_on_every_route(self, client, material, sign_in_as, answers):
        await sign_in_as("john@lumen.io", "STUDENT")
        table = [
            ("POST", "/api/v1/materials", MATERIAL_PAYLOAD),
            ("GET", "/api/v1/materials", None),
            *material_routes(material["id"]),
        ]

        actual, expected = await answers(table, 403)
        assert actual == expected


class TestCreateMaterial:
    # GIVEN a signed-in tutor
    # WHEN the tutor creates a material
    # THEN the API returns the material and a link to upload its file with the right type
    async def test_hands_back_the_material_and_an_upload_ticket(self, client, signed_in):
        response = await client.post("/api/v1/materials", json=MATERIAL_PAYLOAD)

        assert response.status_code == 201
        body = response.json()["data"]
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

    # GIVEN a signed-in tutor
    # WHEN the tutor creates a material with a file size of zero
    # THEN the API answers 400
    async def test_rejects_a_non_positive_size(self, client, signed_in):
        response = await client.post(
            "/api/v1/materials", json=MATERIAL_PAYLOAD | {"fileSizeBytes": 0}
        )

        assert response.status_code == 400


class TestGetMaterials:
    # GIVEN a material of the tutor
    # WHEN the tutor lists the materials and opens this one
    # THEN the list has one material, and the opened one has the same fields
    async def test_lists_and_returns_the_material(self, client, material):
        listed = (await client.get("/api/v1/materials")).json()["data"]
        single = (await client.get(f"/api/v1/materials/{material['id']}")).json()["data"]

        assert listed["totalElements"] == 1
        assert listed["content"][0]["description"] == "Bring the workbook"
        assert single == material


class TestUpdateMaterial:
    # GIVEN a material with a title and a description
    # WHEN the tutor changes the description, then the title, then sends the description as null
    # THEN each request changes only the field that was sent, and null clears the description
    async def test_writes_what_is_sent_keeps_what_is_left_out_and_clears_a_null(
        self, client, material
    ):
        path = f"/api/v1/materials/{material['id']}"

        described = (await client.patch(path, json={"description": "Updated note"})).json()["data"]
        retitled = (await client.patch(path, json={"title": "Past simple"})).json()["data"]
        cleared = (await client.patch(path, json={"description": None})).json()["data"]

        assert (described["title"], described["description"]) == (
            "Present perfect",
            "Updated note",
        )
        assert (retitled["title"], retitled["description"]) == ("Past simple", "Updated note")
        assert (cleared["title"], cleared["description"]) == ("Past simple", None)
        listed = (await client.get("/api/v1/materials")).json()["data"]["content"][0]
        assert (listed["title"], listed["description"]) == ("Past simple", None)

    # GIVEN a material
    # WHEN the tutor sends its title as null
    # THEN the API answers 400
    async def test_rejects_a_title_sent_as_null(self, client, material):
        response = await client.patch(f"/api/v1/materials/{material['id']}", json={"title": None})

        assert response.status_code == 400


class TestDownloadUrl:
    # GIVEN a material of the tutor
    # WHEN the tutor asks for a download link
    # THEN the API returns a link to the file storage
    async def test_signs_a_link_for_the_stored_file(self, client, material):
        response = await client.get(f"/api/v1/materials/{material['id']}/download-url")

        assert response.status_code == 200
        assert response.json()["data"]["url"].startswith("https://storage.test/")


class TestDeleteMaterial:
    # GIVEN a material of the tutor
    # WHEN the tutor deletes it
    # THEN the list is empty, and its file is removed from the storage only by the outbox
    async def test_removes_the_row_and_the_stored_file(
        self, client, material, file_storage, outbox_relay
    ):
        response = await client.delete(f"/api/v1/materials/{material['id']}")

        assert response.status_code == 204
        assert file_storage.deleted == []
        await outbox_relay()
        assert len(file_storage.deleted) == 1
        assert file_storage.deleted == list(file_storage.reserved)
        assert (await client.get("/api/v1/materials")).json()["data"]["totalElements"] == 0


class TestCategoryAccess:
    # GIVEN a category of the tutor
    # WHEN a missing category is requested on every route, then this one by another tutor
    # THEN the API answers 404 each time, also when a material is put in it, and nothing changes
    async def test_hides_a_missing_or_foreign_category_on_every_route(
        self, client, signed_in, category, sign_in_as, answers
    ):
        actual, expected = await answers(category_routes(uuid4()), 404)
        assert actual == expected

        await sign_in_as("eve@lumen.io", "TUTOR")
        actual, expected = await answers(category_routes(category["id"]), 404)
        assert actual == expected
        filed = await client.post(
            "/api/v1/materials", json=MINIMAL_PAYLOAD | {"categoryId": category["id"]}
        )
        assert filed.status_code == 404
        own = (await client.post("/api/v1/materials", json=MINIMAL_PAYLOAD)).json()["data"][
            "material"
        ]
        moved = await client.patch(
            f"/api/v1/materials/{own['id']}", json={"categoryId": category["id"]}
        )
        assert moved.status_code == 404

        await client.post("/api/v1/auth/login", json=signed_in)
        assert (await client.get("/api/v1/material-categories")).json()["data"] == [category]

    # GIVEN a category of the tutor with a material in it
    # WHEN another tutor filters the materials by this category and by an unknown one
    # THEN both answers are the same
    async def test_a_foreign_category_filters_like_an_unknown_one(
        self, client, category, sign_in_as
    ):
        await client.post(
            "/api/v1/materials", json=MINIMAL_PAYLOAD | {"categoryId": category["id"]}
        )
        await sign_in_as("eve@lumen.io", "TUTOR")

        foreign, unknown = [
            await client.get("/api/v1/materials", params={"categoryId": category_id})
            for category_id in (category["id"], uuid4())
        ]

        assert (foreign.status_code, foreign.json()["data"]) == (200, unknown.json()["data"])

    # GIVEN a category of the tutor
    # WHEN a student requests every category route
    # THEN the API answers 403 each time
    async def test_refuses_a_student_on_every_route(self, client, category, sign_in_as, answers):
        await sign_in_as("john@lumen.io", "STUDENT")
        table = [
            ("POST", "/api/v1/material-categories", {"name": "Grammar"}),
            ("GET", "/api/v1/material-categories", None),
            *category_routes(category["id"]),
        ]

        actual, expected = await answers(table, 403)
        assert actual == expected


class TestCreateMaterialCategory:
    # GIVEN a signed-in tutor
    # WHEN the tutor creates a category without a colour and one with a colour
    # THEN the first gets the default colour, and the list is ordered by name
    async def test_creates_and_lists_coloured_categories_by_name(self, client, signed_in):
        grammar = await client.post("/api/v1/material-categories", json={"name": "Grammar"})
        history = await client.post(
            "/api/v1/material-categories", json={"name": "Ancient history", "color": "teal"}
        )

        assert (grammar.status_code, history.status_code) == (201, 201)
        assert (grammar.json()["data"]["color"], history.json()["data"]["color"]) == (
            "SLATE",
            "TEAL",
        )
        assert (await client.get("/api/v1/material-categories")).json()["data"] == [
            history.json()["data"],
            grammar.json()["data"],
        ]

    # GIVEN a category named Grammar
    # WHEN the tutor creates a category with the same name in upper case
    # THEN the API answers 409
    async def test_rejects_a_duplicate_name_of_another_casing(self, client, category):
        response = await client.post("/api/v1/material-categories", json={"name": "GRAMMAR"})

        assert response.status_code == 409

    # GIVEN a signed-in tutor
    # WHEN the tutor creates a category with a blank name or an unknown colour
    # THEN the API answers 400
    @pytest.mark.parametrize(
        "body",
        [{"name": "   "}, {"name": "Vocabulary", "color": "CHARTREUSE"}],
        ids=["blank-name", "colour-outside-the-palette"],
    )
    async def test_rejects_an_invalid_body(self, client, signed_in, body):
        response = await client.post("/api/v1/material-categories", json=body)

        assert response.status_code == 400


class TestGetMaterialCategory:
    # GIVEN a category of the tutor
    # WHEN the tutor opens it by id
    # THEN the API returns the same category
    async def test_returns_the_single_category(self, client, category):
        response = await client.get(f"/api/v1/material-categories/{category['id']}")

        assert response.status_code == 200
        assert response.json()["data"] == category


class TestUpdateMaterialCategory:
    # GIVEN a category with the amber colour
    # WHEN the tutor changes only its name
    # THEN the name changes, and the colour stays amber
    async def test_renames_and_keeps_the_colour(self, client, signed_in):
        created = (
            await client.post(
                "/api/v1/material-categories", json={"name": "Grammar", "color": "AMBER"}
            )
        ).json()["data"]

        response = await client.patch(
            f"/api/v1/material-categories/{created['id']}", json={"name": "Vocabulary"}
        )

        assert response.status_code == 200
        assert (response.json()["data"]["name"], response.json()["data"]["color"]) == (
            "Vocabulary",
            "AMBER",
        )

    # GIVEN a category named Grammar
    # WHEN the tutor changes only its colour
    # THEN the colour changes, and the name stays
    async def test_recolours_without_renaming(self, client, category):
        response = await client.patch(
            f"/api/v1/material-categories/{category['id']}", json={"color": "PINK"}
        )

        assert response.status_code == 200
        assert (response.json()["data"]["name"], response.json()["data"]["color"]) == (
            "Grammar",
            "PINK",
        )

    # GIVEN a material category
    # WHEN the tutor sends its name or its colour as null
    # THEN the API answers 400
    @pytest.mark.parametrize("field", ["name", "color"])
    async def test_rejects_a_field_sent_as_null(self, client, category, field):
        response = await client.patch(
            f"/api/v1/material-categories/{category['id']}", json={field: None}
        )

        assert response.status_code == 400

    # GIVEN two categories of the tutor
    # WHEN the tutor renames one of them to the name of the other
    # THEN the API answers 409
    async def test_rejects_a_name_another_category_already_uses(self, client, category):
        await client.post("/api/v1/material-categories", json={"name": "Vocabulary"})

        response = await client.patch(
            f"/api/v1/material-categories/{category['id']}", json={"name": "Vocabulary"}
        )

        assert response.status_code == 409


class TestDeleteMaterialCategory:
    # GIVEN a category of the tutor
    # WHEN the tutor deletes it
    # THEN the API answers 204, and the category is neither listed nor opened by id
    async def test_removes_the_category(self, client, category):
        response = await client.delete(f"/api/v1/material-categories/{category['id']}")

        assert response.status_code == 204
        assert (await client.get("/api/v1/material-categories")).json()["data"] == []
        assert (
            await client.get(f"/api/v1/material-categories/{category['id']}")
        ).status_code == 404
