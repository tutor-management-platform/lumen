from unittest.mock import AsyncMock

import pytest

from lumen.core.errors import ExternalServiceError
from lumen.core.zoom import ZoomClient
from lumen.scheduling.infrastructure.meetings import ZoomMeetingProvider

ACCESS_TOKEN = "zoom-access"
JOIN_URL = "https://us05web.zoom.us/j/85746065432?pwd=abc"


@pytest.fixture
def zoom() -> AsyncMock:
    client = AsyncMock(spec=ZoomClient)
    client.create_meeting.return_value = {
        "id": 85746065432,
        "join_url": JOIN_URL,
        "start_url": "https://us05web.zoom.us/s/85746065432?zak=host-only",
        "type": 3,
    }
    return client


@pytest.fixture
def provider(zoom) -> ZoomMeetingProvider:
    return ZoomMeetingProvider(zoom)


class TestCreateMeeting:
    async def test_creates_a_meeting_as_the_tutor(self, provider, zoom):
        await provider.create_meeting(ACCESS_TOKEN)

        zoom.create_meeting.assert_awaited_once_with(ACCESS_TOKEN)

    async def test_returns_the_join_link_and_the_meeting_id(self, provider):
        meeting = await provider.create_meeting(ACCESS_TOKEN)

        assert meeting.meeting_id == "85746065432"
        assert meeting.url == JOIN_URL


class TestFailures:
    @pytest.mark.parametrize(
        "meeting",
        [{"id": 85746065432}, {"id": 85746065432, "join_url": None}, {"join_url": JOIN_URL}],
        ids=["no-link", "null-link", "no-id"],
    )
    async def test_reports_a_meeting_without_a_link(self, provider, zoom, meeting):
        zoom.create_meeting.return_value = meeting

        with pytest.raises(ExternalServiceError, match="no meeting link"):
            await provider.create_meeting(ACCESS_TOKEN)

    async def test_lets_a_zoom_failure_through(self, provider, zoom):
        zoom.create_meeting.side_effect = ExternalServiceError("Zoom answered 429")

        with pytest.raises(ExternalServiceError, match="Zoom answered 429"):
            await provider.create_meeting(ACCESS_TOKEN)
