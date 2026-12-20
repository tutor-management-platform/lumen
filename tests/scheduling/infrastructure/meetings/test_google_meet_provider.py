from unittest.mock import AsyncMock

import pytest

from lumen.core.errors import ExternalServiceError
from lumen.core.google import GoogleClient
from lumen.scheduling.infrastructure.meetings import GoogleMeetProvider

ACCESS_TOKEN = "ya29.access"
MEET = "https://meet.google.com/abc-mnop-xyz"


@pytest.fixture
def google() -> AsyncMock:
    client = AsyncMock(spec=GoogleClient)
    client.create_meet_space.return_value = {
        "name": "spaces/jQCFfuBOdN5z",
        "meetingUri": MEET,
        "meetingCode": "abc-mnop-xyz",
    }
    return client


@pytest.fixture
def provider(google) -> GoogleMeetProvider:
    return GoogleMeetProvider(google)


class TestCreateMeeting:
    async def test_returns_the_space_created_with_the_tutor_token(self, provider, google):
        meeting = await provider.create_meeting(ACCESS_TOKEN)

        assert meeting.meeting_id == "spaces/jQCFfuBOdN5z"
        assert meeting.url == MEET
        google.create_meet_space.assert_awaited_once_with(ACCESS_TOKEN)


class TestFailures:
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
            await provider.create_meeting(ACCESS_TOKEN)
