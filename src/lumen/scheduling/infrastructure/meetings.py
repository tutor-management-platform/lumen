from lumen.core.google import GoogleClient
from lumen.core.zoom import ZoomClient
from lumen.scheduling.application.ports import Meeting, MeetingProvider
from lumen.shared.errors import ExternalServiceError


class GoogleMeetProvider(MeetingProvider):
    def __init__(self, google: GoogleClient) -> None:
        self.google = google

    async def create_meeting(self, access_token: str) -> Meeting:
        space = await self.google.create_meet_space(access_token)
        try:
            return Meeting(meeting_id=space["name"], url=space["meetingUri"])
        except (KeyError, ValueError) as error:
            raise ExternalServiceError("Google Meet returned no meeting link") from error


class ZoomMeetingProvider(MeetingProvider):
    def __init__(self, zoom: ZoomClient) -> None:
        self.zoom = zoom

    async def create_meeting(self, access_token: str) -> Meeting:
        meeting = await self.zoom.create_meeting(access_token)
        try:
            return Meeting(meeting_id=str(meeting["id"]), url=meeting["join_url"])
        except (KeyError, ValueError) as error:
            raise ExternalServiceError("Zoom returned no meeting link") from error
