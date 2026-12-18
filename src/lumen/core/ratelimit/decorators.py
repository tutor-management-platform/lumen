from collections.abc import Callable
from datetime import timedelta
from typing import Any

from fastapi import Request

from lumen.core.ratelimit.deps import get_client_ip
from lumen.core.ratelimit.throttle import limiter, per_window


def limit(
    *, requests: int, window: timedelta, key: Callable[[Request], str] = get_client_ip
) -> Callable[..., Any]:
    return limiter.limit(per_window(requests, window), key_func=key)
