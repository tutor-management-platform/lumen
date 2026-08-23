from uuid import uuid4

import pytest

SCHEDULED_START = "2026-09-01T17:00:00Z"


@pytest.fixture
def payload() -> dict:
    return {"scheduledStart": SCHEDULED_START, "durationMinutes": 60}


@pytest.fixture
async def workspace(client, signed_in) -> dict:
    return (await client.post("/api/workspaces", json={"name": "Math"})).json()


@pytest.fixture
async def lesson(client, signed_in, payload) -> dict:
    return (await client.post("/api/lessons", json=payload)).json()


class TestCreateLesson:
    async def test_creates_a_standalone_lesson(self, client, signed_in, payload):
        response = await client.post("/api/lessons", json=payload)

        assert response.status_code == 201
        body = response.json()
        assert body["workspaceId"] is None
        assert body["durationMinutes"] == 60
        assert body["status"] == "SCHEDULED"
        assert body["scheduledStart"] == SCHEDULED_START

    async def test_creates_a_lesson_inside_a_workspace(self, client, workspace, payload):
        body = (
            await client.post("/api/lessons", json=payload | {"workspaceId": workspace["id"]})
        ).json()

        assert body["workspaceId"] == workspace["id"]

    async def test_keeps_the_optional_fields(self, client, signed_in, payload):
        response = await client.post(
            "/api/lessons",
            json=payload
            | {
                "title": "Past simple",
                "description": "Bring the workbook",
                "meetingUrl": "https://meet.lumen.io/abc",
                "price": "150.00",
                "currency": "PLN",
            },
        )

        body = response.json()
        assert body["title"] == "Past simple"
        assert body["description"] == "Bring the workbook"
        assert body["meetingUrl"] == "https://meet.lumen.io/abc"
        assert body["price"] == "150.00"
        assert body["currency"] == "PLN"

    async def test_inherits_the_workspace_price(self, client, signed_in, payload):
        workspace = (
            await client.post(
                "/api/workspaces", json={"name": "Math", "lessonPrice": "90.00", "currency": "PLN"}
            )
        ).json()

        body = (
            await client.post("/api/lessons", json=payload | {"workspaceId": workspace["id"]})
        ).json()

        assert body["price"] == "90.00"
        assert body["currency"] == "PLN"

    async def test_leaves_the_optional_fields_empty(self, client, signed_in, payload):
        body = (await client.post("/api/lessons", json=payload)).json()

        assert body["title"] is None
        assert body["description"] is None
        assert body["meetingUrl"] is None
        assert body["price"] is None
        assert body["currency"] is None

    async def test_serialises_the_timestamps_as_utc(self, client, signed_in, payload):
        body = (await client.post("/api/lessons", json=payload)).json()

        assert body["createdAt"].endswith("Z")
        assert body["updatedAt"].endswith("Z")

    async def test_answers_404_for_an_unknown_workspace(self, client, signed_in, payload):
        response = await client.post("/api/lessons", json=payload | {"workspaceId": str(uuid4())})

        assert response.status_code == 404

    async def test_rejects_a_price_without_a_currency(self, client, signed_in, payload):
        response = await client.post("/api/lessons", json=payload | {"price": "150.00"})

        assert response.status_code == 400

    async def test_rejects_a_currency_without_a_price(self, client, signed_in, payload):
        response = await client.post("/api/lessons", json=payload | {"currency": "PLN"})

        assert response.status_code == 400

    @pytest.mark.parametrize("duration", [0, -30])
    async def test_rejects_a_non_positive_duration(self, client, signed_in, payload, duration):
        response = await client.post("/api/lessons", json=payload | {"durationMinutes": duration})

        assert response.status_code == 400

    async def test_rejects_a_naive_scheduled_start(self, client, signed_in, payload):
        response = await client.post(
            "/api/lessons", json=payload | {"scheduledStart": "2026-09-01T17:00:00"}
        )

        assert response.status_code == 400

    @pytest.mark.parametrize("title", ["", "   ", "x" * 256])
    async def test_rejects_an_unusable_title(self, client, signed_in, payload, title):
        response = await client.post("/api/lessons", json=payload | {"title": title})

        assert response.status_code == 400

    async def test_requires_authentication(self, client, payload):
        response = await client.post("/api/lessons", json=payload)

        assert response.status_code == 401


