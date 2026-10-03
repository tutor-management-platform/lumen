import httpx
import pytest

from lumen.core.deps import get_http_client, get_page_request
from lumen.core.schemas.pagination import DEFAULT_SIZE, MAX_SIZE


class TestGetPageRequest:
    def test_defaults_to_the_first_page(self):
        page_request = get_page_request()

        assert page_request.page == 0
        assert page_request.size == DEFAULT_SIZE

    def test_passes_the_query_values_through(self):
        page_request = get_page_request(page=3, size=5)

        assert page_request.offset == 15
        assert page_request.limit == 5

    @pytest.mark.parametrize(("size", "expected"), [(MAX_SIZE + 1, MAX_SIZE), (MAX_SIZE, MAX_SIZE)])
    def test_clamps_an_oversized_page(self, size, expected):
        assert get_page_request(size=size).size == expected


class TestGetHttpClient:
    async def test_gives_up_on_a_slow_service_after_five_seconds(self):
        dependency = get_http_client()
        client = await anext(dependency)

        assert client.timeout == httpx.Timeout(5)
        await dependency.aclose()

    async def test_closes_the_client_after_the_request(self):
        dependency = get_http_client()
        client = await anext(dependency)

        await dependency.aclose()

        assert client.is_closed
