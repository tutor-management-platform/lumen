import pytest

from lumen.core.errors import ExternalServiceError, InvalidStateError
from lumen.scheduling.application.meeting import Meeting
from lumen.scheduling.application.usecases import CreateMeetingUseCase
from lumen.scheduling.domain.entities import MeetingPlatform

GOOGLE_FAILURE = "Google answered 503 on POST https://meet.googleapis.com/v2/spaces: Backend Error"


@pytest.fixture
def use_case(uow, get_google_access_token, meeting_provider) -> CreateMeetingUseCase:
    return CreateMeetingUseCase(
        uow, get_google_access_token, meeting_provider, MeetingPlatform.GOOGLE_MEET
    )


@pytest.fixture
def connected(get_google_access_token):
    get_google_access_token.return_value = "ya29.access"
    return get_google_access_token


class TestCreateMeeting:
    async def test_creates_the_meeting_with_the_tutor_token_and_commits(
        self, use_case, connected, meeting_provider, uow, tutor_id
    ):
        meeting = await use_case(tutor_id)

        assert meeting == Meeting(
            meeting_id="spaces/jQCFfuBOdN5z", url="https://meet.google.com/abc-mnop-xyz"
        )
        connected.assert_awaited_once_with(tutor_id)
        meeting_provider.create_meeting.assert_awaited_once_with("ya29.access")
        uow.commit.assert_awaited_once()

    async def test_refuses_without_access(self, use_case, meeting_provider, uow, tutor_id):
        with pytest.raises(InvalidStateError, match="Google Meet is not connected"):
            await use_case(tutor_id)

        meeting_provider.create_meeting.assert_not_awaited()
        uow.commit.assert_awaited_once()

    async def test_hides_provider_details_when_the_provider_fails(
        self, use_case, connected, meeting_provider, uow, tutor_id
    ):
        meeting_provider.create_meeting.side_effect = ExternalServiceError(GOOGLE_FAILURE)

        with pytest.raises(ExternalServiceError) as raised:
            await use_case(tutor_id)

        assert str(raised.value) == "Google Meet could not create a link"
        uow.commit.assert_awaited_once()

    async def test_reports_a_failed_token_refresh(
        self, use_case, get_google_access_token, meeting_provider, tutor_id
    ):
        get_google_access_token.side_effect = ExternalServiceError(
            "Google answered 400 on POST https://oauth2.googleapis.com/token: Bad Request"
        )

        with pytest.raises(ExternalServiceError, match="Google Meet could not create a link"):
            await use_case(tutor_id)

        meeting_provider.create_meeting.assert_not_awaited()

    async def test_logs_the_failure_with_the_tutor_and_the_reason(
        self, use_case, connected, meeting_provider, tutor_id, caplog
    ):
        meeting_provider.create_meeting.side_effect = ExternalServiceError(GOOGLE_FAILURE)

        with pytest.raises(ExternalServiceError):
            await use_case(tutor_id)

        assert str(tutor_id) in caplog.text
        assert "Backend Error" in caplog.text


class TestPlatformName:
    @pytest.mark.parametrize(
        ("token", "failure", "message"),
        [
            (None, None, "Zoom is not connected"),
            (
                "zoom.access",
                ExternalServiceError("Zoom answered 429"),
                "Zoom could not create a link",
            ),
        ],
        ids=["not-connected", "fails"],
    )
    async def test_names_zoom_in_the_error(
        self, uow, get_google_access_token, meeting_provider, tutor_id, token, failure, message
    ):
        get_google_access_token.return_value = token
        meeting_provider.create_meeting.side_effect = failure
        use_case = CreateMeetingUseCase(
            uow, get_google_access_token, meeting_provider, MeetingPlatform.ZOOM
        )

        with pytest.raises((InvalidStateError, ExternalServiceError), match=message):
            await use_case(tutor_id)
