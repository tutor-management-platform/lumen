import pytest


@pytest.fixture
def sign_in_as(client):
    async def run(email: str, role: str) -> None:
        credentials = {"email": email, "password": "s3cret-password"}
        await client.post(
            "/api/v1/auth/register", json=credentials | {"fullName": "Someone", "role": role}
        )
        assert (await client.post("/api/v1/auth/login", json=credentials)).status_code == 204

    return run


@pytest.fixture
def answers(client):
    async def run(table, expected: int) -> tuple[dict[str, int], dict[str, int]]:
        actual = {
            f"{method} {path}": (await client.request(method, path, json=body)).status_code
            for method, path, body in table
        }
        return actual, dict.fromkeys(actual, expected)

    return run
