import asyncio
import os
import re
import subprocess
import sys
from collections.abc import AsyncIterator, Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
import sqlalchemy as sa
from fastapi import FastAPI
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from testcontainers.community.postgres import PostgresContainer
from testcontainers.community.redis import RedisContainer
from testcontainers.core.container import Reaper

from lumen.core.config import Settings, get_settings
from lumen.core.db.session import get_engine, get_session_factory
from lumen.core.db.uow import UnitOfWork
from lumen.core.email import EmailMessage, EmailSender
from lumen.core.outbox import OutboxRelay
from lumen.core.storage import FileStorage, ObjectInfo, PresignedUpload
from lumen.core.storage.deps import get_file_storage
from lumen.core.storage.objects import build_key
from lumen.core.storage.outbox import outbox_handlers as storage_outbox_handlers
from lumen.identity.infrastructure import security
from lumen.identity.presentation.outbox import outbox_handlers as identity_outbox_handlers
from lumen.main import create_app
from lumen.shared.domain.ids import UserId
from lumen.shared.errors import ExternalServiceError, ResourceNotFoundError
from lumen.student.domain.student import TutorStudent
from lumen.student.infrastructure.repositories import SqlAlchemyTutorStudentRepository
from lumen.student.presentation.outbox import outbox_handlers as student_outbox_handlers

PROJECT_ROOT = Path(__file__).resolve().parents[1]

TEST_ENV = {
    "POSTGRES_DB": "lumen",
    "POSTGRES_USER": "lumen",
    "POSTGRES_PASSWORD": "s3cr3t",
    "JWT_SECRET": "jwt-secret-long-enough-for-hs256-x",
    "SESSION_SECRET": "session-secret-long-enough-for-signing",
    "GOOGLE_CLIENT_ID": "client-id",
    "GOOGLE_CLIENT_SECRET": "client-secret",
    "ZOOM_CLIENT_ID": "zoom-client-id",
    "ZOOM_CLIENT_SECRET": "zoom-client-secret",
    "OAUTH_TOKEN_ENCRYPTION_KEY": "SNdLUf62447iFOPdMpivf3hxftozC0oCTYk7F-sboCI=",
    "S3_ACCESS_KEY_ID": "test-access-key",
    "S3_SECRET_ACCESS_KEY": "test-secret-key",
    "S3_BUCKET": "lumen-test",
    "EMAIL_BACKEND": "log",
    "EMAIL_FROM": "Lumen <no-reply@localhost>",
    "FRONTEND_URL": "http://localhost:5173",
    "OUTBOX_RELAY_ENABLED": "false",
}

CONTAINER_FIXTURES = frozenset({"postgres", "redis"})


def pytest_collection_modifyitems(items):
    for item in items:
        if CONTAINER_FIXTURES & set(getattr(item, "fixturenames", ())):
            item.add_marker("integration")


@pytest.fixture(scope="session", autouse=True)
def cheap_password_hashing() -> Iterator[None]:
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(security, "MEMORY_COST", 8)
        patch.setattr(security, "TIME_COST", 1)
        security._dummy_hash.cache_clear()
        yield
    security._dummy_hash.cache_clear()


@pytest.fixture(autouse=True)
def ignore_dotenv(monkeypatch):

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
def reaper() -> None:
    for _ in range(2):
        try:
            Reaper.get_instance()
            return
        except ConnectionError:
            Reaper.delete_instance()
    Reaper.get_instance()


@pytest.fixture(scope="session")
def postgres(reaper) -> Iterator[PostgresContainer]:
    with PostgresContainer("postgres:17-alpine") as container:
        yield container


@pytest.fixture(scope="session")
def redis(reaper) -> Iterator[RedisContainer]:
    with RedisContainer("redis:7-alpine") as container:
        yield container


def redis_url(container: RedisContainer) -> str:
    return f"redis://{container.get_container_host_ip()}:{container.get_exposed_port(6379)}/0"


@pytest.fixture
async def redis_client(redis: RedisContainer) -> AsyncIterator[Redis]:
    client = Redis(host=redis.get_container_host_ip(), port=int(redis.get_exposed_port(6379)))
    try:
        yield client
        await client.flushdb()
    finally:
        await client.aclose()


@pytest.fixture(scope="session")
def database_env(postgres: PostgresContainer) -> dict[str, str]:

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


