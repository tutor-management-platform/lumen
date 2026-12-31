from lumen.core.google import GoogleClient
from lumen.core.zoom import ZoomClient
from lumen.scheduling.application.ports import MeetingProvider
from lumen.shared.errors import ExternalServiceError


class GoogleMeetProvider(MeetingProvider):
    def __init__(self, google: GoogleClient) -> None:
        self.google = google

    async def create_meeting(self, access_token: str) -> str:
        space = await self.google.create_meet_space(access_token)
        link: str | None = space.get("meetingUri")
        if not link:
            raise ExternalServiceError("Google Meet returned no meeting link")
        return link


class ZoomMeetingProvider(MeetingProvider):
    def __init__(self, zoom: ZoomClient) -> None:
        self.zoom = zoom

    async def create_meeting(self, access_token: str) -> str:
        meeting = await self.zoom.create_meeting(access_token)
        link: str | None = meeting.get("join_url")
        if not link:
            raise ExternalServiceError("Zoom returned no meeting link")
        return link
