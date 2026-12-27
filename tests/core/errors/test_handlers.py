import logging
from datetime import date, datetime, timedelta, timezone
from typing import Annotated, Literal, Self
from uuid import UUID

import httpx
import pytest
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import Field, model_validator
from sqlalchemy.exc import DBAPIError, IntegrityError

from lumen.core.errors.handlers import register_exception_handlers
from lumen.core.schemas.base import BaseSchema
from lumen.shared.errors import (
    AccessDeniedError,
    ExternalServiceError,
    InvalidInputError,
    InvalidStateError,
    ResourceAlreadyExistsError,
    ResourceConflictError,
    ResourceNotFoundError,
    ScheduleConflict,
    ScheduleConflictError,
)

CONFLICTING_ID = UUID("0195f3a0-0000-7000-8000-000000000001")
OTHER_CONFLICTING_ID = UUID("0195f3a0-0000-7000-8000-000000000002")
WARSAW = timezone(timedelta(hours=1))
SCHEDULE_CONFLICTS = [
    ScheduleConflict(datetime(2027, 2, 9, 18, tzinfo=WARSAW), CONFLICTING_ID),
    ScheduleConflict(datetime(2027, 2, 16, 18, tzinfo=WARSAW), OTHER_CONFLICTING_ID),
]


class Contact(BaseSchema):
    phone: str


class Body(BaseSchema):
    name: str
    start_age: int
    contacts: list[Contact] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_age(self) -> Self:
        if self.start_age > 150:
            raise ValueError("startAge is too high for a name")
        return self


class FileBody(BaseSchema):
    kind: Literal["FILE"]
    key: str


class LinkBody(BaseSchema):
    kind: Literal["LINK"]
    url: str


class PasswordBody(BaseSchema):
    password: str = Field(min_length=8)


class PostgresError(Exception):
    def __init__(self, message: str, sqlstate: str | None) -> None:
        super().__init__(message)
        self.sqlstate = sqlstate


def build_app() -> FastAPI:
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/raise/model")
    async def build_a_model() -> None:
        Contact.model_validate({"phone": 42})

    @app.get("/raise/{kind}")
    async def raise_error(kind: str) -> None:
        errors = {
            "not-found": ResourceNotFoundError("User", "42"),
            "exists": ResourceAlreadyExistsError("User", "a@b.io"),
            "conflict": ResourceConflictError("Lesson overlaps a lesson", CONFLICTING_ID),
            "schedule": ScheduleConflictError(SCHEDULE_CONFLICTS),
            "input": InvalidInputError("Current password is incorrect"),
            "state": InvalidStateError("Cannot archive an archived workspace"),
            "denied": AccessDeniedError("Not your workspace"),
            "external": ExternalServiceError("Google Meet could not create a link"),
            "value": ValueError("badly formed UUID string"),
            "duplicate": IntegrityError("INSERT", {}, PostgresError("duplicate key", "23505")),
            "foreign-key": IntegrityError("INSERT", {}, PostgresError("missing parent", "23503")),
            "overflow": DBAPIError("INSERT", {}, PostgresError("numeric field overflow", "22003")),
            "driver": DBAPIError("SELECT", {}, PostgresError("connection lost", None)),
            "boom": RuntimeError("something exploded"),
        }
        raise errors[kind]

    @app.post("/validate")
    async def validate(body: Body) -> None:
        return None

    @app.post("/attach")
    async def attach(
        body: Annotated[FileBody | LinkBody, Field(discriminator="kind")],
    ) -> None:
        return None

    @app.post("/password")
    async def password(body: PasswordBody) -> None:
        return None

    @app.get("/search")
    async def search(start: Annotated[date, Query(alias="from")]) -> None:
        return None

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
            ("schedule", 409),
            ("input", 400),
            ("state", 409),
            ("denied", 403),
            ("external", 502),
            ("duplicate", 409),
            ("foreign-key", 500),
            ("value", 500),
            ("model", 500),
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


