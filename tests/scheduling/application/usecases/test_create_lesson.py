from datetime import UTC, datetime
from decimal import Decimal
from unittest.mock import AsyncMock

import pytest

from lumen.core.errors import ResourceNotFoundError
from lumen.identity.domain.entities import TutorProfile
from lumen.scheduling.application.dto import CreateLessonCommand
from lumen.scheduling.application.usecases import CreateLessonUseCase
from lumen.scheduling.domain.entities import LessonStatus, MeetingPlatform
from lumen.shared.domain.value_objects import Money

SCHEDULED_START = datetime(2026, 9, 1, 17, 0, tzinfo=UTC)
PRICE = Money(amount=Decimal("150.00"), currency="PLN")
WORKSPACE_PRICE = Money(amount=Decimal("90.00"), currency="PLN")
DEFAULT_PRICE = Money(amount=Decimal("120.00"), currency="PLN")


@pytest.fixture
def get_profile(tutor_id) -> AsyncMock:
    return AsyncMock(return_value=TutorProfile(user_id=tutor_id))


@pytest.fixture
def use_case(uow, lesson_repo, calendar_queue, get_workspace, get_profile) -> CreateLessonUseCase:
    return CreateLessonUseCase(uow, lesson_repo, calendar_queue, get_workspace, get_profile)


@pytest.fixture
def command() -> CreateLessonCommand:
    return CreateLessonCommand(scheduled_start=SCHEDULED_START, duration_minutes=60)


class TestCreateLesson:
    async def test_stores_a_scheduled_lesson(self, use_case, lesson_repo, uow, tutor_id, command):
        created = await use_case(tutor_id, command)

        assert created.tutor_id == tutor_id
        assert created.scheduled_start == SCHEDULED_START
        assert created.duration_minutes == 60
        assert created.status is LessonStatus.SCHEDULED
        lesson_repo.create.assert_awaited_once_with(created)
        uow.commit.assert_awaited_once()

    async def test_queues_the_lesson_for_the_calendar(
        self, use_case, calendar_queue, tutor_id, command
    ):
        created = await use_case(tutor_id, command)

        calendar_queue.enqueue.assert_awaited_once_with(tutor_id, created.id)

    async def test_leaves_a_standalone_lesson_unattached(self, use_case, tutor_id, command):
        created = await use_case(tutor_id, command)

        assert created.workspace_id is None
        assert created.price is None

    async def test_attaches_the_lesson_to_the_workspace(
        self, use_case, tutor_id, workspace, command
    ):
        created = await use_case(
            tutor_id, command.model_copy(update={"workspace_id": workspace.id})
        )

        assert created.workspace_id == workspace.id

    async def test_keeps_the_optional_fields(self, use_case, tutor_id, command):
        created = await use_case(
            tutor_id,
            command.model_copy(
                update={
                    "title": "Past simple",
                    "description": "Bring the workbook",
                    "meeting_url": "https://meet.lumen.io/abc",
                    "price": PRICE,
                }
            ),
        )

        assert created.title == "Past simple"
        assert created.description == "Bring the workbook"
        assert created.meeting_url == "https://meet.lumen.io/abc"
        assert created.price == PRICE

    async def test_falls_back_to_the_workspace_price(
        self, use_case, tutor_id, workspace, workspace_repo, command
    ):
        workspace_repo.get_by_id.return_value = workspace.model_copy(
            update={"lesson_price": WORKSPACE_PRICE}
        )

        created = await use_case(
            tutor_id, command.model_copy(update={"workspace_id": workspace.id})
        )

        assert created.price == WORKSPACE_PRICE

    async def test_prefers_an_explicit_price_over_the_workspace_one(
        self, use_case, tutor_id, workspace, workspace_repo, command
    ):
        workspace_repo.get_by_id.return_value = workspace.model_copy(
            update={"lesson_price": WORKSPACE_PRICE}
        )

        created = await use_case(
            tutor_id, command.model_copy(update={"workspace_id": workspace.id, "price": PRICE})
        )

        assert created.price == PRICE

    async def test_falls_back_to_the_default_price(
        self, use_case, get_profile, tutor_id, workspace, command
    ):
        get_profile.return_value = TutorProfile(
            user_id=tutor_id, default_lesson_price=DEFAULT_PRICE
        )

        created = await use_case(
            tutor_id, command.model_copy(update={"workspace_id": workspace.id})
        )

        assert created.price == DEFAULT_PRICE
        get_profile.assert_awaited_once_with(tutor_id)

    async def test_prefers_the_workspace_price_over_the_default(
        self, use_case, get_profile, workspace_repo, workspace, tutor_id, command
    ):
        workspace_repo.get_by_id.return_value = workspace.model_copy(
            update={"lesson_price": WORKSPACE_PRICE}
        )

        created = await use_case(
            tutor_id, command.model_copy(update={"workspace_id": workspace.id})
        )

        assert created.price == WORKSPACE_PRICE
        get_profile.assert_not_awaited()

    async def test_leaves_the_price_empty_without_a_profile(
        self, use_case, get_profile, tutor_id, command
    ):
        get_profile.return_value = None

        assert (await use_case(tutor_id, command)).price is None

    async def test_rejects_a_workspace_of_another_tutor(
        self, use_case, lesson_repo, other_tutor_id, workspace, command
    ):
        with pytest.raises(ResourceNotFoundError):
            await use_case(
                other_tutor_id, command.model_copy(update={"workspace_id": workspace.id})
            )

        lesson_repo.create.assert_not_awaited()

    async def test_rejects_an_unknown_workspace(
        self, use_case, lesson_repo, workspace_repo, tutor_id, workspace, command
    ):
        workspace_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, command.model_copy(update={"workspace_id": workspace.id}))

        lesson_repo.create.assert_not_awaited()

    @pytest.mark.parametrize("duration", [0, -30])
    def test_rejects_a_non_positive_duration(self, duration):
        with pytest.raises(ValueError, match="duration_minutes"):
            CreateLessonCommand(scheduled_start=SCHEDULED_START, duration_minutes=duration)

    def test_rejects_a_naive_scheduled_start(self):
        with pytest.raises(ValueError, match="scheduled_start"):
            CreateLessonCommand(
                scheduled_start=SCHEDULED_START.replace(tzinfo=None), duration_minutes=60
            )

    @pytest.mark.parametrize("title", ["", "   ", "x" * 256])
    def test_rejects_an_unusable_title(self, title):
        with pytest.raises(ValueError, match="title"):
            CreateLessonCommand(scheduled_start=SCHEDULED_START, duration_minutes=60, title=title)


