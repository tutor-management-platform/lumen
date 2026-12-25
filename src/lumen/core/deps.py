from collections.abc import AsyncIterator
from typing import Annotated

import httpx
from fastapi import Depends, Query

from lumen.core.schemas.pagination import DEFAULT_SIZE, MAX_SIZE
from lumen.shared.pagination import PageRequest


def get_page_request(
    page: Annotated[int, Query(ge=0)] = 0,
    size: Annotated[int, Query(ge=1)] = DEFAULT_SIZE,
) -> PageRequest:
    return PageRequest(page=page, size=min(size, MAX_SIZE))


async def get_http_client() -> AsyncIterator[httpx.AsyncClient]:
    async with httpx.AsyncClient(timeout=5) as client:
        yield client


PageRequestDep = Annotated[PageRequest, Depends(get_page_request)]
HttpClientDep = Annotated[httpx.AsyncClient, Depends(get_http_client)]
