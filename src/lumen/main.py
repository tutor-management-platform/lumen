from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from lumen.core.config import Settings, get_settings
from lumen.core.errors import register_exception_handlers
from lumen.identity.presentation.api import router as identity_router

API_PREFIX = "/api"


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    app = FastAPI(title="Lumen API", version="0.1.0")

    register_exception_handlers(app)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_allowed_origins,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["*"],
        allow_credentials=True,
    )

    app.include_router(identity_router, prefix=API_PREFIX)

    @app.get("/health", tags=["health"])
    async def health() -> dict[str, str]:
        return {"status": "UP"}

    return app


app = create_app()
