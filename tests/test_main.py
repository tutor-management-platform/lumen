import asyncio
import logging
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
import pytest
from fastapi import Request

from lumen import main
from lumen.core.email import LogEmailSender, SesEmailSender
from lumen.main import create_app


@pytest.fixture
def client(settings) -> httpx.AsyncClient:
    app = create_app(settings)
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


class TestLogging:
    # GIVEN a process without log settings
    # WHEN the application is created twice, and its module and a library log an event
    # THEN the record of the module is printed once with time, level and name, the other is not
    def test_prints_the_records_of_the_application(self, settings, monkeypatch, capsys):
        monkeypatch.setattr(logging.getLogger(), "handlers", [])

        create_app(settings)
        create_app(settings)
        logging.getLogger("lumen.core.outbox.relay").info("Message sent")
        logging.getLogger("httpx").info("HTTP Request: GET https://example.com")

        assert re.fullmatch(
            r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d,\d{3} INFO lumen\.core\.outbox\.relay: Message sent\n",
            capsys.readouterr().err,
        )


class TestHealth:
    # GIVEN a running application
    # WHEN the health route is requested
    # THEN the API answers that it is up
    async def test_health_returns_up(self, client):
        async with client:
            response = await client.get("/health")

        assert response.status_code == 200
        assert response.json() == {"status": "UP"}

    # GIVEN an application with the outbox relay turned on
    # WHEN the health route is requested while the relay runs and after it has stopped
    # THEN the API is up with the relay and answers 503 without it
    async def test_health_follows_the_outbox_relay(self, settings, monkeypatch):
        relay = asyncio.get_running_loop().create_future()

        @asynccontextmanager
        async def relaying(settings, handlers) -> AsyncIterator[asyncio.Future]:
            yield relay

        monkeypatch.setattr(main, "relaying", relaying)
        app = create_app(settings.model_copy(update={"outbox_relay_enabled": True}))
        transport = httpx.ASGITransport(app=app)

        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(transport=transport, base_url="http://test") as client,
        ):
            running = await client.get("/health")
            relay.cancel()
            stopped = await client.get("/health")

        assert (running.status_code, running.json()) == (200, {"status": "UP"})
        assert (stopped.status_code, stopped.json()) == (503, {"status": "DOWN"})


class TestCors:
    # GIVEN a frontend origin from the settings
    # WHEN a request comes from it
    # THEN the answer allows this origin to send cookies
    async def test_allows_configured_origin_with_credentials(self, client):
        async with client:
            response = await client.get("/health", headers={"Origin": "http://localhost:5173"})

        assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
        assert response.headers["access-control-allow-credentials"] == "true"

    # GIVEN an origin that is not in the settings
    # WHEN a request comes from it
    # THEN the answer has no CORS header
    async def test_does_not_allow_unknown_origin(self, client):
        async with client:
            response = await client.get("/health", headers={"Origin": "http://evil.io"})

        assert "access-control-allow-origin" not in response.headers


# GIVEN the OpenAPI schema of the application
# WHEN the ids of the operations are read
# THEN they are unique and are the names of the routes in camel case
async def test_operation_ids_are_unique_camel_case_route_names(client):
    async with client:
        schema = (await client.get("/openapi.json")).json()

    ids = [
        operation["operationId"] for path in schema["paths"].values() for operation in path.values()
    ]
    assert schema["paths"]["/api/v1/users/me"]["get"]["operationId"] == "getMe"
    assert schema["paths"]["/api/v1/auth/login"]["post"]["operationId"] == "login"
    assert len(ids) == len(set(ids))


# GIVEN the OpenAPI schema of the application
# WHEN the success responses of every route under /api/v1 are read
# THEN they describe the envelope, except for the routes that answer without a JSON body
async def test_every_json_response_is_described_with_the_envelope(client):
    async with client:
        schema = (await client.get("/openapi.json")).json()

    without_envelope = {
        operation["operationId"]
        for path, operations in schema["paths"].items()
        for operation in operations.values()
        for status, response in operation["responses"].items()
        for media in response.get("content", {}).values()
        if status.startswith("2")
        and set(media["schema"].get("properties", {})) != {"status", "timestamp", "data"}
    }
    assert without_envelope == {
        "health",
        "register",
        "requestPasswordReset",
    }


# GIVEN the OpenAPI schema of the application
# WHEN the routes that are described with a redirect are read
# THEN they are the OAuth routes, and none of them promises a success response or a body
async def test_every_oauth_redirect_is_described_with_status_302(client):
    async with client:
        schema = (await client.get("/openapi.json")).json()

    redirects = {
        operation["operationId"]: operation["responses"]
        for operations in schema["paths"].values()
        for operation in operations.values()
        if "302" in operation["responses"]
    }
    assert set(redirects) == {
        "googleAuthorization",
        "googleCallback",
        "connectIntegration",
        "integrationCallback",
    }
    assert all(set(responses) == {"302", "4XX", "5XX"} for responses in redirects.values())
    assert all("content" not in responses["302"] for responses in redirects.values())


