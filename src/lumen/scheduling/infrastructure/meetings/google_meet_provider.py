from lumen.core.errors import ExternalServiceError
from lumen.core.google import GoogleClient
from lumen.scheduling.application.meeting import Meeting, MeetingProvider


class GoogleMeetProvider(MeetingProvider):
    def __init__(self, google: GoogleClient) -> None:
        self.google = google

    async def create_meeting(self, access_token: str) -> Meeting:
        space = await self.google.create_meet_space(access_token)
        try:
            return Meeting(meeting_id=space["name"], url=space["meetingUri"])
        except (KeyError, ValueError) as error:
            raise ExternalServiceError("Google Meet returned no meeting link") from error
