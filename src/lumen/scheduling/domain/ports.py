from abc import abstractmethod
from datetime import datetime
from typing import Protocol

from lumen.scheduling.domain.attendance import LessonAttendance
from lumen.scheduling.domain.lesson import Lesson, LessonStatus
from lumen.shared.domain.ids import LessonId, TutorStudentId, UserId, WorkspaceId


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
    async def list_billable(self, tutor_id: UserId, until: datetime) -> list[Lesson]: ...

    @abstractmethod
    async def list_upcoming_ids(self, tutor_id: UserId) -> list[LessonId]: ...


class LessonAttendanceRepository(Protocol):
    @abstractmethod
    async def save(self, attendance: LessonAttendance) -> None: ...

    @abstractmethod
    async def delete(self, lesson_id: LessonId, tutor_student_id: TutorStudentId) -> None: ...

    @abstractmethod
    async def list_by_lesson(self, lesson_id: LessonId) -> list[LessonAttendance]: ...

    @abstractmethod
    async def list_uncharged_for_tutor(self, tutor_id: UserId) -> list[LessonAttendance]: ...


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

    @abstractmethod
    async def get_event_calendar(self, lesson_id: LessonId) -> str | None: ...

    @abstractmethod
    async def save_event(self, lesson_id: LessonId, calendar_id: str) -> None: ...

    @abstractmethod
    async def delete_event(self, lesson_id: LessonId) -> None: ...
