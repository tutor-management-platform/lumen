from datetime import timedelta

import pytest
import sqlalchemy as sa

from lumen.core.db.session import get_engine
from lumen.shared.domain.mixins import utcnow

DUE = (utcnow() + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
EMPTY = {"lessons": [], "homeworks": [], "debts": [], "month": []}


@pytest.fixture
def student_credentials() -> dict[str, str]:
    return {"email": "john@lumen.io", "password": "s3cret-password"}


@pytest.fixture
async def roster_entry(client, signed_in, student_credentials, add_to_roster) -> str:
    await client.post(
        "/api/v1/auth/register",
        json=student_credentials | {"fullName": "John Doe", "role": "STUDENT"},
    )
    return await add_to_roster(student_credentials)


@pytest.fixture
async def workspace(client, roster_entry) -> dict:
    created = await client.post(
        "/api/v1/workspaces", json={"name": "Math", "lessonPrice": "90.00", "currency": "PLN"}
    )
    workspace = created.json()["data"]
    await client.post(
        f"/api/v1/workspaces/{workspace['id']}/students", json={"tutorStudentId": roster_entry}
    )
    return workspace


@pytest.fixture
def schedule(client, workspace):
    async def run(start: timedelta, **overrides) -> dict:
        payload = {
            "workspaceId": workspace["id"],
            "scheduledStart": (utcnow() + start).isoformat(),
            "durationMinutes": 60,
        }
        response = await client.post("/api/v1/lessons", json=payload | overrides)
        assert response.status_code == 201, response.text
        return response.json()["data"]

    return run


@pytest.fixture
async def homework(client, workspace, student_credentials, sign_in_elsewhere) -> dict:
    created = await client.post(
        "/api/v1/homeworks",
        json={
            "workspaceId": workspace["id"],
            "title": "Essay",
            "description": "",
            "dueDate": DUE,
        },
    )
    homework = created.json()["data"]
    submitted = await client.post(
        f"/api/v1/homeworks/{homework['id']}/submission/submit",
        json={"answer": "Done"},
        headers=await sign_in_elsewhere(student_credentials),
    )
    assert submitted.status_code == 200, submitted.text
    return homework


@pytest.fixture
async def busy_tutor(schedule, workspace, homework) -> list[dict]:
    lessons = [
        await schedule(
            start, title=title, description="Unit 5", meetingUrl="https://meet.google.com/abc"
        )
        for start, title in (
            (timedelta(days=-10), "Old"),
            (timedelta(days=-2), "Past"),
            (timedelta(minutes=-20), "Current"),
            (timedelta(hours=2), "Next"),
            (timedelta(days=20), "Distant"),
        )
    ]
    async with get_engine().begin() as connection:
        await connection.execute(
            sa.text("UPDATE workspace_student SET added_at = :added_at"),
            {"added_at": utcnow() - timedelta(days=30)},
        )
    return lessons


# GIVEN lessons in the past, now, soon, cancelled and distant, a work handed in and a payment
# WHEN the tutor opens the dashboard
# THEN there are all lessons but the distant one, the homework to review, the debt and the month
async def test_shows_what_needs_the_attention_of_the_tutor(
    client, busy_tutor, schedule, workspace, homework, roster_entry
):
    cancelled = await schedule(
        timedelta(hours=4),
        title="Cancelled",
        description="Unit 5",
        meetingUrl="https://meet.google.com/abc",
    )
    await client.patch(
        f"/api/v1/lessons/{cancelled['id']}/status",
        json={"status": "CANCELLED", "chargeable": False},
    )
    paid = await client.post(
        "/api/v1/payments",
        json={
            "tutorStudentId": roster_entry,
            "amount": "30.00",
            "currency": "PLN",
            "method": "CASH",
            "paidOn": utcnow().date().isoformat(),
        },
    )
    assert paid.status_code == 201, paid.text
    monthly = (await client.get("/api/v1/finance/monthly?months=1")).json()["data"]

    response = await client.get("/api/v1/dashboard")

    assert response.status_code == 200
    assert response.json()["data"] == {
        "lessons": [
            {
                "id": lesson["id"],
                "title": lesson["title"],
                "description": "Unit 5",
                "workspaceId": workspace["id"],
                "workspaceName": "Math",
                "scheduledStart": lesson["scheduledStart"],
                "durationMinutes": 60,
                "status": status,
                "meetingUrl": "https://meet.google.com/abc",
            }
            for lesson, status in zip(
                [*busy_tutor[1:4], cancelled],
                ("COMPLETED", "SCHEDULED", "SCHEDULED", "CANCELLED"),
                strict=True,
            )
        ],
        "homeworks": [
            {
                "id": homework["id"],
                "title": "Essay",
                "workspaceId": workspace["id"],
                "workspaceName": "Math",
                "dueDate": DUE,
                "students": [{"fullName": "John Doe", "photoUrl": None}],
                "toReview": 1,
            }
        ],
        "debts": [
            {
                "tutorStudentId": roster_entry,
                "fullName": "John Doe",
                "currency": "PLN",
                "balance": "-150.00",
            }
        ],
        "month": [{key: row[key] for key in ("currency", "earned", "received")} for row in monthly],
    }


# GIVEN a student with a photo who attends the current lesson and has handed in a homework
# WHEN the tutor opens the dashboard and the participants of the current lesson
# THEN both have a link to the photo
async def test_shows_the_photos_of_the_students(client, busy_tutor):
    async with get_engine().begin() as connection:
        await connection.execute(
            sa.text("UPDATE \"user\" SET avatar_key = 'avatars/john.png' WHERE role = 'STUDENT'")
        )

    dashboard = (await client.get("/api/v1/dashboard")).json()["data"]
    current = dashboard["lessons"][1]
    attendance = (await client.get(f"/api/v1/lessons/{current['id']}/attendance")).json()["data"]

    photo = "https://storage.test/avatars/john.png?signature=download"
    assert current["title"] == "Current"
    assert dashboard["homeworks"][0]["students"] == [{"fullName": "John Doe", "photoUrl": photo}]
    assert [participant["photoUrl"] for participant in attendance] == [photo]


# GIVEN a tutor with lessons, homework to review and a debtor
# WHEN another tutor opens the dashboard
# THEN it is empty
async def test_hides_the_data_of_another_tutor(client, busy_tutor):
    other = {"email": "eve@lumen.io", "password": "s3cret-password"}
    await client.post("/api/v1/auth/register", json=other | {"fullName": "Eve", "role": "TUTOR"})
    await client.post("/api/v1/auth/login", json=other)

    assert (await client.get("/api/v1/dashboard")).json()["data"] == EMPTY


# GIVEN a signed-in student
# WHEN the student opens the dashboard
# THEN the API answers 403
async def test_is_tutor_only(client, roster_entry, student_credentials):
    await client.post("/api/v1/auth/login", json=student_credentials)

    assert (await client.get("/api/v1/dashboard")).status_code == 403
