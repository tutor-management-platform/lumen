from collections.abc import AsyncIterator

import httpx
import pytest
import sqlalchemy as sa
from fastapi import FastAPI

from lumen.core.config import get_settings
from lumen.core.db.session import get_engine, get_session_factory
from lumen.main import create_app

DATABASE_KEYS = (
    "POSTGRES_HOST",
    "POSTGRES_PORT",
    "POSTGRES_DB",
    "POSTGRES_USER",
    "POSTGRES_PASSWORD",
)


def _clear_caches() -> None:
    get_settings.cache_clear()
    get_engine.cache_clear()
    get_session_factory.cache_clear()


@pytest.fixture
def app(alembic, database_env, test_env, monkeypatch) -> FastAPI:
    alembic("upgrade", "head")

    for key, value in test_env.items():
        monkeypatch.setenv(key, value)
    for key in DATABASE_KEYS:
        monkeypatch.setenv(key, database_env[key])

    _clear_caches()
    return create_app()


@pytest.fixture
async def client(app) -> AsyncIterator[httpx.AsyncClient]:
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as api_client:
            yield api_client

        engine = get_engine()
        async with engine.begin() as connection:
            await connection.execute(sa.text('TRUNCATE TABLE "user" CASCADE'))
        await engine.dispose()
    finally:
        _clear_caches()


@pytest.fixture
def credentials() -> dict[str, str]:
    return {"email": "ada@lumen.io", "password": "s3cret-password"}


@pytest.fixture
async def registered(client, credentials) -> dict[str, str]:
    await client.post(
        "/api/auth/register",
        json=credentials | {"fullName": "Ada Lovelace", "role": "TUTOR"},
    )
    return credentials


@pytest.fixture
async def signed_in(client, registered) -> dict[str, str]:
    await client.post("/api/auth/login", json=registered)
    return registered
