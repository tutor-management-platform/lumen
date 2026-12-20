from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest

from lumen.scheduling.domain.entities import LessonStatus, MeetingPlatform
from lumen.shared.domain.ids import WorkspaceId
from lumen.shared.domain.value_objects import Money

PAST = datetime(2020, 1, 1, tzinfo=UTC)

MOVED_START = datetime(2026, 9, 2, 9, 0, tzinfo=UTC)
LESSON_END = datetime(2026, 9, 1, 18, 0, tzinfo=UTC)
BEFORE_START = datetime(2026, 9, 1, 16, 0, tzinfo=UTC)
PRICE = Money(amount=Decimal("150.00"), currency="PLN")


@pytest.fixture
def unchanged(lesson) -> dict:
    return {
        "workspace_id": lesson.workspace_id,
        "title": lesson.title,
        "description": lesson.description,
        "meeting_url": lesson.meeting_url,
        "scheduled_start": lesson.scheduled_start,
        "duration_minutes": lesson.duration_minutes,
        "price": lesson.price,
    }


class TestUpdate:
    def test_writes_every_field(self, lesson, unchanged):
        workspace_id = WorkspaceId(uuid4())

        lesson.update(
            **(
                unchanged
                | {
                    "workspace_id": workspace_id,
                    "title": "Past simple",
                    "description": "Bring the workbook",
                    "meeting_url": "https://meet.lumen.io/abc",
                    "scheduled_start": MOVED_START,
                    "duration_minutes": 90,
                    "price": PRICE,
                }
            )
        )

        assert lesson.workspace_id == workspace_id
        assert lesson.title == "Past simple"
        assert lesson.description == "Bring the workbook"
        assert lesson.meeting_url == "https://meet.lumen.io/abc"
        assert lesson.scheduled_start == MOVED_START
        assert lesson.duration_minutes == 90
        assert lesson.price == PRICE

    def test_bumps_the_update_timestamp(self, lesson, unchanged):
        before = lesson.updated_at = PAST

        lesson.update(**(unchanged | {"title": "Past simple"}))

        assert lesson.updated_at > before

    def test_leaves_the_status_alone(self, lesson, unchanged):
        lesson.update(**(unchanged | {"title": "Past simple"}))

        assert lesson.status is LessonStatus.SCHEDULED


class TestUpdateWithAGeneratedMeeting:
    @pytest.fixture
    def lesson(self, make_lesson):
        return make_lesson(
            meeting_url="https://meet.google.com/abc-mnop-xyz",
            meeting_platform=MeetingPlatform.GOOGLE_MEET,
            meeting_id="spaces/jQCFfuBOdN5z",
        )

    @pytest.mark.parametrize("meeting_url", ["https://meet.lumen.io/abc", None])
    def test_forgets_the_meeting_once_the_link_changes(self, lesson, unchanged, meeting_url):
        lesson.update(**(unchanged | {"meeting_url": meeting_url}))

        assert lesson.meeting_platform is None
        assert lesson.meeting_id is None

    def test_keeps_the_meeting_while_the_link_stays(self, lesson, unchanged):
        lesson.update(**(unchanged | {"title": "Past simple"}))

        assert lesson.meeting_platform is MeetingPlatform.GOOGLE_MEET
        assert lesson.meeting_id == "spaces/jQCFfuBOdN5z"

    def test_remembers_the_meeting_of_a_new_generated_link(self, lesson, unchanged):
        lesson.update(
            **(unchanged | {"meeting_url": "https://us05web.zoom.us/j/85746065432?pwd=abc"}),
            meeting_platform=MeetingPlatform.ZOOM,
            meeting_id="85746065432",
        )

        assert lesson.meeting_platform is MeetingPlatform.ZOOM
        assert lesson.meeting_id == "85746065432"

    def test_ignores_a_meeting_while_the_link_stays(self, lesson, unchanged):
        lesson.update(**unchanged, meeting_platform=MeetingPlatform.ZOOM, meeting_id="85746065432")

        assert lesson.meeting_platform is MeetingPlatform.GOOGLE_MEET
        assert lesson.meeting_id == "spaces/jQCFfuBOdN5z"

    def test_ignores_a_meeting_without_a_link(self, lesson, unchanged):
        lesson.update(
            **(unchanged | {"meeting_url": None}),
            meeting_platform=MeetingPlatform.ZOOM,
            meeting_id="85746065432",
        )

        assert lesson.meeting_platform is None
        assert lesson.meeting_id is None


