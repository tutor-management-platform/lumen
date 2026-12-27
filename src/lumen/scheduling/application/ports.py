from abc import abstractmethod
from typing import Protocol

from pydantic import AwareDatetime, BaseModel

from lumen.shared.errors import ExternalServiceError


class CalendarEvent(BaseModel):
    id: str
    summary: str
    description: str | None
    location: str | None
    start: AwareDatetime
    end: AwareDatetime
    time_zone: str | None = None
    recurrence: list[str] | None = None


class CalendarNotFoundError(ExternalServiceError):
    pass


class CalendarProvider(Protocol):
    @abstractmethod
    async def create_calendar(self, access_token: str, name: str, time_zone: str) -> str: ...

    @abstractmethod
    async def insert_event(
        self, access_token: str, calendar_id: str, event: CalendarEvent
    ) -> None: ...

    @abstractmethod
    async def update_event(
        self, access_token: str, calendar_id: str, event: CalendarEvent
    ) -> None: ...

    @abstractmethod
    async def delete_event(self, access_token: str, calendar_id: str, event_id: str) -> None: ...


class Meeting(BaseModel):
    meeting_id: str
    url: str


class MeetingProvider(Protocol):
    @abstractmethod
    async def create_meeting(self, access_token: str) -> Meeting: ...
