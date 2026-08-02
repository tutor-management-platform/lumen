from math import ceil

from pydantic import BaseModel, ConfigDict, field_validator

from lumen.core.schemas.base import BaseSchema

DEFAULT_SIZE = 20
MAX_SIZE = 100


class PageRequest(BaseModel):
    """Normalised pagination input.

    Out-of-range values are clamped rather than rejected, matching the Java
    record: a bad page size should not fail the request.
    """

    model_config = ConfigDict(frozen=True)

    page: int = 0
    size: int = DEFAULT_SIZE

    @field_validator("page")
    @classmethod
    def _clamp_page(cls, value: int) -> int:
        return max(value, 0)

    @field_validator("size")
    @classmethod
    def _clamp_size(cls, value: int) -> int:
        if value < 1:
            return DEFAULT_SIZE
        return min(value, MAX_SIZE)

    @property
    def limit(self) -> int:
        return self.size

    @property
    def offset(self) -> int:
        return self.page * self.size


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
