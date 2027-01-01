import logging
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager
from typing import Any

import httpx
from authlib.integrations.starlette_client import OAuth
from fastapi import APIRouter, FastAPI, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.routing import APIRoute
from pydantic.alias_generators import to_camel
from scalar_fastapi import get_scalar_api_reference
from starlette.middleware.sessions import SessionMiddleware
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from lumen.core.config import Settings, get_settings
from lumen.core.email import LogEmailSender, SesClient, SesEmailSender
from lumen.core.errors.handlers import register_exception_handlers
from lumen.core.errors.schemas import ErrorResponse
from lumen.core.google.deps import get_google_client
from lumen.core.outbox import relaying
from lumen.core.ratelimit import bind_storage
from lumen.core.schemas.envelope import EnvelopeResponse, enveloped
from lumen.core.storage import S3FileStorage, open_client
from lumen.core.storage.outbox import outbox_handlers as storage_outbox_handlers
from lumen.dashboard.presentation import router as dashboard_router
from lumen.finance.presentation import router as finance_router
from lumen.identity.presentation import router as identity_router
from lumen.identity.presentation.google_oauth import register_google
from lumen.identity.presentation.outbox import outbox_handlers as identity_outbox_handlers
from lumen.identity.presentation.zoom_oauth import register_zoom
from lumen.material.presentation import router as material_router
from lumen.scheduling.presentation import router as scheduling_router
from lumen.scheduling.presentation.outbox import outbox_handlers as scheduling_outbox_handlers
from lumen.student.presentation import router as student_router
from lumen.student.presentation.outbox import outbox_handlers as student_outbox_handlers
from lumen.workspace.presentation import router as workspace_router

API_PREFIX = "/api/v1"
OAUTH_SESSION_COOKIE = "oauth_state"
DOCS_URL = "/docs"
OPENAPI_URL = "/openapi.json"


def operation_id(route: APIRoute) -> str:
    return to_camel(route.name)


class LumenAPI(FastAPI):
    def openapi(self) -> dict[str, Any]:
        return enveloped(super().openapi(), API_PREFIX)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    logging.basicConfig(format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("lumen").setLevel(logging.INFO)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with AsyncExitStack() as stack:
            client = await stack.enter_async_context(open_client(settings))
            app.state.storage = S3FileStorage(client, settings)
            if settings.email_backend == "ses":
                ses = await stack.enter_async_context(SesClient(settings))
                app.state.email = SesEmailSender(ses, settings)
            else:
                app.state.email = LogEmailSender()
            if settings.outbox_relay_enabled:
                http_client = await stack.enter_async_context(httpx.AsyncClient(timeout=30))
                google = get_google_client(http_client, settings)
                handlers = {
                    **storage_outbox_handlers(app.state.storage),
                    **scheduling_outbox_handlers(google, settings),
                    **student_outbox_handlers(app.state.email, settings),
                    **identity_outbox_handlers(app.state.email, settings),
                }
                app.state.relay = await stack.enter_async_context(relaying(settings, handlers))
            yield

    app = LumenAPI(
        title="Lumen API",
        version="0.1.0",
        openapi_url=OPENAPI_URL,
        docs_url=None,
        redoc_url=None,
        generate_unique_id_function=operation_id,
        lifespan=lifespan,
    )
    app.state.relay = None
    app.state.oauth = OAuth()
    register_google(app.state.oauth, settings)
    register_zoom(app.state.oauth, settings)
    app.state.limiter = bind_storage(settings)

    register_exception_handlers(app)

    app.add_middleware(
        SessionMiddleware,
        secret_key=settings.session_secret.get_secret_value(),
        session_cookie=OAUTH_SESSION_COOKIE,
        max_age=settings.oauth_state_max_age,
        same_site="lax",
        https_only=settings.cookie_secure,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_allowed_origins,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["*"],
        allow_credentials=True,
    )

    app.add_middleware(ProxyHeadersMiddleware, trusted_hosts=settings.forwarded_allow_ips)

    api = APIRouter(
        prefix=API_PREFIX,
        default_response_class=EnvelopeResponse,
        responses={"4XX": {"model": ErrorResponse}, "5XX": {"model": ErrorResponse}},
    )
    api.include_router(dashboard_router)
    api.include_router(finance_router)
    api.include_router(identity_router)
    api.include_router(material_router)
    api.include_router(scheduling_router)
    api.include_router(student_router)
    api.include_router(workspace_router)
    app.include_router(api)

    @app.get(DOCS_URL, include_in_schema=False)
    async def scalar_docs() -> HTMLResponse:
        return get_scalar_api_reference(
            openapi_url=OPENAPI_URL,
            title=app.title,
            persist_auth=True,
        )

    @app.get("/health", tags=["health"])
    async def health(response: Response) -> dict[str, str]:
        if app.state.relay is not None and app.state.relay.done():
            response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
            return {"status": "DOWN"}
        return {"status": "UP"}

    return app