MEET = "https://meet.google.com/abc-mnop-xyz"
ZOOM = "https://us05web.zoom.us/j/85746065432?pwd=abc"


class TestMeetingLink:
    async def test_leaves_a_lesson_without_a_link_unlinked(self, use_case, tutor_id, command):
        created = await use_case(tutor_id, command)

        assert created.meeting_url is None
        assert created.meeting_platform is None
        assert created.meeting_id is None

    @pytest.mark.parametrize("blank", ["", "   "])
    async def test_treats_a_blank_link_as_missing(self, use_case, tutor_id, blank):
        created = await use_case(
            tutor_id,
            CreateLessonCommand(
                scheduled_start=SCHEDULED_START, duration_minutes=60, meeting_url=blank
            ),
        )

        assert created.meeting_url is None

    @pytest.mark.parametrize(
        ("meeting_url", "platform", "meeting_id"),
        [
            (MEET, MeetingPlatform.GOOGLE_MEET, "spaces/jQCFfuBOdN5z"),
            (ZOOM, MeetingPlatform.ZOOM, "85746065432"),
        ],
        ids=["google-meet", "zoom"],
    )
    async def test_stores_the_meeting_of_a_generated_link(
        self, use_case, lesson_repo, tutor_id, command, meeting_url, platform, meeting_id
    ):
        created = await use_case(
            tutor_id,
            command.model_copy(
                update={
                    "meeting_url": meeting_url,
                    "meeting_platform": platform,
                    "meeting_id": meeting_id,
                }
            ),
        )

        assert created.meeting_url == meeting_url
        assert created.meeting_platform is platform
        assert created.meeting_id == meeting_id
        lesson_repo.create.assert_awaited_once_with(created)

    async def test_ignores_a_meeting_without_a_link(self, use_case, tutor_id, command):
        created = await use_case(
            tutor_id,
            command.model_copy(
                update={"meeting_platform": MeetingPlatform.ZOOM, "meeting_id": "85746065432"}
            ),
        )

        assert created.meeting_platform is None
        assert created.meeting_id is None