class TestGetLessons:
    async def test_lists_the_lessons_inside_the_range(self, client, signed_in, payload):
        await client.post("/api/lessons", json=payload | {"title": "Inside"})
        await client.post("/api/lessons", json=payload | {"scheduledStart": "2026-10-01T17:00:00Z"})

        response = await client.get(
            "/api/lessons", params={"from": "2026-09-01T00:00:00Z", "to": "2026-09-02T00:00:00Z"}
        )

        assert response.status_code == 200
        body = response.json()
        assert [lesson["title"] for lesson in body] == ["Inside"]

    async def test_orders_the_lessons_by_start(self, client, signed_in, payload):
        await client.post("/api/lessons", json=payload | {"scheduledStart": "2026-09-01T18:00:00Z"})
        await client.post("/api/lessons", json=payload | {"scheduledStart": "2026-09-01T09:00:00Z"})

        body = (
            await client.get(
                "/api/lessons",
                params={"from": "2026-09-01T00:00:00Z", "to": "2026-09-02T00:00:00Z"},
            )
        ).json()

        assert [lesson["scheduledStart"] for lesson in body] == [
            "2026-09-01T09:00:00Z",
            "2026-09-01T18:00:00Z",
        ]

    async def test_answers_an_empty_list_for_a_quiet_range(self, client, signed_in, payload):
        await client.post("/api/lessons", json=payload)

        body = (
            await client.get(
                "/api/lessons",
                params={"from": "2026-10-01T00:00:00Z", "to": "2026-10-02T00:00:00Z"},
            )
        ).json()

        assert body == []

    async def test_filters_by_workspace(self, client, workspace, payload):
        await client.post("/api/lessons", json=payload | {"workspaceId": workspace["id"]})
        await client.post("/api/lessons", json=payload)

        body = (
            await client.get(
                "/api/lessons",
                params={
                    "from": "2026-09-01T00:00:00Z",
                    "to": "2026-09-02T00:00:00Z",
                    "workspaceId": workspace["id"],
                },
            )
        ).json()

        assert [lesson["workspaceId"] for lesson in body] == [workspace["id"]]

    async def test_filters_by_status(self, client, signed_in, payload):
        await client.post("/api/lessons", json=payload)

        body = (
            await client.get(
                "/api/lessons",
                params={
                    "from": "2026-09-01T00:00:00Z",
                    "to": "2026-09-02T00:00:00Z",
                    "status": "SCHEDULED",
                },
            )
        ).json()

        assert len(body) == 1

    async def test_rejects_an_unknown_status(self, client, signed_in):
        response = await client.get(
            "/api/lessons",
            params={
                "from": "2026-09-01T00:00:00Z",
                "to": "2026-09-02T00:00:00Z",
                "status": "CANCELLED",
            },
        )

        assert response.status_code == 400

    async def test_rejects_a_reversed_range(self, client, signed_in):
        response = await client.get(
            "/api/lessons", params={"from": "2026-09-02T00:00:00Z", "to": "2026-09-01T00:00:00Z"}
        )

        assert response.status_code == 400

    async def test_rejects_a_range_beyond_the_cap(self, client, signed_in):
        response = await client.get(
            "/api/lessons", params={"from": "2026-01-01T00:00:00Z", "to": "2026-06-01T00:00:00Z"}
        )

        assert response.status_code == 400

    async def test_rejects_a_naive_range(self, client, signed_in):
        response = await client.get(
            "/api/lessons", params={"from": "2026-09-01T00:00:00", "to": "2026-09-02T00:00:00"}
        )

        assert response.status_code == 400

    async def test_requires_the_range(self, client, signed_in):
        response = await client.get("/api/lessons")

        assert response.status_code == 400

    async def test_requires_authentication(self, client):
        response = await client.get(
            "/api/lessons", params={"from": "2026-09-01T00:00:00Z", "to": "2026-09-02T00:00:00Z"}
        )

        assert response.status_code == 401

    async def test_answers_the_calendar_shape_only(self, client, signed_in, payload):
        await client.post("/api/lessons", json=payload | {"description": "Bring the workbook"})

        body = (
            await client.get(
                "/api/lessons",
                params={"from": "2026-09-01T00:00:00Z", "to": "2026-09-02T00:00:00Z"},
            )
        ).json()

        assert set(body[0]) == {
            "id",
            "workspaceId",
            "title",
            "scheduledStart",
            "durationMinutes",
            "status",
        }