def run_alembic(
    env: dict[str, str], *args: str, check: bool = True
) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(  # noqa: S603
        [sys.executable, "-m", "alembic", *args],
        cwd=PROJECT_ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    if check and result.returncode:
        pytest.fail(f"alembic {' '.join(args)} failed:\n{result.stdout}\n{result.stderr}")
    return result


@pytest.fixture(scope="session")
def migrated_database(database_env: dict[str, str]) -> None:
    run_alembic(database_env, "upgrade", "head")


@pytest.fixture
def alembic(database_env: dict[str, str]):
    def run(*args: str, check: bool = True, **env: str) -> subprocess.CompletedProcess[str]:
        return run_alembic(database_env | env, *args, check=check)

    return run


@pytest.fixture
async def session(migrated_database, database_env: dict[str, str]) -> AsyncIterator[AsyncSession]:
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
        async with engine.begin() as connection:
            await connection.execute(sa.text("TRUNCATE TABLE outbox"))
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


class FakeFileStorage(FileStorage):
    def __init__(self) -> None:
        self.reserved: dict[str, ObjectInfo] = {}
        self.stored: dict[str, ObjectInfo] = {}
        self.deleted: list[str] = []

    def finish_upload(self, key: str) -> None:
        self.stored[key] = self.reserved[key]

    async def generate_presigned_upload_url(
        self,
        prefix: str,
        filename: str,
        content_type: str,
        size_bytes: int,
        expires_in: timedelta | None = None,
    ) -> PresignedUpload:
        key = build_key(prefix, filename)
        self.reserved[key] = ObjectInfo(key=key, size_bytes=size_bytes, content_type=content_type)
        return PresignedUpload(
            key=key,
            url=f"https://storage.test/{key}?signature=upload",
            required_headers={"Content-Type": content_type, "Content-Length": str(size_bytes)},
            expires_at=datetime.now(UTC) + timedelta(minutes=15),
        )

    async def generate_presigned_download_url(
        self,
        key: str,
        filename: str,
        expires_in: timedelta | None = None,
        *,
        inline: bool = False,
        check_exists: bool = True,
    ) -> str:
        return f"https://storage.test/{key}?signature=download"

    async def put_object(self, prefix: str, filename: str, content_type: str, data: bytes) -> str:
        key = build_key(prefix, filename)
        self.stored[key] = ObjectInfo(key=key, size_bytes=len(data), content_type=content_type)
        return key

    async def get_object_info(self, key: str) -> ObjectInfo:
        if key not in self.stored:
            raise ResourceNotFoundError("Stored file", key)
        return self.stored[key]

    async def delete_object(self, key: str) -> None:
        self.deleted.append(key)
        self.stored.pop(key, None)

    async def list_object_keys(self, prefix: str) -> list[str]:
        return [key for key in self.stored if key.startswith(f"{prefix.strip('/')}/")]


@pytest.fixture
def file_storage() -> FakeFileStorage:
    return FakeFileStorage()


class FakeEmailSender(EmailSender):
    def __init__(self) -> None:
        self.messages: list[EmailMessage] = []
        self.fail = False
        self.relay: OutboxRelay | None = None

    async def send(self, message: EmailMessage) -> None:
        if self.fail:
            raise ExternalServiceError("MessageRejected")
        self.messages.append(message)

    async def deliver(self) -> None:
        assert self.relay is not None
        await self.relay()

    def token_for(self, email: str) -> str:
        for message in reversed(self.messages):
            if message.to == email:
                match = re.search(r"/invitations/([A-Za-z0-9_-]+)", message.text)
                assert match is not None
                return match.group(1)
        raise AssertionError(f"no email was sent to {email}")


@pytest.fixture
def email_sender() -> FakeEmailSender:
    return FakeEmailSender()


@pytest.fixture
def sign_in_elsewhere(client):
    async def sign_in(credentials: dict[str, str]) -> dict[str, str]:
        saved = httpx.Cookies(client.cookies)
        response = await client.post(
            "/api/v1/auth/login", json=credentials, headers={"X-Forwarded-For": "203.0.113.99"}
        )
        assert response.status_code == 204
        client.cookies = saved
        return {"Authorization": f"Bearer {response.cookies['access_token']}"}

    return sign_in


@pytest.fixture
def enrol_student(client, email_sender, sign_in_elsewhere):
    async def run(student: dict[str, str], tutor_headers: dict[str, str] | None = None) -> dict:
        invited = await client.post(
            "/api/v1/students/invitations", json={"email": student["email"]}, headers=tutor_headers
        )
        assert invited.status_code == 202
        await email_sender.deliver()
        token = email_sender.token_for(student["email"])
        accepted = await client.post(
            f"/api/v1/invitations/{token}/accept", headers=await sign_in_elsewhere(student)
        )
        assert accepted.status_code == 201
        return accepted.json()["data"]

    return run


@pytest.fixture
def add_to_roster(client):
    async def run(student: dict[str, str], tutor_headers: dict[str, str] | None = None) -> str:
        tutor_id = (await client.get("/api/v1/users/me", headers=tutor_headers)).json()["data"][
            "id"
        ]
        async with get_session_factory()() as session:
            student_id = await session.scalar(
                sa.text('SELECT id FROM "user" WHERE email = :email'),
                {"email": student["email"]},
            )
            entry = TutorStudent(tutor_id=UserId(tutor_id), student_id=UserId(student_id))
            await SqlAlchemyTutorStudentRepository(session).create(entry)
            await session.commit()
        return str(entry.id)

    return run


@pytest.fixture
def app(
    migrated_database,
    database_env,
    test_env,
    monkeypatch,
    file_storage,
    email_sender,
    redis,
    redis_client,
) -> FastAPI:
    for key, value in test_env.items():
        monkeypatch.setenv(key, value)
    for key in DATABASE_KEYS:
        monkeypatch.setenv(key, database_env[key])
    monkeypatch.setenv("REDIS_URL", redis_url(redis))

    _clear_caches()
    app = create_app()
    app.dependency_overrides[get_file_storage] = lambda: file_storage
    email_sender.relay = OutboxRelay(
        get_session_factory(),
        {
            **storage_outbox_handlers(file_storage),
            **student_outbox_handlers(email_sender, get_settings()),
            **identity_outbox_handlers(email_sender, get_settings()),
        },
        timedelta(minutes=5),
    )
    return app


@pytest.fixture
def outbox_relay(app, email_sender) -> OutboxRelay:
    return email_sender.relay


@pytest.fixture
async def client(app) -> AsyncIterator[httpx.AsyncClient]:
    try:
        async with get_engine().begin() as connection:
            await connection.execute(sa.text("TRUNCATE TABLE outbox"))
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as api_client:
            yield api_client

        async with get_engine().begin() as connection:
            await connection.execute(sa.text('TRUNCATE TABLE "user" CASCADE'))
    finally:
        _clear_caches()


@pytest.fixture
def credentials() -> dict[str, str]:
    return {"email": "ada@lumen.io", "password": "s3cret-password"}


@pytest.fixture
async def registered(client, credentials) -> dict[str, str]:
    await client.post(
        "/api/v1/auth/register",
        json=credentials | {"fullName": "Ada Lovelace", "role": "TUTOR"},
    )
    return credentials


@pytest.fixture
async def signed_in(client, registered) -> dict[str, str]:
    await client.post("/api/v1/auth/login", json=registered)
    return registered


@pytest.fixture
def interrupt(monkeypatch):
    def install(target: type, method: str, action, *, before: bool = False) -> None:
        original = getattr(target, method)

        async def act() -> None:
            async with asyncio.timeout(5):
                response = await action()
            if response is not None:
                response.raise_for_status()

        async def interrupted(self, *args, **kwargs):
            monkeypatch.setattr(target, method, original)
            if before:
                await act()
            result = await original(self, *args, **kwargs)
            if not before:
                await act()
            return result

        monkeypatch.setattr(target, method, interrupted)

    return install


async def finished_or_waiting_for_a_lock(task: asyncio.Task) -> None:
    waiting = sa.text("SELECT count(*) FROM pg_locks WHERE NOT granted")
    async with get_engine().connect() as connection:
        while not task.done() and not await connection.scalar(waiting):
            pass


@pytest.fixture
def overlap(interrupt):
    async def run(first, second, *, at=(UnitOfWork, "commit"), before: bool = True):
        started: list[asyncio.Task] = []

        async def start_second() -> None:
            started.append(asyncio.create_task(second()))
            await finished_or_waiting_for_a_lock(started[0])

        interrupt(*at, start_second, before=before)
        async with asyncio.timeout(10):
            return await first(), await started[0]

    return run
