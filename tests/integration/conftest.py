import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
from testcontainers.community.postgres import PostgresContainer

PROJECT_ROOT = Path(__file__).resolve().parents[2]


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
