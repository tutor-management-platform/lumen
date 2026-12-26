from datetime import timedelta

import httpx
import pytest
from fastapi import APIRouter, FastAPI, Request
from limits import parse

from lumen.core.errors.handlers import register_exception_handlers
from lumen.core.ratelimit import bind_storage, limiter, per_window

router = APIRouter()


@router.get("/ping")
@limiter.limit("2/minute")
async def ping(request: Request) -> str:
    return "pong"


def build_client(settings) -> httpx.AsyncClient:
    app = FastAPI()
    register_exception_handlers(app)
    app.state.limiter = bind_storage(settings)
    app.include_router(router)
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


# GIVEN a number of requests and a time window
# WHEN the limit is written as a string
# THEN the library reads it as this number for this window in seconds
@pytest.mark.parametrize(
    ("limit", "window", "expected"),
    [
        (10, timedelta(hours=1), "10 per 3600 second"),
        (30, timedelta(minutes=1), "30 per 60 second"),
    ],
)
def test_per_window_reads_as_a_limits_string(limit, window, expected):
    assert str(parse(per_window(limit, window))) == expected


# GIVEN a Redis server that is down and a route that allows two requests a minute
# WHEN it is requested three times
# THEN the third request is refused, because the requests are counted in memory
async def test_counts_in_memory_when_the_store_is_down(settings):
    settings = settings.model_copy(
        update={"redis_url": "redis://127.0.0.1:1/0", "redis_timeout": timedelta(milliseconds=50)}
    )

    async with build_client(settings) as client:
        for _ in range(2):
            assert (await client.get("/ping")).status_code == 200

        response = await client.get("/ping")

    assert response.status_code == 429
    assert 0 < int(response.headers["retry-after"]) <= 60


# GIVEN a timeout for Redis in the settings
# WHEN the limiter is connected to Redis
# THEN the connection uses this timeout for every call and does not retry
def test_bounds_every_call_by_the_timeout(settings):
    bind_storage(settings.model_copy(update={"redis_timeout": timedelta(milliseconds=100)}))

    kwargs = limiter._storage.storage.connection_pool.connection_kwargs

    assert kwargs["socket_timeout"] == 0.1
    assert kwargs["socket_connect_timeout"] == 0.1
    assert kwargs["retry"].get_retries() == 0
