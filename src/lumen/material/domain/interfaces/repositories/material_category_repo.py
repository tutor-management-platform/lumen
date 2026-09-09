from abc import abstractmethod
from typing import Protocol

from lumen.shared.domain.ids import MaterialCategoryId, UserId


class MaterialCategoryRepository(Protocol):
    @abstractmethod
    async def exists(self, tutor_id: UserId, category_id: MaterialCategoryId) -> bool: ...