class TestAssignment:
    @pytest.mark.parametrize(
        ("field", "value"),
        [
            ("title", ""),
            ("title", "   "),
            ("title", "x" * 256),
            ("duration_minutes", 0),
            ("duration_minutes", -30),
            ("scheduled_start", MOVED_START.replace(tzinfo=None)),
        ],
        ids=[
            "title-empty",
            "title-blank",
            "title-too-long",
            "duration-zero",
            "duration-negative",
            "start-naive",
        ],
    )
    def test_rejects_an_invalid_field(self, lesson, field, value):
        with pytest.raises(ValueError, match=field):
            setattr(lesson, field, value)


class TestScheduledEnd:
    def test_adds_the_duration_to_the_start(self, lesson):
        assert lesson.scheduled_end == LESSON_END


class TestStatusAt:
    def test_stays_scheduled_until_the_lesson_ends(self, lesson):
        assert lesson.status_at(LESSON_END - timedelta(seconds=1)) is LessonStatus.SCHEDULED

    @pytest.mark.parametrize("now", [LESSON_END, LESSON_END + timedelta(days=30)])
    def test_reports_a_finished_lesson_as_completed(self, lesson, now):
        assert lesson.status_at(now) is LessonStatus.COMPLETED

    def test_keeps_a_lesson_completed_by_hand_before_it_starts(self, lesson):
        lesson.change_status(LessonStatus.COMPLETED)

        assert lesson.status_at(BEFORE_START) is LessonStatus.COMPLETED

    def test_keeps_a_cancelled_lesson_cancelled_after_its_end(self, lesson):
        lesson.change_status(LessonStatus.CANCELLED, chargeable=True)

        assert lesson.status_at(LESSON_END + timedelta(days=1)) is LessonStatus.CANCELLED


class TestIsChargeableAt:
    def test_charges_nothing_before_the_lesson_ends(self, lesson):
        assert lesson.is_chargeable_at(BEFORE_START) is False

    def test_charges_a_finished_lesson(self, lesson):
        assert lesson.is_chargeable_at(LESSON_END) is True

    def test_charges_a_lesson_completed_by_hand_at_once(self, lesson):
        lesson.change_status(LessonStatus.COMPLETED)

        assert lesson.is_chargeable_at(BEFORE_START) is True

    @pytest.mark.parametrize("chargeable", [True, False])
    def test_charges_a_cancelled_lesson_as_the_tutor_chose(self, lesson, chargeable):
        lesson.change_status(LessonStatus.CANCELLED, chargeable=chargeable)

        assert lesson.is_chargeable_at(LESSON_END) is chargeable


class TestChangeStatus:
    def test_cancels_with_the_charge_given(self, lesson):
        lesson.change_status(LessonStatus.CANCELLED, chargeable=True)

        assert lesson.status is LessonStatus.CANCELLED
        assert lesson.chargeable is True

    def test_cancels_free_of_charge_by_default(self, lesson):
        lesson.change_status(LessonStatus.CANCELLED)

        assert lesson.chargeable is False

    @pytest.mark.parametrize("status", [LessonStatus.SCHEDULED, LessonStatus.COMPLETED])
    def test_drops_the_cancellation_charge_outside_a_cancellation(self, lesson, status):
        lesson.change_status(LessonStatus.CANCELLED, chargeable=True)

        lesson.change_status(status, chargeable=True)

        assert lesson.status is status
        assert lesson.chargeable is False

    def test_bumps_the_update_timestamp(self, lesson):
        before = lesson.updated_at = PAST

        lesson.change_status(LessonStatus.COMPLETED)

        assert lesson.updated_at > before
