from pydantic import AwareDatetime, BaseModel

from lumen.core.errors import ExternalServiceError


class CalendarEvent(BaseModel):
    id: str
    summary: str
    description: str | None
    location: str | None
    start: AwareDatetime
    end: AwareDatetime


class CalendarNotFoundError(ExternalServiceError):
    pass
