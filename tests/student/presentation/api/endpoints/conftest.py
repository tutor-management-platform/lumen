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
async def roster_entry(client, student_account) -> dict:
    response = await client.post("/api/students", json={"studentId": student_account})
    return response.json()
