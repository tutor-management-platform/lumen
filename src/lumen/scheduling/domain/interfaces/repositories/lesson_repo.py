from abc import abstractmethod
from datetime import datetime
from typing import Protocol

from lumen.scheduling.domain.entities import Lesson, LessonStatus
from lumen.shared.domain.ids import LessonId, UserId, WorkspaceId


class LessonRepository(Protocol):
    @abstractmethod
    async def create(self, lesson: Lesson) -> None: ...

    @abstractmethod
    async def update(self, lesson: Lesson) -> None: ...

    @abstractmethod
    async def delete(self, lesson_id: LessonId) -> None: ...

    @abstractmethod
    async def get_by_id(self, lesson_id: LessonId) -> Lesson | None: ...

    @abstractmethod
    async def list_in_range(
        self,
        tutor_id: UserId,
        start: datetime,
        end: datetime,
        status: LessonStatus | None,
        workspace_id: WorkspaceId | None,
    ) -> list[Lesson]: ...

    @abstractmethod
    async def list_billable(self, tutor_id: UserId, until: datetime) -> list[Lesson]: ...

    @abstractmethod
    async def list_upcoming_ids(self, tutor_id: UserId) -> list[LessonId]: ...
