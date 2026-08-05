from typing import Annotated

from fastapi import Depends, Query

from lumen.core.schemas.pagination import DEFAULT_SIZE, PageRequest


def get_page_request(
    page: Annotated[int, Query(ge=0)] = 0,
    size: Annotated[int, Query(ge=1)] = DEFAULT_SIZE,
) -> PageRequest:
    return PageRequest(page=page, size=size)


PageRequestDep = Annotated[PageRequest, Depends(get_page_request)]
