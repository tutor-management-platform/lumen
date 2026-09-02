from abc import ABC, abstractmethod

from lumen.core.schemas.pagination import PageRequest, PageResponse
from lumen.homework.domain.entities.homework import Homework
from lumen.homework.domain.enums import HomeworkStatus
from lumen.shared.domain.ids import HomeworkId, UserId, WorkspaceId


class HomeworkRepository(ABC):
    @abstractmethod
    async def get_by_id(self, tutor_id: UserId, homework_id: HomeworkId) -> Homework | None:
        ""

    @abstractmethod
    async def get_all(
        self, tutor_id: UserId, workspace_id: WorkspaceId | None, status: HomeworkStatus | None, page: PageRequest
    ) -> PageResponse[Homework]:
        ""

    @abstractmethod
    async def get_all_for_student(
        self, student_id: UserId, workspace_id: WorkspaceId | None, status: HomeworkStatus | None, page: PageRequest
    ) -> PageResponse[Homework]:
        ""

    @abstractmethod
    async def save(self, homework: Homework) -> None:
        ""

    @abstractmethod
    async def update(self, homework: Homework) -> None:
        ""

    @abstractmethod
    async def delete(self, homework_id: HomeworkId) -> None:
        ""
