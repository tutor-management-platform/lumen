from abc import abstractmethod
from typing import Protocol

from lumen.scheduling.application.calendar.common import CalendarEvent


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
