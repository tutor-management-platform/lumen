from lumen.core.schemas.base import BaseSchema


class MeetingResponse(BaseSchema):
    meeting_url: str
    google_meet_space: str
