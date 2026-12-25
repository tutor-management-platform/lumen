from math import ceil

from lumen.core.schemas.base import BaseSchema
from lumen.shared.pagination import PageRequest

DEFAULT_SIZE = 20
MAX_SIZE = 100


class PageResponse[T](BaseSchema):
    content: list[T]
    page: int
    size: int
    total_elements: int
    total_pages: int

    @classmethod
    def of(
        cls, content: list[T], page_request: PageRequest, total_elements: int
    ) -> "PageResponse[T]":
        size = page_request.size
        return cls(
            content=content,
            page=page_request.page,
            size=size,
            total_elements=total_elements,
            total_pages=0 if size == 0 else ceil(total_elements / size),
        )
