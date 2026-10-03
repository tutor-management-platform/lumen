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


async def test_allows_the_configured_requests_per_window(settings):
    app = FastAPI()
    register_exception_handlers(app)
    app.state.limiter = bind_storage(settings.model_copy(update={"redis_url": "memory://"}))
    app.include_router(router)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        statuses = [(await client.get("/limited")).status_code for _ in range(3)]
        response = await client.get("/limited")

    assert statuses == [200, 200, 429]
    assert 0 < int(response.headers["retry-after"]) <= 60
