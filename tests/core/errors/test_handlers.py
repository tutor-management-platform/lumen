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
    # GIVEN a route that raises an error of each kind
    # WHEN it is requested
    # THEN the answer has the status of this kind, in the header and in the body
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
    # GIVEN a route that raises a "not found" error
    # WHEN it is requested
    # THEN the message names the resource and its id
    async def test_not_found_message_names_the_resource_and_its_id(self, client):
        async with client:
            response = await client.get("/raise/not-found")

        assert response.json()["message"] == "User not found: 42"

    # GIVEN a route that raises an "already exists" error
    # WHEN it is requested
    # THEN the message names the resource and its value
    async def test_already_exists_message_names_the_resource_and_its_value(self, client):
        async with client:
            response = await client.get("/raise/exists")

        assert response.json()["message"] == "User already exists: a@b.io"

    # GIVEN a route that raises a conflict with another resource
    # WHEN it is requested
    # THEN the body has the reason and the id of the conflicting resource
    async def test_conflict_names_the_conflicting_resource(self, client):
        async with client:
            response = await client.get("/raise/conflict")

        body = response.json()
        assert body["message"] == "Lesson overlaps a lesson"
        assert body["conflictingId"] == str(CONFLICTING_ID)

    # GIVEN a route that raises a database constraint error
    # WHEN it is requested
    # THEN the message is general and does not contain the SQL statement
    async def test_integrity_error_does_not_leak_database_details(self, client):
        async with client:
            response = await client.get("/raise/integrity")

        message = response.json()["message"]
        assert message == "Resource already exists or violates a constraint"
        assert "INSERT" not in message

    # GIVEN a route that raises an unexpected error
    # WHEN it is requested
    # THEN the message is general and does not contain the text of the error
    async def test_unexpected_error_does_not_leak_internals(self, client):
        async with client:
            response = await client.get("/raise/boom")

        assert response.json()["message"] == "Internal server error"
        assert "exploded" not in response.text

    # GIVEN a route that raises a database error about a value out of range
    # WHEN it is requested
    # THEN the message is general and does not contain the SQL statement
    async def test_data_exception_does_not_leak_the_statement(self, client):
        async with client:
            response = await client.get("/raise/overflow")

        message = response.json()["message"]
        assert message == "A field value is out of the allowed range"
        assert "INSERT" not in message

    # GIVEN a route that raises an error of an external service
    # WHEN it is requested
    # THEN the message of the service is returned as it is
    async def test_external_service_message_is_passed_through(self, client):
        async with client:
            response = await client.get("/raise/external")

        assert response.json()["message"] == "Google Meet could not create a link"


class TestCors:
    # GIVEN an app that allows one frontend origin
    # WHEN a route that fails is requested from this origin
    # THEN the error answer has the CORS header for it
    @pytest.mark.parametrize("kind", ["boom", "overflow", "not-found"])
    async def test_error_responses_keep_cors_headers(self, cors_client, kind):
        async with cors_client:
            response = await cors_client.get(f"/raise/{kind}", headers={"Origin": "http://front"})

        assert response.headers["access-control-allow-origin"] == "http://front"


class TestValidation:
    # GIVEN a body with one field missing and one of a wrong type
    # WHEN it is sent
    # THEN the API answers 400 and names both fields with the reasons
    async def test_reports_field_and_reason(self, client):
        async with client:
            response = await client.post("/validate", json={"age": "old"})

        assert response.status_code == 400
        message = response.json()["message"]
        assert "name: Field required" in message
        assert "age: " in message

    # GIVEN a body with two missing fields
    # WHEN it is sent
    # THEN both errors are joined in one message with a comma
    async def test_joins_multiple_field_errors(self, client):
        async with client:
            response = await client.post("/validate", json={})

        assert response.json()["message"].count(", ") == 1


class TestBody:
    # GIVEN a route that raises an error
    # WHEN it is requested
    # THEN the body has exactly the status, the message and the timestamp
    async def test_has_the_status_the_message_and_the_timestamp(self, client):
        async with client:
            response = await client.get("/raise/not-found")

        assert set(response.json()) == {"status", "message", "timestamp"}

    # GIVEN a route that raises an error
    # WHEN it is requested
    # THEN the timestamp is in UTC and ends with Z
    async def test_timestamp_is_utc_with_a_trailing_z(self, client):
        async with client:
            response = await client.get("/raise/not-found")

        timestamp = response.json()["timestamp"]
        assert timestamp.endswith("Z")
        assert datetime.fromisoformat(timestamp).tzinfo is not None


class TestHttpException:
    # GIVEN a path without a route
    # WHEN it is requested
    # THEN the API answers 404 with the usual error body
    async def test_unknown_route_uses_the_same_error_shape(self, client):
        async with client:
            response = await client.get("/nope")

        assert response.status_code == 404
        assert set(response.json()) == {"status", "message", "timestamp"}
