import httpx
import pytest
from fastapi import FastAPI

from lumen.core.deps import PageRequestDep, get_http_client, get_page_request
from lumen.core.schemas.pagination import MAX_SIZE


def test_builds_the_page_request_from_the_query():
    page_request = get_page_request(page=3, size=5)

    assert (page_request.page, page_request.size) == (3, 5)


@pytest.mark.parametrize(("size", "expected"), [(100, 100), (101, MAX_SIZE)])
def test_cuts_the_page_size_to_the_largest_allowed(size, expected):
    assert get_page_request(page=0, size=size).size == expected


@pytest.mark.parametrize("query", ["page=-1", "size=0"])
async def test_rejects_a_page_that_cannot_exist(query):
    app = FastAPI()

    @app.get("/")
    async def read(page_request: PageRequestDep) -> None: ...

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app), base_url="http://test"
    ) as client:
        response = await client.get(f"/?{query}")

    assert response.status_code == 422


async def test_lends_a_five_second_client_for_the_request_and_closes_it():
    dependency = get_http_client()
    client = await anext(dependency)

    assert client.timeout == httpx.Timeout(5)

    await dependency.aclose()

    assert client.is_closed
