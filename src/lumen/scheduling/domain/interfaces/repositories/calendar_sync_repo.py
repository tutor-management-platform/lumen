from abc import abstractmethod
from typing import Protocol

from lumen.shared.domain.ids import LessonId, UserId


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
