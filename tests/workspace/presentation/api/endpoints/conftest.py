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
async def rostered_student(client, student_account) -> str:
    response = await client.post("/api/students", json={"studentId": student_account})
    return response.json()["id"]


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
