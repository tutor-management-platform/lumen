import os
import subprocess
import sys
from collections.abc import AsyncIterator, Iterator
from contextlib import suppress
from pathlib import Path

import httpx
import pytest
import sqlalchemy as sa
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from testcontainers.community.postgres import PostgresContainer
from testcontainers.core.container import DockerContainer
from testcontainers.core.wait_strategies import HttpWaitStrategy
from types_aiobotocore_s3 import S3Client

from lumen.core.config import Settings, get_settings
from lumen.core.db.session import get_engine, get_session_factory
from lumen.core.storage import open_client
from lumen.main import create_app

PROJECT_ROOT = Path(__file__).resolve().parents[1]

TEST_ENV = {
    "POSTGRES_DB": "lumen",
    "POSTGRES_USER": "lumen",
    "POSTGRES_PASSWORD": "s3cr3t",
    "JWT_SECRET": "jwt-secret-long-enough-for-hs256-x",
    "SESSION_SECRET": "session-secret-long-enough-for-signing",
    "GOOGLE_CLIENT_ID": "client-id",
    "GOOGLE_CLIENT_SECRET": "client-secret",
    "OAUTH_TOKEN_ENCRYPTION_KEY": "SNdLUf62447iFOPdMpivf3hxftozC0oCTYk7F-sboCI=",
    "S3_ACCESS_KEY_ID": "test-access-key",
    "S3_SECRET_ACCESS_KEY": "test-secret-key",
    "S3_BUCKET": "lumen-test",
}

MINIO_ROOT_USER = "lumen-test"
MINIO_ROOT_PASSWORD = "lumen-test-secret"
MINIO_BUCKET = "lumen-test"

CONTAINER_FIXTURES = frozenset(
    {"postgres", "database_env", "alembic", "session", "client", "minio", "storage", "s3_api"}
)


def pytest_collection_modifyitems(items):
    for item in items:
        if CONTAINER_FIXTURES & set(getattr(item, "fixturenames", ())):
            item.add_marker("integration")


@pytest.fixture(autouse=True)
def ignore_dotenv(monkeypatch):
    # Settings reads .env by default, so any key a developer has locally but TEST_ENV does not
    # pin leaks into the app under test. CI has no .env, so those runs disagree with local ones.
    monkeypatch.setitem(Settings.model_config, "env_file", None)


@pytest.fixture
def test_env() -> dict[str, str]:
    return TEST_ENV


@pytest.fixture
def settings(monkeypatch) -> Settings:
    for key, value in TEST_ENV.items():
        monkeypatch.setenv(key, value)
    return Settings(_env_file=None)


@pytest.fixture(scope="session")
def minio() -> Iterator[DockerContainer]:
    container = (
        DockerContainer("minio/minio:RELEASE.2025-04-22T22-12-26Z")
        .with_command("server /data")
        .with_env("MINIO_ROOT_USER", MINIO_ROOT_USER)
        .with_env("MINIO_ROOT_PASSWORD", MINIO_ROOT_PASSWORD)
        .with_exposed_ports(9000)
        .waiting_for(HttpWaitStrategy(9000, "/minio/health/live"))
    )
    with container:
        yield container


@pytest.fixture
def minio_env(minio: DockerContainer) -> dict[str, str]:
    endpoint = f"http://{minio.get_container_host_ip()}:{minio.get_exposed_port(9000)}"
    return TEST_ENV | {
        "S3_ENDPOINT_URL": endpoint,
        "S3_ACCESS_KEY_ID": MINIO_ROOT_USER,
        "S3_SECRET_ACCESS_KEY": MINIO_ROOT_PASSWORD,
        "S3_BUCKET": MINIO_BUCKET,
    }


@pytest.fixture(scope="session")
def storage_settings(minio: DockerContainer) -> Settings:
    endpoint = f"http://{minio.get_container_host_ip()}:{minio.get_exposed_port(9000)}"
    return Settings(
        _env_file=None,
        postgres_db="lumen",
        postgres_user="lumen",
        postgres_password="s3cr3t",
        jwt_secret="jwt-secret-long-enough-for-hs256-x",
        session_secret="session-secret-long-enough-for-signing",
        google_client_id="client-id",
        google_client_secret="client-secret",
        oauth_token_encryption_key="SNdLUf62447iFOPdMpivf3hxftozC0oCTYk7F-sboCI=",
        s3_endpoint_url=endpoint,
        s3_access_key_id=MINIO_ROOT_USER,
        s3_secret_access_key=MINIO_ROOT_PASSWORD,
        s3_bucket=MINIO_BUCKET,
    )


@pytest.fixture
async def s3_api(storage_settings: Settings) -> AsyncIterator[S3Client]:
    async with open_client(storage_settings) as api:
        with suppress(api.exceptions.BucketAlreadyOwnedByYou):
            await api.create_bucket(Bucket=MINIO_BUCKET)

        yield api

        paginator = api.get_paginator("list_objects_v2")
        async for page in paginator.paginate(Bucket=MINIO_BUCKET):
            for item in page.get("Contents", []):
                await api.delete_object(Bucket=MINIO_BUCKET, Key=item["Key"])


@pytest.fixture(scope="session")
def postgres() -> Iterator[PostgresContainer]:
    with PostgresContainer("postgres:17-alpine") as container:
        yield container


@pytest.fixture(scope="session")
def database_env(postgres: PostgresContainer) -> dict[str, str]:
    # Alembic runs in a subprocess that builds the whole Settings object, so it needs every
    # required secret and not only the database ones. Locally those come from .env, which
    # CI does not have, so hand them over explicitly.
    return (
        os.environ
        | TEST_ENV
        | {
            "POSTGRES_HOST": postgres.get_container_host_ip(),
            "POSTGRES_PORT": str(postgres.get_exposed_port(5432)),
            "POSTGRES_DB": postgres.dbname,
            "POSTGRES_USER": postgres.username,
            "POSTGRES_PASSWORD": postgres.password,
        }
    )


@pytest.fixture
def alembic(database_env: dict[str, str]):
    def run(*args: str) -> subprocess.CompletedProcess[str]:
        result = subprocess.run(  # noqa: S603
            [sys.executable, "-m", "alembic", *args],
            cwd=PROJECT_ROOT,
            env=database_env,
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode:
            # CalledProcessError hides the output, which leaves a CI failure unreadable.
            pytest.fail(f"alembic {' '.join(args)} failed:\n{result.stdout}\n{result.stderr}")
        return result

    return run


@pytest.fixture
async def session(alembic, database_env: dict[str, str]) -> AsyncIterator[AsyncSession]:
    alembic("upgrade", "head")

    url = sa.URL.create(
        drivername="postgresql+asyncpg",
        username=database_env["POSTGRES_USER"],
        password=database_env["POSTGRES_PASSWORD"],
        host=database_env["POSTGRES_HOST"],
        port=int(database_env["POSTGRES_PORT"]),
        database=database_env["POSTGRES_DB"],
    )
    engine = create_async_engine(url)
    try:
        async with AsyncSession(engine, expire_on_commit=False) as db_session:
            yield db_session
            await db_session.rollback()
        async with engine.begin() as connection:
            await connection.execute(sa.text('TRUNCATE TABLE "user" CASCADE'))
    finally:
        await engine.dispose()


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
