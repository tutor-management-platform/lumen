from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from redis.asyncio import Redis
from redis.asyncio.retry import Retry
from redis.backoff import NoBackoff

from lumen.core.config import Settings


@asynccontextmanager
async def open_redis(settings: Settings) -> AsyncIterator[Redis]:
    client = Redis.from_url(
        settings.redis_url,
        socket_timeout=settings.redis_timeout.total_seconds(),
        socket_connect_timeout=settings.redis_timeout.total_seconds(),
        retry=Retry(NoBackoff(), retries=0),
    )
    try:
        yield client
    finally:
        await client.aclose()
