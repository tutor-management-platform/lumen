import asyncio
from datetime import timedelta

import asyncpg
import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.core.db.notifications import listening

CHANNEL = "lumen_test"
SHORT = timedelta(milliseconds=200)
LONG = timedelta(minutes=5)


@pytest.fixture
def url(database_env) -> sa.URL:
    return sa.URL.create(
        drivername="postgresql+asyncpg",
        username=database_env["POSTGRES_USER"],
        password=database_env["POSTGRES_PASSWORD"],
        host=database_env["POSTGRES_HOST"],
        port=int(database_env["POSTGRES_PORT"]),
        database=database_env["POSTGRES_DB"],
    )


class Handler:
    def __init__(self, failures: int = 0) -> None:
        self.calls = 0
        self.failures = failures
        self.called = asyncio.Condition()

    async def __call__(self) -> None:
        async with self.called:
            self.calls += 1
            self.called.notify_all()
        if self.calls <= self.failures:
            raise RuntimeError("boom")

    async def wait_for(self, calls: int) -> None:
        async with self.called:
            await asyncio.wait_for(self.called.wait_for(lambda: self.calls >= calls), timeout=5)


async def notify(url: sa.URL) -> None:
    connection = await asyncpg.connect(
        url.set(drivername="postgresql").render_as_string(hide_password=False)
    )
    try:
        await connection.execute(f"NOTIFY {CHANNEL}")
    finally:
        await connection.close()


async def listeners(session: AsyncSession) -> list[int]:
    query = "SELECT pid FROM pg_stat_activity WHERE query LIKE 'LISTEN%lumen_test%'"
    pids = list((await session.execute(sa.text(query))).scalars())
    await session.rollback()
    return pids


class TestListening:
    # GIVEN a channel without notifications and a long interval
    # WHEN listening starts
    # THEN the handler runs once at the start
    async def test_handles_once_on_start(self, url):
        handler = Handler()

        async with listening(url, CHANNEL, handler, LONG):
            await handler.wait_for(1)

    # GIVEN a listener that has handled its start and has a long interval
    # WHEN a notification comes to the channel
    # THEN the handler runs again
    async def test_wakes_up_on_a_notification(self, url):
        handler = Handler()

        async with listening(url, CHANNEL, handler, LONG):
            await handler.wait_for(1)
            await notify(url)
            await handler.wait_for(2)

    # GIVEN a channel without notifications and a short interval
    # WHEN listening goes on
    # THEN the handler runs again after each interval
    async def test_wakes_up_without_a_notification_after_the_interval(self, url):
        handler = Handler()

        async with listening(url, CHANNEL, handler, SHORT):
            await handler.wait_for(3)

    # GIVEN a handler that fails on its first call
    # WHEN a notification comes after the failure
    # THEN the failure is logged, and the handler runs again
    async def test_keeps_listening_after_a_failed_handler(self, url, caplog):
        handler = Handler(failures=1)

        async with listening(url, CHANNEL, handler, LONG):
            await handler.wait_for(1)
            await notify(url)
            await handler.wait_for(2)

        assert "Handling lumen_test failed" in caplog.text

    # GIVEN a connection that is lost while the listener is added to it
    # WHEN the interval passes
    # THEN the loss is logged, and the handler runs on a new connection
    async def test_connects_again_when_the_listener_cannot_be_added(self, url, monkeypatch, caplog):
        add_listener = asyncpg.Connection.add_listener

        async def lose_connection(self, channel, callback):
            monkeypatch.setattr(asyncpg.Connection, "add_listener", add_listener)
            raise asyncpg.InterfaceError("connection is closed")

        monkeypatch.setattr(asyncpg.Connection, "add_listener", lose_connection)
        handler = Handler()

        async with listening(url, CHANNEL, handler, SHORT):
            await handler.wait_for(1)

        assert "Could not listen on lumen_test" in caplog.text

    # GIVEN a listener that has handled its start
    # WHEN Postgres closes its connection
    # THEN the handler runs again, and another connection listens to the channel
    async def test_connects_again_when_the_connection_is_closed(self, url, session):
        handler = Handler()

        async with listening(url, CHANNEL, handler, SHORT):
            await handler.wait_for(1)
            [closed] = await listeners(session)
            await session.execute(sa.text("SELECT pg_terminate_backend(:pid)"), {"pid": closed})
            await handler.wait_for(handler.calls + 2)
            [current] = await listeners(session)

        assert current != closed
