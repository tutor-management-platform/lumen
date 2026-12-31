from abc import abstractmethod
from collections.abc import Sequence
from datetime import datetime
from typing import Protocol
from uuid import UUID

from lumen.scheduling.domain.absence import LessonAbsence
from lumen.scheduling.domain.lesson import Lesson, LessonStatus
from lumen.scheduling.domain.series import LessonSeries, LessonSeriesSummary
from lumen.shared.domain.ids import (
    LessonId,
    LessonSeriesId,
    TutorStudentId,
    UserId,
    WorkspaceId,
)
from lumen.shared.errors import ScheduleConflict


class LessonRepository(Protocol):
    @abstractmethod
    async def create(self, lesson: Lesson) -> None: ...

    @abstractmethod
    async def create_many(self, lessons: Sequence[Lesson]) -> None: ...

    @abstractmethod
    async def find_conflicts(self, lessons: Sequence[Lesson]) -> list[ScheduleConflict]: ...

    @abstractmethod
    async def update(self, lesson: Lesson) -> None: ...

    @abstractmethod
    async def update_many(self, lessons: Sequence[Lesson]) -> None: ...

    @abstractmethod
    async def move_to_series(
        self, lesson_ids: Sequence[LessonId], series_id: LessonSeriesId
    ) -> None: ...

    @abstractmethod
    async def detach_from_series(self, series_id: LessonSeriesId) -> None: ...

    @abstractmethod
    async def delete(self, lesson_id: LessonId) -> None: ...

    @abstractmethod
    async def delete_many(self, lesson_ids: Sequence[LessonId]) -> None: ...

    @abstractmethod
    async def list_for_update(self, series_id: LessonSeriesId) -> list[Lesson]: ...

    @abstractmethod
    async def list_regular_starts(self, series_id: LessonSeriesId) -> list[datetime]: ...

    @abstractmethod
    async def get_by_id(self, lesson_id: LessonId) -> Lesson | None: ...

    @abstractmethod
    async def get_for_tutor(self, tutor_id: UserId, lesson_id: LessonId) -> Lesson: ...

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
    async def get_in_workspaces(
        self, workspace_ids: Sequence[WorkspaceId], lesson_id: LessonId
    ) -> Lesson: ...

    @abstractmethod
    async def list_in_workspaces(
        self,
        workspace_ids: Sequence[WorkspaceId],
        start: datetime,
        end: datetime,
        status: LessonStatus | None,
        workspace_id: WorkspaceId | None,
    ) -> list[Lesson]: ...

    @abstractmethod
    async def list_billable(self, tutor_id: UserId, until: datetime) -> list[Lesson]: ...

    @abstractmethod
    async def list_upcoming_ids(self, tutor_id: UserId) -> list[LessonId]: ...


class LessonSeriesRepository(Protocol):
    @abstractmethod
    async def create(self, series: LessonSeries) -> None: ...

    @abstractmethod
    async def update(self, series: LessonSeries) -> None: ...

    @abstractmethod
    async def delete_if_empty(self, series_id: LessonSeriesId) -> None: ...

    @abstractmethod
    async def get_by_id(self, series_id: LessonSeriesId) -> LessonSeries | None: ...

    @abstractmethod
    async def get_for_update(self, tutor_id: UserId, series_id: LessonSeriesId) -> LessonSeries: ...

    @abstractmethod
    async def get_for_tutor(
        self, tutor_id: UserId, series_id: LessonSeriesId
    ) -> LessonSeriesSummary: ...

    @abstractmethod
    async def list_for_tutor(self, tutor_id: UserId) -> list[LessonSeriesSummary]: ...

    @abstractmethod
    async def list_upcoming_ids(self, tutor_id: UserId) -> list[LessonSeriesId]: ...


class LessonAbsenceRepository(Protocol):
    @abstractmethod
    async def save(self, absence: LessonAbsence) -> None: ...

    @abstractmethod
    async def delete(self, lesson_id: LessonId, tutor_student_id: TutorStudentId) -> None: ...

    @abstractmethod
    async def list_by_lesson(self, lesson_id: LessonId) -> list[LessonAbsence]: ...

    @abstractmethod
    async def list_for_students(
        self, lesson_ids: Sequence[LessonId], tutor_student_ids: Sequence[TutorStudentId]
    ) -> list[LessonAbsence]: ...

    @abstractmethod
    async def list_uncharged_for_tutor(self, tutor_id: UserId) -> list[LessonAbsence]: ...


class CalendarSyncRepository(Protocol):
    @abstractmethod
    async def get_calendar(self, tutor_id: UserId) -> str | None: ...

    @abstractmethod
    async def get_active_calendar(self, tutor_id: UserId) -> str | None: ...

    @abstractmethod
    async def activate(self, tutor_id: UserId, calendar_id: str) -> None: ...

    @abstractmethod
    async def pause(self, tutor_id: UserId) -> None: ...

    @abstractmethod
    async def delete_calendar(self, tutor_id: UserId, calendar_id: str) -> None: ...


class CalendarEventRepository(Protocol):
    @abstractmethod
    async def get_calendar(self, owner_id: UUID) -> str | None: ...

    @abstractmethod
    async def save(self, owner_id: UUID, calendar_id: str) -> None: ...

    @abstractmethod
    async def delete(self, owner_id: UUID) -> None: ...
