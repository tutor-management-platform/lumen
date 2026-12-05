from datetime import timedelta

import httpx
from fastapi import APIRouter, FastAPI, Request

from lumen.core.errors import register_exception_handlers
from lumen.core.ratelimit import bind_storage
from lumen.core.ratelimit.decorators import limit

router = APIRouter()


@router.get("/limited")
@limit(requests=2, window=timedelta(minutes=1))
async def limited(request: Request) -> str:
    return "ok"


@router.get("/per-caller")
@limit(requests=1, window=timedelta(minutes=1), key=lambda request: request.headers["x-caller"])
async def per_caller(request: Request) -> str:
    return "ok"


def client_for(settings) -> httpx.AsyncClient:
    app = FastAPI()
    register_exception_handlers(app)
    app.state.limiter = bind_storage(settings.model_copy(update={"redis_url": "memory://"}))
    app.include_router(router)
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


async def test_allows_the_configured_requests_per_window(settings):
    async with client_for(settings) as client:
        statuses = [(await client.get("/limited")).status_code for _ in range(3)]
        response = await client.get("/limited")

    assert statuses == [200, 200, 429]
    assert 0 < int(response.headers["retry-after"]) <= 60


async def test_counts_each_key_separately(settings):
    async with client_for(settings) as client:
        ann = [
            (await client.get("/per-caller", headers={"x-caller": "ann"})).status_code
            for _ in range(2)
        ]
        bob = (await client.get("/per-caller", headers={"x-caller": "bob"})).status_code

    assert ann == [200, 429]
    assert bob == 200
