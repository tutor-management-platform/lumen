from abc import abstractmethod
from typing import Protocol

from lumen.material.domain.entities import MaterialCategory
from lumen.shared.domain.ids import MaterialCategoryId, UserId


class MaterialCategoryRepository(Protocol):
    @abstractmethod
    async def create(self, category: MaterialCategory) -> None: ...

    @abstractmethod
    async def update(self, category: MaterialCategory) -> None: ...

    @abstractmethod
    async def delete(self, category_id: MaterialCategoryId) -> None: ...

    @abstractmethod
    async def get_by_id(self, category_id: MaterialCategoryId) -> MaterialCategory | None: ...

    @abstractmethod
    async def list_by_tutor(self, tutor_id: UserId) -> list[MaterialCategory]: ...

    @abstractmethod
    async def exists(self, tutor_id: UserId, category_id: MaterialCategoryId) -> bool: ...

    @abstractmethod
    async def exists_with_name(self, tutor_id: UserId, name: str) -> bool: ...