class TestLogLevel:
    # GIVEN a route that raises an error of each kind
    # WHEN it is requested
    # THEN a refused request is logged as information, and a failure of a service as a warning
    @pytest.mark.parametrize(
        ("kind", "level"),
        [
            ("not-found", logging.INFO),
            ("exists", logging.INFO),
            ("conflict", logging.INFO),
            ("schedule", logging.INFO),
            ("input", logging.INFO),
            ("state", logging.INFO),
            ("denied", logging.INFO),
            ("external", logging.WARNING),
            ("duplicate", logging.INFO),
            ("foreign-key", logging.ERROR),
            ("value", logging.ERROR),
            ("overflow", logging.WARNING),
            ("boom", logging.ERROR),
        ],
    )
    async def test_depends_on_whose_problem_it_is(self, client, caplog, kind, level):
        with caplog.at_level(logging.INFO, "lumen"):
            async with client:
                await client.get(f"/raise/{kind}")

        assert [record.levelno for record in caplog.records if record.name[:5] == "lumen"] == [
            level
        ]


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

    # GIVEN a route that raises a conflict of a schedule on two dates
    # WHEN it is requested
    # THEN the body lists each date in UTC with the id of its lesson, in the same order
    async def test_schedule_conflict_lists_the_dates(self, client):
        async with client:
            response = await client.get("/raise/schedule")

        body = response.json()
        del body["timestamp"]
        assert body == {
            "status": 409,
            "message": "Dates taken by other lessons: 2",
            "conflicts": [
                {
                    "scheduledStart": "2027-02-09T17:00:00Z",
                    "conflictingId": str(CONFLICTING_ID),
                },
                {
                    "scheduledStart": "2027-02-16T17:00:00Z",
                    "conflictingId": str(OTHER_CONFLICTING_ID),
                },
            ],
        }

    # GIVEN a route that raises an error about a value that is already in the database
    # WHEN it is requested
    # THEN the message is general and does not contain the SQL statement
    async def test_integrity_error_does_not_leak_database_details(self, client):
        async with client:
            response = await client.get("/raise/duplicate")

        message = response.json()["message"]
        assert message == "Resource already exists"
        assert "INSERT" not in message

    # GIVEN a route that raises an unexpected error, a wrong value in the code among them
    # WHEN it is requested
    # THEN the message is general, and the text of the error is only in the log, with a traceback
    @pytest.mark.parametrize(
        ("kind", "text"),
        [
            ("boom", "something exploded"),
            ("value", "badly formed UUID string"),
            ("model", "1 validation error for Contact"),
            ("foreign-key", "missing parent"),
        ],
    )
    async def test_unexpected_error_does_not_leak_internals(self, client, caplog, kind, text):
        async with client:
            response = await client.get(f"/raise/{kind}")

        assert response.json()["message"] == "Internal server error"
        assert text not in response.text
        assert text in caplog.text
        assert "Traceback" in caplog.text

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
    # THEN the API answers 400 with a general message and one entry for each field
    async def test_reports_every_field_with_its_reason(self, client):
        async with client:
            response = await client.post("/validate", json={"startAge": "old"})

        body = response.json()
        assert response.status_code == 400
        assert set(body) == {"status", "message", "timestamp", "errors"}
        assert body["message"] == "Validation failed"
        assert body["errors"][0] == {"field": "name", "message": "Field required"}
        assert body["errors"][1]["field"] == "startAge"
        assert len(body["errors"]) == 2

    # GIVEN a body whose nested object has a wrong value
    # WHEN it is sent
    # THEN the field is the path to the value, joined with dots
    async def test_joins_the_path_of_a_nested_field(self, client):
        body = {"name": "Anna", "startAge": 9, "contacts": [{"phone": "1"}, {"phone": None}]}

        async with client:
            response = await client.post("/validate", json=body)

        assert [error["field"] for error in response.json()["errors"]] == ["contacts.1.phone"]

    # GIVEN a query parameter that has another name in the request than in the code
    # WHEN a wrong value is sent
    # THEN the field is the name from the request
    async def test_names_a_query_parameter_as_in_the_request(self, client):
        async with client:
            response = await client.get("/search", params={"from": "yesterday"})

        assert [error["field"] for error in response.json()["errors"]] == ["from"]

    # GIVEN a body that can be a file or a link, and the link has no address
    # WHEN it is sent
    # THEN the field is the address, without the name of the variant
    async def test_leaves_the_variant_out_of_the_field(self, client):
        async with client:
            response = await client.post("/attach", json={"kind": "LINK"})

        assert response.json()["errors"] == [{"field": "url", "message": "Field required"}]

    # GIVEN a body that breaks a rule about two fields
    # WHEN it is sent
    # THEN the entry has the text of the rule and no field
    async def test_a_rule_about_two_fields_has_no_field(self, client):
        async with client:
            response = await client.post("/validate", json={"name": "Anna", "startAge": 200})

        assert response.json()["errors"] == [{"message": "startAge is too high for a name"}]

    # GIVEN a request without a body and a request with broken JSON
    # WHEN they are sent
    # THEN the entry tells the reason and has no field
    @pytest.mark.parametrize(
        ("content", "message"), [(b"", "Field required"), (b"{broken", "JSON decode error")]
    )
    async def test_an_unreadable_body_has_no_field(self, client, content, message):
        async with client:
            response = await client.post(
                "/validate", content=content, headers={"Content-Type": "application/json"}
            )

        assert response.status_code == 400
        assert response.json()["errors"] == [{"message": message}]

    # GIVEN a password that is too short
    # WHEN it is sent
    # THEN the password is not in the answer
    async def test_does_not_return_the_value(self, client):
        async with client:
            response = await client.post("/password", json={"password": "hunter2"})

        assert response.json()["errors"][0].keys() == {"field", "message"}
        assert "hunter2" not in response.text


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
