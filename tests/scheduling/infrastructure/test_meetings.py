from unittest.mock import AsyncMock

import pytest

from lumen.core.google import GoogleClient
from lumen.core.zoom import ZoomClient
from lumen.scheduling.infrastructure.meetings import GoogleMeetProvider, ZoomMeetingProvider
from lumen.shared.errors import ExternalServiceError

GOOGLE_ACCESS_TOKEN = "ya29.access"
ZOOM_ACCESS_TOKEN = "zoom-access"
MEET = "https://meet.google.com/abc-mnop-xyz"
JOIN_URL = "https://us05web.zoom.us/j/85746065432?pwd=abc"


class TestGoogleMeetProvider:
    @pytest.fixture
    def google(self) -> AsyncMock:
        client = AsyncMock(spec=GoogleClient)
        client.create_meet_space.return_value = {
            "name": "spaces/jQCFfuBOdN5z",
            "meetingUri": MEET,
            "meetingCode": "abc-mnop-xyz",
        }
        return client

    @pytest.fixture
    def provider(self, google) -> GoogleMeetProvider:
        return GoogleMeetProvider(google)

    class TestCreateMeeting:
        # GIVEN Google answering with a new Meet space
        # WHEN a meeting is created with the token of the tutor
        # THEN the name of the space and its link are returned
        async def test_returns_the_space_created_with_the_tutor_token(self, provider, google):
            meeting = await provider.create_meeting(GOOGLE_ACCESS_TOKEN)

            assert meeting.meeting_id == "spaces/jQCFfuBOdN5z"
            assert meeting.url == MEET
            google.create_meet_space.assert_awaited_once_with(GOOGLE_ACCESS_TOKEN)

    class TestFailures:
        # GIVEN Google answering with a space without a link or a name
        # WHEN a meeting is created
        # THEN an error says that there is no link
        @pytest.mark.parametrize(
            "space",
            [
                {"name": "spaces/jQCFfuBOdN5z"},
                {"name": "spaces/jQCFfuBOdN5z", "meetingUri": None},
                {"meetingUri": MEET},
            ],
            ids=["no-link", "null-link", "no-name"],
        )
        async def test_reports_a_space_without_a_link(self, provider, google, space):
            google.create_meet_space.return_value = space

            with pytest.raises(ExternalServiceError, match="no meeting link"):
                await provider.create_meeting(GOOGLE_ACCESS_TOKEN)


class TestZoomMeetingProvider:
    @pytest.fixture
    def zoom(self) -> AsyncMock:
        client = AsyncMock(spec=ZoomClient)
        client.create_meeting.return_value = {
            "id": 85746065432,
            "join_url": JOIN_URL,
            "start_url": "https://us05web.zoom.us/s/85746065432?zak=host-only",
            "type": 3,
        }
        return client

    @pytest.fixture
    def provider(self, zoom) -> ZoomMeetingProvider:
        return ZoomMeetingProvider(zoom)

    class TestCreateMeeting:
        # GIVEN Zoom answering with a new meeting
        # WHEN a meeting is created with the token of the tutor
        # THEN the id and the link for guests are returned
        async def test_returns_the_meeting_created_with_the_tutor_token(self, provider, zoom):
            meeting = await provider.create_meeting(ZOOM_ACCESS_TOKEN)

            assert meeting.meeting_id == "85746065432"
            assert meeting.url == JOIN_URL
            zoom.create_meeting.assert_awaited_once_with(ZOOM_ACCESS_TOKEN)

    class TestFailures:
        # GIVEN Zoom answering with a meeting without a link or an id
        # WHEN a meeting is created
        # THEN an error says that there is no link
        @pytest.mark.parametrize(
            "meeting",
            [{"id": 85746065432}, {"id": 85746065432, "join_url": None}, {"join_url": JOIN_URL}],
            ids=["no-link", "null-link", "no-id"],
        )
        async def test_reports_a_meeting_without_a_link(self, provider, zoom, meeting):
            zoom.create_meeting.return_value = meeting

            with pytest.raises(ExternalServiceError, match="no meeting link"):
                await provider.create_meeting(ZOOM_ACCESS_TOKEN)
