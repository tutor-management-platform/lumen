from datetime import datetime, timedelta

import pytest
import sqlalchemy as sa

from lumen.core.db.session import get_engine
from lumen.shared.domain.mixins import utcnow


@pytest.fixture
def student_credentials() -> dict[str, str]:
    return {"email": "john@lumen.io", "password": "s3cret-password"}


@pytest.fixture
async def student_account(client, signed_in, student_credentials) -> str:
    await client.post(
        "/api/v1/auth/register",
        json=student_credentials | {"fullName": "John Doe", "role": "STUDENT"},
    )
    await client.post("/api/v1/auth/login", json=student_credentials)
    student_id = (await client.get("/api/v1/users/me")).json()["data"]["id"]

    await client.post("/api/v1/auth/login", json=signed_in)
    return student_id


@pytest.fixture
async def roster_entry(student_account, student_credentials, add_to_roster) -> str:
    return await add_to_roster(student_credentials)


@pytest.fixture
def payload(roster_entry) -> dict:
    return {
        "tutorStudentId": roster_entry,
        "amount": "200.00",
        "currency": "PLN",
        "method": "CASH",
        "paidOn": "2026-11-05",
    }


@pytest.fixture
def backdate_memberships():
    async def run(added_at: datetime) -> None:
        async with get_engine().begin() as connection:
            await connection.execute(
                sa.text("UPDATE workspace_student SET added_at = :added_at"),
                {"added_at": added_at},
            )

    return run


@pytest.fixture
async def other_tutor(client, signed_in) -> dict[str, str]:
    credentials = {"email": "eve@lumen.io", "password": "s3cret-password"}
    await client.post(
        "/api/v1/auth/register", json=credentials | {"fullName": "Eve", "role": "TUTOR"}
    )
    return credentials


@pytest.fixture
async def workspace(client, roster_entry) -> dict:
    workspace = (
        await client.post(
            "/api/v1/workspaces", json={"name": "Math", "lessonPrice": "90.00", "currency": "PLN"}
        )
    ).json()["data"]
    await client.post(
        f"/api/v1/workspaces/{workspace['id']}/students", json={"tutorStudentId": roster_entry}
    )
    return workspace


@pytest.fixture
def schedule(client, workspace):
    async def run(days_ago: int, **overrides) -> dict:
        start = (utcnow() - timedelta(days=days_ago)).isoformat()
        payload = {"workspaceId": workspace["id"], "scheduledStart": start, "durationMinutes": 60}
        response = await client.post("/api/v1/lessons", json=payload | overrides)
        assert response.status_code == 201, response.text
        return response.json()["data"]

    return run


@pytest.fixture
async def charged_lessons(schedule, backdate_memberships) -> list[dict]:
    lessons = [await schedule(days_ago) for days_ago in (3, 2)]
    await backdate_memberships(utcnow() - timedelta(days=30))
    return lessons