# GIVEN the OpenAPI schema of the application
# WHEN the error responses of every route under /api/v1 are read
# THEN they all have the common error body, and the default 422 of the framework is not there
async def test_every_error_response_is_described_with_the_common_body(client):
    async with client:
        schema = (await client.get("/openapi.json")).json()

    error_schemas = [
        {
            status: response["content"]["application/json"]["schema"]
            for status, response in operation["responses"].items()
            if status[0] in "45"
        }
        for path, operations in schema["paths"].items()
        if path.startswith("/api/v1")
        for operation in operations.values()
    ]
    error_body = {"$ref": "#/components/schemas/ErrorResponse"}
    assert all(schemas == {"4XX": error_body, "5XX": error_body} for schemas in error_schemas)
    assert "HTTPValidationError" not in schema["components"]["schemas"]


def client_with_ip_probe(settings) -> httpx.AsyncClient:
    app = create_app(settings)

    @app.get("/ip")
    async def ip(request: Request) -> str | None:
        return request.client.host if request.client else None

    transport = httpx.ASGITransport(app=app, client=("10.0.0.2", 5000))
    return httpx.AsyncClient(transport=transport, base_url="http://test")


class TestProxyHeaders:
    # GIVEN a proxy whose address is trusted
    # WHEN a request comes through it with the address of the client in a header
    # THEN the address from the header is used
    async def test_takes_the_client_from_a_trusted_proxy(self, settings):
        settings = settings.model_copy(update={"forwarded_allow_ips": ["10.0.0.0/24"]})

        async with client_with_ip_probe(settings) as client:
            response = await client.get("/ip", headers={"X-Forwarded-For": "203.0.113.7"})

        assert response.json() == "203.0.113.7"

    # GIVEN a trusted proxy and a header with a forged, a real and a proxy address
    # WHEN the request comes through this proxy
    # THEN the last address that is not a trusted proxy is used
    async def test_skips_addresses_the_trusted_proxies_appended(self, settings):
        settings = settings.model_copy(update={"forwarded_allow_ips": ["10.0.0.0/24"]})

        async with client_with_ip_probe(settings) as client:
            response = await client.get(
                "/ip", headers={"X-Forwarded-For": "6.6.6.6, 203.0.113.7, 10.0.0.1"}
            )

        assert response.json() == "203.0.113.7"

    # GIVEN a sender whose address is not trusted
    # WHEN a request comes from it with the address of a client in a header
    # THEN the header is ignored, and the address of the sender is used
    async def test_ignores_the_header_from_an_untrusted_peer(self, settings):
        async with client_with_ip_probe(settings) as client:
            response = await client.get("/ip", headers={"X-Forwarded-For": "203.0.113.7"})

        assert response.json() == "10.0.0.2"


class TestEmailSender:
    # GIVEN the "log" email backend in the settings
    # WHEN the application starts
    # THEN emails are written to the log
    async def test_the_log_backend_keeps_mail_local(self, settings):
        app = create_app(settings)

        async with app.router.lifespan_context(app):
            assert isinstance(app.state.email, LogEmailSender)

    # GIVEN the "ses" email backend in the settings
    # WHEN the application starts
    # THEN emails are sent through SES
    async def test_the_ses_backend_sends_through_ses(self, settings):
        app = create_app(settings.model_copy(update={"email_backend": "ses"}))

        async with app.router.lifespan_context(app):
            assert isinstance(app.state.email, SesEmailSender)


class TestOutboxRelay:
    @pytest.fixture
    def started(self, monkeypatch) -> list[set[str]]:
        started: list[set[str]] = []

        @asynccontextmanager
        async def relaying(settings, handlers) -> AsyncIterator[None]:
            started.append(set(handlers))
            yield

        monkeypatch.setattr(main, "relaying", relaying)
        return started

    # GIVEN the outbox relay turned on in the settings
    # WHEN the application starts
    # THEN the relay runs with a handler for every type of message
    async def test_runs_while_the_app_is_up(self, settings, started):
        app = create_app(settings.model_copy(update={"outbox_relay_enabled": True}))

        async with app.router.lifespan_context(app):
            assert started == [
                {
                    "DeleteStoredFile",
                    "DeleteStoredFolder",
                    "SyncLessonCalendar",
                    "SyncSeriesCalendar",
                    "SetUpCalendar",
                    "IntegrationPermissionsChanged",
                    "SendInvitationEmail",
                    "SendPasswordResetEmail",
                }
            ]

    # GIVEN the outbox relay turned off in the settings
    # WHEN the application starts
    # THEN the relay does not run
    async def test_stays_off_when_disabled(self, settings, started):
        app = create_app(settings.model_copy(update={"outbox_relay_enabled": False}))

        async with app.router.lifespan_context(app):
            assert started == []
