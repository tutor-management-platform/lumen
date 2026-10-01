from datetime import timedelta

import httpx
import pytest
from fastapi import APIRouter, FastAPI, Request
from limits import parse

from lumen.core.errors import register_exception_handlers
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


@pytest.mark.parametrize(
    ("limit", "window", "expected"),
    [
        (10, timedelta(hours=1), "10 per 3600 second"),
        (30, timedelta(minutes=1), "30 per 60 second"),
    ],
)
def test_per_window_reads_as_a_limits_string(limit, window, expected):
    assert str(parse(per_window(limit, window))) == expected


async def test_throttles_in_the_shared_error_schema(settings):
    async with build_client(settings.model_copy(update={"redis_url": "memory://"})) as client:
        for _ in range(2):
            assert (await client.get("/ping")).status_code == 200

        response = await client.get("/ping")

    retry_after = response.headers["retry-after"]
    assert response.status_code == 429
    assert set(response.json()) == {"status", "message", "timestamp"}
    assert response.json()["message"] == f"Too many requests, retry in {retry_after} seconds"
    assert 0 < int(retry_after) <= 60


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


def test_bounds_every_call_by_the_timeout(settings):
    bind_storage(settings.model_copy(update={"redis_timeout": timedelta(milliseconds=100)}))

    kwargs = limiter._storage.storage.connection_pool.connection_kwargs

    assert kwargs["socket_timeout"] == 0.1
    assert kwargs["socket_connect_timeout"] == 0.1
    assert kwargs["retry"].get_retries() == 0