class TestGetLesson:
    async def test_answers_the_lesson(self, client, lesson):
        response = await client.get(f"/api/lessons/{lesson['id']}")

        assert response.status_code == 200
        assert response.json() == lesson

    async def test_answers_404_for_an_unknown_lesson(self, client, signed_in):
        assert (await client.get(f"/api/lessons/{uuid4()}")).status_code == 404

    async def test_requires_authentication(self, client, lesson):
        client.cookies.clear()

        assert (await client.get(f"/api/lessons/{lesson['id']}")).status_code == 401


class TestUpdateLesson:
    async def test_writes_the_fields_given(self, client, lesson):
        response = await client.patch(
            f"/api/lessons/{lesson['id']}",
            json={
                "title": "Past simple",
                "durationMinutes": 90,
                "price": "150.00",
                "currency": "PLN",
            },
        )

        assert response.status_code == 200
        body = response.json()
        assert body["title"] == "Past simple"
        assert body["durationMinutes"] == 90
        assert body["price"] == "150.00"
        assert body["currency"] == "PLN"

    async def test_keeps_the_fields_left_out(self, client, lesson):
        await client.patch(f"/api/lessons/{lesson['id']}", json={"title": "Past simple"})

        body = (await client.patch(f"/api/lessons/{lesson['id']}", json={})).json()

        assert body["title"] == "Past simple"
        assert body["scheduledStart"] == SCHEDULED_START
        assert body["durationMinutes"] == 60

    async def test_moves_the_lesson_to_the_workspace(self, client, workspace, payload):
        lesson = (await client.post("/api/lessons", json=payload)).json()

        body = (
            await client.patch(
                f"/api/lessons/{lesson['id']}", json={"workspaceId": workspace["id"]}
            )
        ).json()

        assert body["workspaceId"] == workspace["id"]

    async def test_answers_404_for_an_unknown_workspace(self, client, lesson):
        response = await client.patch(
            f"/api/lessons/{lesson['id']}", json={"workspaceId": str(uuid4())}
        )

        assert response.status_code == 404

    async def test_answers_404_for_an_unknown_lesson(self, client, signed_in):
        assert (await client.patch(f"/api/lessons/{uuid4()}", json={})).status_code == 404

    async def test_rejects_a_price_without_a_currency(self, client, lesson):
        response = await client.patch(f"/api/lessons/{lesson['id']}", json={"price": "150.00"})

        assert response.status_code == 400

    @pytest.mark.parametrize("duration", [0, -30])
    async def test_rejects_a_non_positive_duration(self, client, lesson, duration):
        response = await client.patch(
            f"/api/lessons/{lesson['id']}", json={"durationMinutes": duration}
        )

        assert response.status_code == 400

    async def test_requires_authentication(self, client, lesson):
        client.cookies.clear()

        assert (await client.patch(f"/api/lessons/{lesson['id']}", json={})).status_code == 401


class TestDeleteLesson:
    async def test_removes_the_lesson(self, client, lesson):
        response = await client.delete(f"/api/lessons/{lesson['id']}")

        assert response.status_code == 204
        assert (await client.get(f"/api/lessons/{lesson['id']}")).status_code == 404

    async def test_answers_404_for_an_unknown_lesson(self, client, signed_in):
        assert (await client.delete(f"/api/lessons/{uuid4()}")).status_code == 404

    async def test_requires_authentication(self, client, lesson):
        client.cookies.clear()

        assert (await client.delete(f"/api/lessons/{lesson['id']}")).status_code == 401
