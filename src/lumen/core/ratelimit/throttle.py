from datetime import timedelta

from limits.storage import storage_from_string
from limits.strategies import FixedWindowRateLimiter
from redis.backoff import NoBackoff
from redis.retry import Retry
from slowapi import Limiter

from lumen.core.config import Settings
from lumen.core.ratelimit.deps import get_client_ip

limiter = Limiter(key_func=get_client_ip, in_memory_fallback_enabled=True)


def bind_storage(settings: Settings) -> Limiter:
    storage = storage_from_string(
        settings.redis_url,
        socket_timeout=settings.redis_timeout.total_seconds(),
        socket_connect_timeout=settings.redis_timeout.total_seconds(),
        retry=Retry(NoBackoff(), retries=0),  # type: ignore[arg-type]
    )
    limiter._storage = storage
    limiter._limiter = FixedWindowRateLimiter(storage)
    limiter._storage_dead = False
    return limiter


def per_window(limit: int, window: timedelta) -> str:
    return f"{limit}/{window.total_seconds():.0f} seconds"
