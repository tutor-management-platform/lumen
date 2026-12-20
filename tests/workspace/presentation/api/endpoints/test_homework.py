import pytest


@pytest.fixture
async def workspace(client, tutor) -> dict:
    response = await client.post("/api/workspaces", json={"name": "Math"}, headers=tutor)
    return response.json()


@pytest.fixture
async def homework(client, tutor, workspace) -> dict:
    response = await client.post(
        "/api/homeworks",
        json={
            "workspaceId": workspace["id"],
            "title": "Past simple",
            "description": "Exercises 1-5",
            "dueDate": "2026-11-20T18:00:00Z",
        },
        headers=tutor,
    )
    assert response.status_code == 201
    return response.json()


async def titles(client, headers, query: str = "") -> list[tuple[str, str]]:
    response = await client.get(f"/api/homeworks{query}", headers=headers)
    assert response.status_code == 200
    return [(item["title"], item["status"]) for item in response.json()["content"]]


class TestCreate:
    async def test_creates_a_homework_to_do(self, homework, workspace):
        assert {k: homework[k] for k in ("workspaceId", "title", "description", "status")} == {
            "workspaceId": workspace["id"],
            "title": "Past simple",
            "description": "Exercises 1-5",
            "status": "TODO",
        }

    async def test_rejects_an_empty_title(self, client, tutor, workspace):
        response = await client.post(
            "/api/homeworks",
            json={"workspaceId": workspace["id"], "title": "", "description": "Write it"},
            headers=tutor,
        )

        assert response.status_code == 400

    async def test_answers_404_for_another_tutors_workspace(self, client, workspace, other_tutor):
        response = await client.post(
            "/api/homeworks",
            json={"workspaceId": workspace["id"], "title": "Essay", "description": "Write it"},
            headers=other_tutor,
        )

        assert response.status_code == 404


class TestList:
    async def test_lists_the_homework_of_every_and_of_one_workspace(self, client, tutor, homework):
        assert await titles(client, tutor) == [("Past simple", "TODO")]
        assert await titles(client, tutor, f"?workspaceId={homework['workspaceId']}") == [
            ("Past simple", "TODO")
        ]

    async def test_hides_the_homework_from_another_tutor(self, client, homework, other_tutor):
        assert await titles(client, other_tutor) == []
        response = await client.get(
            f"/api/homeworks?workspaceId={homework['workspaceId']}", headers=other_tutor
        )
        assert response.status_code == 404


class TestUpdate:
    async def test_changes_the_title_and_status(self, client, tutor, homework):
        response = await client.patch(
            f"/api/homeworks/{homework['id']}",
            json={"title": "Irregular verbs", "status": "COMPLETED"},
            headers=tutor,
        )

        assert response.status_code == 204
        assert await titles(client, tutor) == [("Irregular verbs", "COMPLETED")]

    async def test_answers_404_for_another_tutors_homework(self, client, homework, other_tutor):
        response = await client.patch(
            f"/api/homeworks/{homework['id']}", json={"title": "Mine"}, headers=other_tutor
        )

        assert response.status_code == 404


class TestDelete:
    async def test_deletes_the_homework(self, client, tutor, homework):
        response = await client.delete(f"/api/homeworks/{homework['id']}", headers=tutor)

        assert response.status_code == 204
        assert await titles(client, tutor) == []

    async def test_answers_404_for_another_tutors_homework(
        self, client, tutor, homework, other_tutor
    ):
        response = await client.delete(f"/api/homeworks/{homework['id']}", headers=other_tutor)

        assert response.status_code == 404
        assert await titles(client, tutor) == [("Past simple", "TODO")]
