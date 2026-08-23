import httpx
import pytest

from lumen.main import create_app


@pytest.fixture
def client(settings) -> httpx.AsyncClient:
    app = create_app(settings)
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


class TestHealth:
    async def test_health_returns_up(self, client):
        async with client:
            response = await client.get("/health")

        assert response.status_code == 200
        assert response.json() == {"status": "UP"}


class TestCors:
    async def test_allows_configured_origin_with_credentials(self, client):
        async with client:
            response = await client.get("/health", headers={"Origin": "http://localhost:5173"})

        assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
        assert response.headers["access-control-allow-credentials"] == "true"

    async def test_does_not_allow_unknown_origin(self, client):
        async with client:
            response = await client.get("/health", headers={"Origin": "http://evil.io"})

        assert "access-control-allow-origin" not in response.headers


class TestOpenApi:
    async def test_operation_ids_are_camel_case_route_names(self, client):
        async with client:
            schema = (await client.get("/openapi.json")).json()

        assert schema["paths"]["/api/users/me"]["get"]["operationId"] == "getMe"
        assert schema["paths"]["/api/auth/login"]["post"]["operationId"] == "login"

    async def test_operation_ids_are_unique(self, client):
        async with client:
            schema = (await client.get("/openapi.json")).json()

        ids = [
            operation["operationId"]
            for path in schema["paths"].values()
            for operation in path.values()
        ]

        assert len(ids) == len(set(ids))
