from datetime import datetime
from uuid import UUID

import httpx
import pytest
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy.exc import DBAPIError, IntegrityError

from lumen.core.errors import (
    AccessDeniedError,
    ExternalServiceError,
    InvalidInputError,
    InvalidStateError,
    ResourceAlreadyExistsError,
    ResourceConflictError,
    ResourceNotFoundError,
    register_exception_handlers,
)

CONFLICTING_ID = UUID("0195f3a0-0000-7000-8000-000000000001")


class Body(BaseModel):
    name: str
    age: int


class PostgresError(Exception):
    def __init__(self, message: str, sqlstate: str | None) -> None:
        super().__init__(message)
        self.sqlstate = sqlstate


def build_app() -> FastAPI:
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/raise/{kind}")
    async def raise_error(kind: str) -> None:
        errors = {
            "not-found": ResourceNotFoundError("User", "42"),
            "exists": ResourceAlreadyExistsError("User", "a@b.io"),
            "conflict": ResourceConflictError("Lesson overlaps a lesson", CONFLICTING_ID),
            "input": InvalidInputError("Current password is incorrect"),
            "state": InvalidStateError("Cannot archive an archived workspace"),
            "denied": AccessDeniedError("Not your workspace"),
            "external": ExternalServiceError("Google Meet could not create a link"),
            "value": ValueError("Invalid email: nope"),
            "integrity": IntegrityError("INSERT", {}, Exception("duplicate key")),
            "overflow": DBAPIError("INSERT", {}, PostgresError("numeric field overflow", "22003")),
            "driver": DBAPIError("SELECT", {}, PostgresError("connection lost", None)),
            "boom": RuntimeError("something exploded"),
        }
        raise errors[kind]

    @app.post("/validate")
    async def validate(body: Body) -> Body:
        return body

    return app


def build_client(app: FastAPI) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
        base_url="http://test",
    )


@pytest.fixture
def client() -> httpx.AsyncClient:
    return build_client(build_app())


@pytest.fixture
def cors_client() -> httpx.AsyncClient:
    app = build_app()
    app.add_middleware(CORSMiddleware, allow_origins=["http://front"], allow_credentials=True)
    return build_client(app)


class TestStatusMapping:
    @pytest.mark.parametrize(
        ("kind", "expected_status"),
        [
            ("not-found", 404),
            ("exists", 409),
            ("conflict", 409),
            ("input", 400),
            ("state", 409),
            ("denied", 403),
            ("external", 502),
            ("value", 400),
            ("integrity", 409),
            ("overflow", 400),
            ("driver", 500),
            ("boom", 500),
        ],
    )
    async def test_maps_exception_to_status(self, client, kind, expected_status):
        async with client:
            response = await client.get(f"/raise/{kind}")

        assert response.status_code == expected_status
        assert response.json()["status"] == expected_status


class TestMessages:
    async def test_not_found_message_matches_the_java_format(self, client):
        async with client:
            response = await client.get("/raise/not-found")

        assert response.json()["message"] == "User not found: 42"

    async def test_already_exists_message_matches_the_java_format(self, client):
        async with client:
            response = await client.get("/raise/exists")

        assert response.json()["message"] == "User already exists: a@b.io"

    async def test_conflict_names_the_conflicting_resource(self, client):
        async with client:
            response = await client.get("/raise/conflict")

        body = response.json()
        assert body["message"] == "Lesson overlaps a lesson"
        assert body["conflictingId"] == str(CONFLICTING_ID)

    async def test_integrity_error_does_not_leak_database_details(self, client):
        async with client:
            response = await client.get("/raise/integrity")

        message = response.json()["message"]
        assert message == "Resource already exists or violates a constraint"
        assert "INSERT" not in message

    async def test_unexpected_error_does_not_leak_internals(self, client):
        async with client:
            response = await client.get("/raise/boom")

        assert response.json()["message"] == "Internal server error"
        assert "exploded" not in response.text

    async def test_data_exception_does_not_leak_the_statement(self, client):
        async with client:
            response = await client.get("/raise/overflow")

        message = response.json()["message"]
        assert message == "A field value is out of the allowed range"
        assert "INSERT" not in message

    async def test_external_service_message_is_passed_through(self, client):
        async with client:
            response = await client.get("/raise/external")

        assert response.json()["message"] == "Google Meet could not create a link"


class TestCors:
    @pytest.mark.parametrize("kind", ["boom", "overflow", "not-found"])
    async def test_error_responses_keep_cors_headers(self, cors_client, kind):
        async with cors_client:
            response = await cors_client.get(f"/raise/{kind}", headers={"Origin": "http://front"})

        assert response.headers["access-control-allow-origin"] == "http://front"


class TestValidation:
    async def test_reports_field_and_reason(self, client):
        async with client:
            response = await client.post("/validate", json={"age": "old"})

        assert response.status_code == 400
        message = response.json()["message"]
        assert "name: Field required" in message
        assert "age: " in message

    async def test_joins_multiple_field_errors(self, client):
        async with client:
            response = await client.post("/validate", json={})

        assert response.json()["message"].count(", ") == 1


class TestBody:
    async def test_shape_matches_the_java_error_response(self, client):
        async with client:
            response = await client.get("/raise/not-found")

        assert set(response.json()) == {"status", "message", "timestamp"}

    async def test_timestamp_is_utc_with_a_trailing_z(self, client):
        async with client:
            response = await client.get("/raise/not-found")

        timestamp = response.json()["timestamp"]
        assert timestamp.endswith("Z")
        assert datetime.fromisoformat(timestamp).tzinfo is not None


class TestHttpException:
    async def test_unknown_route_uses_the_same_error_shape(self, client):
        async with client:
            response = await client.get("/nope")

        assert response.status_code == 404
        assert set(response.json()) == {"status", "message", "timestamp"}
