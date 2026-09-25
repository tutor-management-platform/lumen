from uuid import uuid4

import pytest


@pytest.fixture
async def category(client, signed_in) -> dict:
    return (await client.post("/api/material-categories", json={"name": "Grammar"})).json()


class TestCreateMaterialCategory:
    async def test_creates_a_category(self, client, signed_in):
        response = await client.post("/api/material-categories", json={"name": "Grammar"})

        assert response.status_code == 201
        body = response.json()
        assert body["name"] == "Grammar"
        assert (await client.get("/api/material-categories")).json() == [body]

    async def test_rejects_a_duplicate_name_of_another_casing(self, client, category):
        response = await client.post("/api/material-categories", json={"name": "GRAMMAR"})

        assert response.status_code == 409

    @pytest.mark.parametrize("name", ["", "   ", "x" * 101])
    async def test_rejects_an_unusable_name(self, client, signed_in, name):
        response = await client.post("/api/material-categories", json={"name": name})

        assert response.status_code == 400

    async def test_rejects_an_anonymous_caller(self, client):
        response = await client.post("/api/material-categories", json={"name": "Grammar"})

        assert response.status_code == 401


class TestGetMaterialCategories:
    async def test_lists_the_categories_by_name(self, client, category):
        await client.post("/api/material-categories", json={"name": "Ancient history"})

        response = await client.get("/api/material-categories")

        assert response.status_code == 200
        assert [item["name"] for item in response.json()] == ["Ancient history", "Grammar"]

    async def test_returns_the_single_category(self, client, category):
        response = await client.get(f"/api/material-categories/{category['id']}")

        assert response.status_code == 200
        assert response.json()["name"] == "Grammar"

    async def test_reports_an_unknown_category_as_missing(self, client, signed_in):
        response = await client.get(f"/api/material-categories/{uuid4()}")

        assert response.status_code == 404


class TestUpdateMaterialCategory:
    async def test_renames_the_category(self, client, category):
        response = await client.patch(
            f"/api/material-categories/{category['id']}", json={"name": "Vocabulary"}
        )

        assert response.status_code == 200
        assert response.json()["name"] == "Vocabulary"

    async def test_rejects_a_name_another_category_already_uses(self, client, category):
        await client.post("/api/material-categories", json={"name": "Vocabulary"})

        response = await client.patch(
            f"/api/material-categories/{category['id']}", json={"name": "Vocabulary"}
        )

        assert response.status_code == 409

    async def test_reports_an_unknown_category_as_missing(self, client, signed_in):
        response = await client.patch(
            f"/api/material-categories/{uuid4()}", json={"name": "Vocabulary"}
        )

        assert response.status_code == 404


class TestDeleteMaterialCategory:
    async def test_removes_the_category(self, client, category):
        response = await client.delete(f"/api/material-categories/{category['id']}")

        assert response.status_code == 204
        assert (await client.get("/api/material-categories")).json() == []
        assert (await client.get(f"/api/material-categories/{category['id']}")).status_code == 404

    async def test_reports_an_unknown_category_as_missing(self, client, signed_in):
        response = await client.delete(f"/api/material-categories/{uuid4()}")

        assert response.status_code == 404


class TestCategoryColor:
    async def test_starts_a_category_neutral(self, client, category):
        assert category["color"] == "SLATE"

    async def test_keeps_the_chosen_colour(self, client, signed_in):
        response = await client.post(
            "/api/material-categories", json={"name": "Vocabulary", "color": "TEAL"}
        )

        assert response.status_code == 201
        assert response.json()["color"] == "TEAL"

    async def test_accepts_the_colour_in_any_casing(self, client, signed_in):
        response = await client.post(
            "/api/material-categories", json={"name": "Vocabulary", "color": "teal"}
        )

        assert response.json()["color"] == "TEAL"

    async def test_rejects_a_colour_outside_the_palette(self, client, signed_in):
        response = await client.post(
            "/api/material-categories", json={"name": "Vocabulary", "color": "CHARTREUSE"}
        )

        assert response.status_code == 400

    async def test_recolours_without_renaming(self, client, category):
        response = await client.patch(
            f"/api/material-categories/{category['id']}", json={"color": "PINK"}
        )

        assert response.status_code == 200
        body = response.json()
        assert body["color"] == "PINK"
        assert body["name"] == category["name"]

    async def test_keeps_the_colour_a_rename_leaves_out(self, client, signed_in):
        created = (
            await client.post(
                "/api/material-categories", json={"name": "Grammar", "color": "AMBER"}
            )
        ).json()

        response = await client.patch(
            f"/api/material-categories/{created['id']}", json={"name": "Vocabulary"}
        )

        body = response.json()
        assert body["name"] == "Vocabulary"
        assert body["color"] == "AMBER"

    async def test_lists_the_colour(self, client, category):
        listed = (await client.get("/api/material-categories")).json()

        assert [item["color"] for item in listed] == ["SLATE"]
