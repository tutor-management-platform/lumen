import httpx

from lumen.core.deps import get_http_client, get_page_request


def test_builds_the_page_request_from_the_query():
    page_request = get_page_request(page=3, size=5)

    assert (page_request.page, page_request.size) == (3, 5)


async def test_lends_a_five_second_client_for_the_request_and_closes_it():
    dependency = get_http_client()
    client = await anext(dependency)

    assert client.timeout == httpx.Timeout(5)

    await dependency.aclose()

    assert client.is_closed
