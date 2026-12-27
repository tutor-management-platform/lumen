from typing import Any

from lumen.core.google import GoogleClient
from lumen.scheduling.application.ports import (
    CalendarEvent,
    CalendarNotFoundError,
    CalendarProvider,
)
from lumen.shared.errors import ExternalServiceError

GONE = (404, 410)


class GoogleCalendarProvider(CalendarProvider):
    def __init__(self, google: GoogleClient) -> None:
        self.google = google

    async def create_calendar(self, access_token: str, name: str, time_zone: str) -> str:
        calendar = await self.google.insert_calendar(access_token, name, time_zone)
        try:
            return str(calendar["id"])
        except KeyError as error:
            raise ExternalServiceError("Google Calendar returned no calendar id") from error

    async def insert_event(self, access_token: str, calendar_id: str, event: CalendarEvent) -> None:
        try:
            await self.google.insert_event(
                access_token, calendar_id, {"id": event.id, **_fields(event)}
            )
        except ExternalServiceError as error:
            if error.status_code == 404:
                raise CalendarNotFoundError(str(error), 404) from error
            if error.status_code != 409:
                raise
            await self._patch(
                access_token, calendar_id, event.id, _fields(event) | {"status": "confirmed"}
            )

    async def update_event(self, access_token: str, calendar_id: str, event: CalendarEvent) -> None:
        await self._patch(access_token, calendar_id, event.id, _fields(event))

    async def delete_event(self, access_token: str, calendar_id: str, event_id: str) -> None:
        try:
            await self.google.delete_event(access_token, calendar_id, event_id)
        except ExternalServiceError as error:
            if error.status_code not in GONE:
                raise

    async def _patch(
        self, access_token: str, calendar_id: str, event_id: str, fields: dict[str, Any]
    ) -> None:
        try:
            await self.google.patch_event(access_token, calendar_id, event_id, fields)
        except ExternalServiceError as error:
            if error.status_code not in GONE:
                raise
            if error.status_code == 404 and not await self._has_calendar(access_token, calendar_id):
                raise CalendarNotFoundError(str(error), 404) from error

    async def _has_calendar(self, access_token: str, calendar_id: str) -> bool:
        try:
            await self.google.get_calendar(access_token, calendar_id)
        except ExternalServiceError as error:
            if error.status_code != 404:
                raise
            return False
        return True


def _fields(event: CalendarEvent) -> dict[str, Any]:
    fields: dict[str, Any] = {
        "summary": event.summary,
        "description": event.description,
        "location": event.location,
        "start": {"dateTime": event.start.isoformat()},
        "end": {"dateTime": event.end.isoformat()},
    }
    if event.time_zone is not None:
        fields["start"]["timeZone"] = event.time_zone
        fields["end"]["timeZone"] = event.time_zone
    if event.recurrence is not None:
        fields["recurrence"] = event.recurrence
    return fields
