from collections.abc import Callable
from datetime import timedelta
from typing import Any

from lumen.core.ratelimit.throttle import limiter, per_window


def limit(*, requests: int, window: timedelta) -> Callable[..., Any]:
    return limiter.limit(per_window(requests, window))
