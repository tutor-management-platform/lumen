from lumen.core.errors import ExternalServiceError
from lumen.core.zoom import ZoomClient
from lumen.scheduling.application.meeting import Meeting, MeetingProvider


class ZoomMeetingProvider(MeetingProvider):
    def __init__(self, zoom: ZoomClient) -> None:
        self.zoom = zoom

    async def create_meeting(self, access_token: str) -> Meeting:
        meeting = await self.zoom.create_meeting(access_token)
        try:
            return Meeting(meeting_id=str(meeting["id"]), url=meeting["join_url"])
        except (KeyError, ValueError) as error:
            raise ExternalServiceError("Zoom returned no meeting link") from error
