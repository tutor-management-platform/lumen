from datetime import datetime

import pytest
import sqlalchemy as sa

from lumen.core.db.session import get_engine


@pytest.fixture
def student_credentials() -> dict[str, str]:
    return {"email": "john@lumen.io", "password": "s3cret-password"}


@pytest.fixture
async def student_account(client, signed_in, student_credentials) -> str:
    await client.post(
        "/api/auth/register",
        json=student_credentials | {"fullName": "John Doe", "role": "STUDENT"},
    )
    await client.post("/api/auth/login", json=student_credentials)
    student_id = (await client.get("/api/users/me")).json()["id"]

    await client.post("/api/auth/login", json=signed_in)
    return student_id


@pytest.fixture
async def roster_entry(client, student_account) -> str:
    response = await client.post("/api/students", json={"studentId": student_account})
    return response.json()["id"]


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
    await client.post("/api/auth/register", json=credentials | {"fullName": "Eve", "role": "TUTOR"})
    return credentials
