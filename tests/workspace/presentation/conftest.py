from datetime import datetime

import pytest

from lumen.core.db.session import get_session_factory
from lumen.shared.domain.ids import UserId
from lumen.student.domain.student import TutorStudent
from lumen.student.infrastructure.repositories import SqlAlchemyTutorStudentRepository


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
async def rostered_student(student_account, student_credentials, add_to_roster) -> str:
    return await add_to_roster(student_credentials)


@pytest.fixture
async def workspace(client, signed_in) -> dict:
    response = await client.post("/api/v1/workspaces", json={"name": "Math"})
    return response.json()["data"]


@pytest.fixture
async def workspace_with_member(client, workspace, rostered_student) -> dict:
    await client.post(
        f"/api/v1/workspaces/{workspace['id']}/students", json={"tutorStudentId": rostered_student}
    )
    return workspace


@pytest.fixture
async def material(client, signed_in) -> dict:
    response = await client.post(
        "/api/v1/materials",
        json={
            "title": "Present perfect",
            "description": "Bring the workbook",
            "fileName": "present-perfect.pdf",
            "mimeType": "application/pdf",
            "fileSizeBytes": 24_576,
        },
    )
    return response.json()["data"]["material"]


@pytest.fixture
async def workspace_with_material(client, workspace, material) -> dict:
    await client.post(
        f"/api/v1/workspaces/{workspace['id']}/materials", json={"materialId": material["id"]}
    )
    return workspace


async def bearer(client, email: str, ip: str, role: str | None = None) -> dict[str, str]:
    credentials = {"email": email, "password": "s3cret-password"}
    if role:
        await client.post(
            "/api/v1/auth/register",
            json=credentials | {"fullName": "Someone", "role": role},
            headers={"X-Forwarded-For": ip},
        )
    response = await client.post(
        "/api/v1/auth/login", json=credentials, headers={"X-Forwarded-For": ip}
    )
    assert response.status_code == 204
    return {"Authorization": f"Bearer {response.cookies['access_token']}"}


@pytest.fixture
async def tutor(client) -> dict[str, str]:
    return await bearer(client, "ada@lumen.io", "203.0.113.20", role="TUTOR")


@pytest.fixture
async def other_tutor(client) -> dict[str, str]:
    return await bearer(client, "eve@lumen.io", "203.0.113.21", role="TUTOR")


@pytest.fixture
async def student(client) -> dict[str, str]:
    return await bearer(client, "john@lumen.io", "203.0.113.22", role="STUDENT")


async def outcomes(client, table, hidden_id: str, headers=None) -> dict[str, tuple[int, str]]:
    found = {}
    for method, path, body in table:
        response = await client.request(method, path, json=body, headers=headers)
        message = response.json()["message"] if response.is_error else ""
        found[f"{method} {path.replace(hidden_id, '<id>')}"] = (
            response.status_code,
            message.replace(hidden_id, "<id>"),
        )
    return found


async def homework_of(client, headers, due: datetime | None = None) -> str:
    workspace = (
        await client.post("/api/v1/workspaces", json={"name": "Math"}, headers=headers)
    ).json()["data"]
    body = {"workspaceId": workspace["id"], "title": "Essay", "description": "Write it"}
    if due is not None:
        body["dueDate"] = due.isoformat()
    response = await client.post("/api/v1/homeworks", json=body, headers=headers)
    return response.json()["data"]["id"]


async def enrol(client, homework_id: str, tutor, student) -> None:
    homeworks = (await client.get("/api/v1/homeworks", headers=tutor)).json()["data"]["content"]
    workspace_id = next(item["workspaceId"] for item in homeworks if item["id"] == homework_id)
    tutor_id = (await client.get("/api/v1/users/me", headers=tutor)).json()["data"]["id"]
    student_id = (await client.get("/api/v1/users/me", headers=student)).json()["data"]["id"]
    async with get_session_factory()() as session:
        repo = SqlAlchemyTutorStudentRepository(session)
        if not await repo.exists(tutor_id=UserId(tutor_id), student_id=UserId(student_id)):
            await repo.create(
                TutorStudent(tutor_id=UserId(tutor_id), student_id=UserId(student_id))
            )
            await session.commit()
    tutor_student_id = next(
        item["id"]
        for item in (await client.get("/api/v1/students", headers=tutor)).json()["data"]["content"]
        if item["studentId"] == student_id
    )
    response = await client.post(
        f"/api/v1/workspaces/{workspace_id}/students",
        json={"tutorStudentId": tutor_student_id},
        headers=tutor,
    )
    assert response.status_code == 201
