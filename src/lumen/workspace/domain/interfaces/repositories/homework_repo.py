from abc import ABC, abstractmethod

from lumen.core.schemas.pagination import PageRequest, PageResponse
from lumen.shared.domain.ids import HomeworkId, WorkspaceId
from lumen.workspace.domain.entities.homework import Homework
from lumen.workspace.domain.enums.homework_status import HomeworkStatus


class HomeworkRepository(ABC):
    @abstractmethod
    async def get_by_id(self, homework_id: HomeworkId) -> Homework | None: ...

    @abstractmethod
    async def get_all(
        self, workspace_ids: list[WorkspaceId], status: HomeworkStatus | None, page: PageRequest
    ) -> PageResponse[Homework]: ...

    @abstractmethod
    async def save(self, homework: Homework) -> None: ...

    @abstractmethod
    async def update(self, homework: Homework) -> None: ...

    @abstractmethod
    async def delete(self, homework_id: HomeworkId) -> None: ...
