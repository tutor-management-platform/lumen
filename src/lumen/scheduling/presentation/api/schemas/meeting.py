from lumen.core.schemas.base import BaseSchema
from lumen.scheduling.domain.entities import MeetingPlatform


class CreateMeetingRequest(BaseSchema):
    platform: MeetingPlatform


class MeetingResponse(BaseSchema):
    meeting_url: str
    meeting_platform: MeetingPlatform
    meeting_id: str
