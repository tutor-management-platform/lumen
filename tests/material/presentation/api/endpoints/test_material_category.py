from uuid import uuid4

import pytest

PAYLOAD = {
    "title": "Present perfect",
    "fileName": "present-perfect.pdf",
    "mimeType": "application/pdf",
    "fileSizeBytes": 24_576,
}


@pytest.fixture
async def category(client, signed_in) -> dict:
    return (await client.post("/api/material-categories", json={"name": "Grammar"})).json()


def routes(category_id) -> list[tuple[str, str, dict | None]]:
    return [
        ("GET", f"/api/material-categories/{category_id}", None),
        ("PATCH", f"/api/material-categories/{category_id}", {"name": "Stolen"}),
        ("DELETE", f"/api/material-categories/{category_id}", None),
    ]


class TestAccess:
    async def test_hides_a_missing_or_foreign_category_on_every_route(
        self, client, signed_in, category, sign_in_as, answers
    ):
        actual, expected = await answers(routes(uuid4()), 404)
        assert actual == expected

        await sign_in_as("eve@lumen.io", "TUTOR")
        actual, expected = await answers(routes(category["id"]), 404)
        assert actual == expected
        filed = await client.post("/api/materials", json=PAYLOAD | {"categoryId": category["id"]})
        assert filed.status_code == 404
        own = (await client.post("/api/materials", json=PAYLOAD)).json()["material"]
        moved = await client.patch(
            f"/api/materials/{own['id']}", json={"categoryId": category["id"]}
        )
        assert moved.status_code == 404

        await client.post("/api/auth/login", json=signed_in)
        assert (await client.get("/api/material-categories")).json() == [category]

    async def test_refuses_a_student_on_every_route(self, client, category, sign_in_as, answers):
        await sign_in_as("john@lumen.io", "STUDENT")
        table = [
            ("POST", "/api/material-categories", {"name": "Grammar"}),
            ("GET", "/api/material-categories", None),
            *routes(category["id"]),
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
