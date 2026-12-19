from datetime import datetime

import pytest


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
async def rostered_student(student_account, student_credentials, enrol_student) -> str:
    return (await enrol_student(student_credentials))["id"]


@pytest.fixture
async def workspace(client, signed_in) -> dict:
    response = await client.post("/api/workspaces", json={"name": "Math"})
    return response.json()


@pytest.fixture
async def workspace_with_member(client, workspace, rostered_student) -> dict:
    await client.post(
        f"/api/workspaces/{workspace['id']}/students", json={"tutorStudentId": rostered_student}
    )
    return workspace


@pytest.fixture
async def material(client, signed_in) -> dict:
    response = await client.post(
        "/api/materials",
        json={
            "title": "Present perfect",
            "description": "Bring the workbook",
            "fileName": "present-perfect.pdf",
            "mimeType": "application/pdf",
            "fileSizeBytes": 24_576,
        },
    )
    return response.json()["material"]


@pytest.fixture
async def workspace_with_material(client, workspace, material) -> dict:
    await client.post(
        f"/api/workspaces/{workspace['id']}/materials", json={"materialId": material["id"]}
    )
    return workspace


async def bearer(client, email: str, ip: str, role: str | None = None) -> dict[str, str]:
    credentials = {"email": email, "password": "s3cret-password"}
    if role:
        await client.post(
            "/api/auth/register",
            json=credentials | {"fullName": "Someone", "role": role},
            headers={"X-Forwarded-For": ip},
        )
    response = await client.post(
        "/api/auth/login", json=credentials, headers={"X-Forwarded-For": ip}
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


async def homework_of(client, headers, due: datetime | None = None) -> str:
    workspace = (
        await client.post("/api/workspaces", json={"name": "Math"}, headers=headers)
    ).json()
    body = {"workspaceId": workspace["id"], "title": "Essay", "description": "Write it"}
    if due is not None:
        body["dueDate"] = due.isoformat()
    response = await client.post("/api/homeworks", json=body, headers=headers)
    return response.json()["id"]


async def enrol(client, email_sender, homework_id: str, tutor, student) -> None:
    homeworks = (await client.get("/api/homeworks", headers=tutor)).json()["content"]
    workspace_id = next(item["workspaceId"] for item in homeworks if item["id"] == homework_id)
    me = (await client.get("/api/users/me", headers=student)).json()
    invited = await client.post(
        "/api/students/invitations", json={"email": me["email"]}, headers=tutor
    )
    if invited.status_code == 202:
        await email_sender.deliver()
        token = email_sender.token_for(me["email"])
        accepted = await client.post(f"/api/invitations/{token}/accept", headers=student)
        tutor_student_id = accepted.json()["id"]
    else:
        tutor_student_id = next(
            item["id"]
            for item in (await client.get("/api/students", headers=tutor)).json()["content"]
            if item["studentId"] == me["id"]
        )
    response = await client.post(
        f"/api/workspaces/{workspace_id}/students",
        json={"tutorStudentId": tutor_student_id},
        headers=tutor,
    )
    assert response.status_code == 201
