import asyncio
from datetime import timedelta

import asyncpg
import pytest
import sqlalchemy as sa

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
