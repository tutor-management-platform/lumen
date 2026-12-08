import pytest


@pytest.fixture
async def workspace(client, signed_in):
    response = await client.post(
        "/api/workspaces",
        json={
            "name": "Math",
            "description": "Evening group",
        },
    )
    return response.json()


@pytest.fixture
async def homework(client, signed_in, workspace):
    response = await client.post(
        "/api/homeworks",
        json={
            "workspaceId": workspace["id"],
            "title": "Math HW 1",
            "description": "Solve everything",
            "dueDate": "2025-01-01T00:00:00Z",
        },
    )
    return response.json()


class TestHomeworkEndpoints:
    async def test_create_homework(self, client, signed_in, workspace):
        response = await client.post(
            "/api/homeworks",
            json={
                "workspaceId": workspace["id"],
                "title": "Test HW",
                "description": "Desc",
            },
        )
        assert response.status_code == 201
        body = response.json()
        assert body["title"] == "Test HW"
        assert body["workspaceId"] == workspace["id"]
        assert body["status"] == "TODO"

    async def test_get_homeworks(self, client, signed_in, homework):
        response = await client.get("/api/homeworks")
        assert response.status_code == 200
        body = response.json()
        assert body["totalElements"] >= 1

        response = await client.get(f"/api/homeworks?workspaceId={homework['workspaceId']}")
        assert response.status_code == 200
        assert response.json()["totalElements"] >= 1

    async def test_answers_404_for_the_homeworks_of_a_foreign_workspace(self, client, homework):
        other = {"email": "eve@lumen.io", "password": "s3cret-password"}
        await client.post("/api/auth/register", json=other | {"fullName": "Eve", "role": "TUTOR"})
        await client.post("/api/auth/login", json=other)

        response = await client.get(f"/api/homeworks?workspaceId={homework['workspaceId']}")

        assert response.status_code == 404

    async def test_update_homework(self, client, signed_in, homework):
        response = await client.patch(
            f"/api/homeworks/{homework['id']}",
            json={
                "title": "Updated HW",
                "status": "COMPLETED",
            },
        )
        assert response.status_code == 204

        # Verify it updated
        res = await client.get("/api/homeworks")
        updated = next(h for h in res.json()["content"] if h["id"] == homework["id"])
        assert updated["title"] == "Updated HW"
        assert updated["status"] == "COMPLETED"

    async def test_delete_homework(self, client, signed_in, homework):
        response = await client.delete(f"/api/homeworks/{homework['id']}")
        assert response.status_code == 204

        # Verify deletion
        res = await client.get("/api/homeworks")
        assert not any(h["id"] == homework["id"] for h in res.json()["content"])
