from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class PageRequest:
    page: int
    size: int

    @property
    def limit(self) -> int:
        return self.size

    @property
    def offset(self) -> int:
        return self.page * self.size


@dataclass(frozen=True, slots=True)
class Page[T]:
    items: list[T]
    total: int
