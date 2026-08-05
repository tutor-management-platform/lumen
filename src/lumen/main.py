from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.sessions import SessionMiddleware

from lumen.core.config import Settings, get_settings
from lumen.core.errors import register_exception_handlers
from lumen.identity.infrastructure.security import build_oauth_registry
from lumen.identity.presentation.api import router as identity_router
from lumen.student.presentation.api import router as student_router
from lumen.workspace.presentation.api import router as workspace_router

API_PREFIX = "/api"
OAUTH_SESSION_COOKIE = "oauth_state"


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    app = FastAPI(title="Lumen API", version="0.1.0")
    app.state.oauth = build_oauth_registry(settings)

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

    app.include_router(identity_router, prefix=API_PREFIX)
    app.include_router(student_router, prefix=API_PREFIX)
    app.include_router(workspace_router, prefix=API_PREFIX)

    @app.get("/health", tags=["health"])
    async def health() -> dict[str, str]:
        return {"status": "UP"}

    return app


app = create_app()
