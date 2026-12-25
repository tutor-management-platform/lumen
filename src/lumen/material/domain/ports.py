from abc import abstractmethod
from typing import Protocol

from lumen.material.domain.category import MaterialCategory
from lumen.material.domain.material import Material
from lumen.shared.domain.ids import MaterialCategoryId, MaterialId, UserId


class MaterialRepository(Protocol):
    @abstractmethod
    async def create(self, material: Material) -> None: ...

    @abstractmethod
    async def update(self, material: Material) -> None: ...

    @abstractmethod
    async def delete(self, material_id: MaterialId) -> None: ...

    @abstractmethod
    async def get_for_tutor(self, tutor_id: UserId, material_id: MaterialId) -> Material: ...

    @abstractmethod
    async def get_by_ids(
        self, tutor_id: UserId, material_ids: list[MaterialId]
    ) -> list[Material]: ...

    @abstractmethod
    async def list_by_tutor(
        self, tutor_id: UserId, category_id: MaterialCategoryId | None, limit: int, offset: int
    ) -> list[Material]: ...

    @abstractmethod
    async def count_by_tutor(
        self, tutor_id: UserId, category_id: MaterialCategoryId | None
    ) -> int: ...


class MaterialCategoryRepository(Protocol):
    @abstractmethod
    async def create(self, category: MaterialCategory) -> None: ...

    @abstractmethod
    async def update(self, category: MaterialCategory) -> None: ...

    @abstractmethod
    async def delete(self, category_id: MaterialCategoryId) -> None: ...

    @abstractmethod
    async def get_for_tutor(
        self, tutor_id: UserId, category_id: MaterialCategoryId
    ) -> MaterialCategory: ...

    @abstractmethod
    async def list_by_tutor(self, tutor_id: UserId) -> list[MaterialCategory]: ...

    @abstractmethod
    async def exists(self, tutor_id: UserId, category_id: MaterialCategoryId) -> bool: ...

    @abstractmethod
    async def exists_with_name(self, tutor_id: UserId, name: str) -> bool: ...
