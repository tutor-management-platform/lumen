import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager, suppress
from datetime import timedelta

import asyncpg
from sqlalchemy import URL

log = logging.getLogger(__name__)

type Handler = Callable[[], Awaitable[None]]


async def listen(url: URL, channel: str, handle: Handler, interval: timedelta) -> None:
    wake = asyncio.Event()
    dsn = url.set(drivername="postgresql").render_as_string(hide_password=False)
    while True:
        try:
            connection = await asyncpg.connect(dsn)
            try:
                await connection.add_listener(channel, lambda *_: wake.set())
                while not connection.is_closed():
                    wake.clear()
                    try:
                        await handle()
                    except Exception:
                        log.exception("Handling %s failed", channel)
                    with suppress(TimeoutError):
                        await asyncio.wait_for(wake.wait(), interval.total_seconds())
            finally:
                await connection.close()
        except Exception:
            log.warning("Could not listen on %s, retrying", channel, exc_info=True)
            await asyncio.sleep(interval.total_seconds())


@asynccontextmanager
async def listening(
    url: URL, channel: str, handle: Handler, interval: timedelta
) -> AsyncIterator[asyncio.Task[None]]:
    task = asyncio.create_task(listen(url, channel, handle, interval))
    try:
        yield task
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
