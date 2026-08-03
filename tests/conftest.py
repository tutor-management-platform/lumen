import os
import subprocess
import sys
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from testcontainers.community.postgres import PostgresContainer

from lumen.core.config import Settings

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
}

CONTAINER_FIXTURES = frozenset({"postgres", "database_env", "alembic", "session", "client"})


def pytest_collection_modifyitems(items):
    for item in items:
        if CONTAINER_FIXTURES & set(getattr(item, "fixturenames", ())):
            item.add_marker("integration")


@pytest.fixture
def test_env() -> dict[str, str]:
    return TEST_ENV


@pytest.fixture
def settings(monkeypatch) -> Settings:
    for key, value in TEST_ENV.items():
        monkeypatch.setenv(key, value)
    return Settings(_env_file=None)


@pytest.fixture(scope="session")
def postgres() -> Iterator[PostgresContainer]:
    with PostgresContainer("postgres:17-alpine") as container:
        yield container


@pytest.fixture(scope="session")
def database_env(postgres: PostgresContainer) -> dict[str, str]:
    return os.environ | {
        "POSTGRES_HOST": postgres.get_container_host_ip(),
        "POSTGRES_PORT": str(postgres.get_exposed_port(5432)),
        "POSTGRES_DB": postgres.dbname,
        "POSTGRES_USER": postgres.username,
        "POSTGRES_PASSWORD": postgres.password,
    }


@pytest.fixture
def alembic(database_env: dict[str, str]):
    def run(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(  # noqa: S603
            [sys.executable, "-m", "alembic", *args],
            cwd=PROJECT_ROOT,
            env=database_env,
            capture_output=True,
            text=True,
            check=True,
        )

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
