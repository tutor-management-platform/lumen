import pytest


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
async def roster_entry(student_account, student_credentials, enrol_student) -> dict:
    return await enrol_student(student_credentials)
