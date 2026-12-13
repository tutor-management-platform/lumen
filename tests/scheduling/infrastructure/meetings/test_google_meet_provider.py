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
    async def test_creates_a_space_as_the_tutor(self, provider, google):
        await provider.create_meeting(ACCESS_TOKEN)

        google.create_meet_space.assert_awaited_once_with(ACCESS_TOKEN)

    async def test_asks_for_a_new_space_every_time(self, provider, google):
        await provider.create_meeting(ACCESS_TOKEN)
        await provider.create_meeting(ACCESS_TOKEN)

        assert google.create_meet_space.await_count == 2

    async def test_returns_the_space_and_its_link(self, provider):
        meeting = await provider.create_meeting(ACCESS_TOKEN)

        assert meeting.meeting_id == "spaces/jQCFfuBOdN5z"
        assert meeting.url == MEET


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

    async def test_lets_a_google_failure_through(self, provider, google):
        google.create_meet_space.side_effect = ExternalServiceError("Google answered 403")

        with pytest.raises(ExternalServiceError, match="Google answered 403"):
            await provider.create_meeting(ACCESS_TOKEN)
