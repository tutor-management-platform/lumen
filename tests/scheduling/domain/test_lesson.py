from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest

from lumen.scheduling.domain.lesson import LessonStatus
from lumen.shared.domain.ids import LessonSeriesId, WorkspaceId
from lumen.shared.domain.value_objects import Money

PAST = datetime(2020, 1, 1, tzinfo=UTC)
AHEAD = datetime(2099, 1, 1, tzinfo=UTC)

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
    # GIVEN a lesson with only a start and a duration
    # WHEN every field is updated
    # THEN the lesson has the new values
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

    # GIVEN a lesson that was changed long ago
    # WHEN it is updated
    # THEN it has a new time of the last change
    def test_bumps_the_update_timestamp(self, lesson, unchanged):
        before = lesson.updated_at = PAST

        lesson.update(**(unchanged | {"title": "Past simple"}))

        assert lesson.updated_at > before

    # GIVEN a scheduled lesson
    # WHEN its title is updated
    # THEN the lesson stays scheduled
    def test_leaves_the_status_alone(self, lesson, unchanged):
        lesson.update(**(unchanged | {"title": "Past simple"}))

        assert lesson.status is LessonStatus.SCHEDULED


class TestAssignment:
    # GIVEN a lesson
    # WHEN a field gets a bad title, a duration out of 1 to 1380 or a start without a time zone
    # THEN the value is refused
    @pytest.mark.parametrize(
        ("field", "value"),
        [
            ("title", ""),
            ("title", "   "),
            ("title", "x" * 256),
            ("duration_minutes", 0),
            ("duration_minutes", -30),
            ("duration_minutes", 1381),
            ("scheduled_start", MOVED_START.replace(tzinfo=None)),
        ],
        ids=[
            "title-empty",
            "title-blank",
            "title-too-long",
            "duration-zero",
            "duration-negative",
            "duration-over-23-hours",
            "start-naive",
        ],
    )
    def test_rejects_an_invalid_field(self, lesson, field, value):
        with pytest.raises(ValueError, match=field):
            setattr(lesson, field, value)

    # GIVEN a lesson with a link
    # WHEN the link becomes empty or blank
    # THEN the lesson has no link
    @pytest.mark.parametrize("blank", ["", "   "])
    def test_treats_a_blank_link_as_missing(self, make_lesson, blank):
        lesson = make_lesson(meeting_url="https://meet.lumen.io/abc")

        lesson.meeting_url = blank

        assert lesson.meeting_url is None


class TestScheduledEnd:
    # GIVEN a lesson that starts at 17:00 and lasts 60 minutes
    # WHEN its end is read
    # THEN it is 18:00
    def test_adds_the_duration_to_the_start(self, lesson):
        assert lesson.scheduled_end == LESSON_END


class TestFollowsSeries:
    # GIVEN a lesson without a series, a regular lesson of a series and an exception of it
    # WHEN each is asked whether it follows a series
    # THEN only the regular lesson does
    @pytest.mark.parametrize(
        ("series_id", "is_series_exception", "follows"),
        [
            (None, False, False),
            (LessonSeriesId(uuid4()), False, True),
            (LessonSeriesId(uuid4()), True, False),
        ],
        ids=["standalone", "regular", "exception"],
    )
    def test_follows_only_as_a_regular_lesson(
        self, make_lesson, series_id, is_series_exception, follows
    ):
        lesson = make_lesson(series_id=series_id, is_series_exception=is_series_exception)

        assert lesson.follows_series is follows


class TestHasStarted:
    # GIVEN a lesson at 17:00 UTC
    # WHEN it is one microsecond before the start, or exactly the start
    # THEN the lesson has started only at the start
    def test_starts_exactly_at_the_scheduled_start(self, lesson):
        start = lesson.scheduled_start

        assert lesson.has_started(start - timedelta(microseconds=1)) is False
        assert lesson.has_started(start) is True


class TestStatusAt:
    # GIVEN a scheduled lesson
    # WHEN its status is read one second before its end
    # THEN it is still scheduled
    def test_stays_scheduled_until_the_lesson_ends(self, lesson):
        assert lesson.status_at(LESSON_END - timedelta(seconds=1)) is LessonStatus.SCHEDULED

    # GIVEN a scheduled lesson
    # WHEN its status is read at its end or later
    # THEN it is completed
    @pytest.mark.parametrize("now", [LESSON_END, LESSON_END + timedelta(days=30)])
    def test_reports_a_finished_lesson_as_completed(self, lesson, now):
        assert lesson.status_at(now) is LessonStatus.COMPLETED

    # GIVEN a lesson that the tutor completed by hand
    # WHEN its status is read before its start
    # THEN it is completed
    def test_keeps_a_lesson_completed_by_hand_before_it_starts(self, lesson):
        lesson.change_status(LessonStatus.COMPLETED)

        assert lesson.status_at(BEFORE_START) is LessonStatus.COMPLETED

    # GIVEN a cancelled lesson
    # WHEN its status is read after its end
    # THEN it is still cancelled
    def test_keeps_a_cancelled_lesson_cancelled_after_its_end(self, lesson):
        lesson.change_status(LessonStatus.CANCELLED, chargeable=True)

        assert lesson.status_at(LESSON_END + timedelta(days=1)) is LessonStatus.CANCELLED


class TestIsChargeableAt:
    # GIVEN a scheduled lesson
    # WHEN it is checked for a charge before its start
    # THEN it is not charged
    def test_charges_nothing_before_the_lesson_ends(self, lesson):
        assert lesson.is_chargeable_at(BEFORE_START) is False

    # GIVEN a scheduled lesson
    # WHEN it is checked for a charge at its end
    # THEN it is charged
    def test_charges_a_finished_lesson(self, lesson):
        assert lesson.is_chargeable_at(LESSON_END) is True

    # GIVEN a lesson that the tutor completed by hand
    # WHEN it is checked for a charge before its start
    # THEN it is charged
    def test_charges_a_lesson_completed_by_hand_at_once(self, lesson):
        lesson.change_status(LessonStatus.COMPLETED)

        assert lesson.is_chargeable_at(BEFORE_START) is True

    # GIVEN a lesson cancelled with or without a charge
    # WHEN it is checked for a charge
    # THEN the answer is what the tutor chose
    @pytest.mark.parametrize("chargeable", [True, False])
    def test_charges_a_cancelled_lesson_as_the_tutor_chose(self, lesson, chargeable):
        lesson.change_status(LessonStatus.CANCELLED, chargeable=chargeable)

        assert lesson.is_chargeable_at(LESSON_END) is chargeable


class TestChangeStatus:
    # GIVEN a scheduled lesson
    # WHEN it is cancelled with a charge
    # THEN it is cancelled and chargeable
    def test_cancels_with_the_charge_given(self, lesson):
        lesson.change_status(LessonStatus.CANCELLED, chargeable=True)

        assert lesson.status is LessonStatus.CANCELLED
        assert lesson.chargeable is True

    # GIVEN a scheduled lesson
    # WHEN it is cancelled without saying anything about the charge
    # THEN it is not chargeable
    def test_cancels_free_of_charge_by_default(self, lesson):
        lesson.change_status(LessonStatus.CANCELLED)

        assert lesson.chargeable is False

    # GIVEN a lesson cancelled with a charge
    # WHEN it is scheduled again or completed
    # THEN the charge for the cancellation is dropped
    @pytest.mark.parametrize("status", [LessonStatus.SCHEDULED, LessonStatus.COMPLETED])
    def test_drops_the_cancellation_charge_outside_a_cancellation(self, lesson, status):
        lesson.change_status(LessonStatus.CANCELLED, chargeable=True)

        lesson.change_status(status, chargeable=True)

        assert lesson.status is status
        assert lesson.chargeable is False

    # GIVEN a lesson that was changed long ago
    # WHEN its status is changed
    # THEN it has a new time of the last change
    def test_bumps_the_update_timestamp(self, lesson):
        before = lesson.updated_at = PAST

        lesson.change_status(LessonStatus.COMPLETED)

        assert lesson.updated_at > before

    # GIVEN a lesson of a series that has started or is still ahead
    # WHEN its status is changed
    # THEN a cancelled lesson and one completed ahead of time become exceptions of the series
    @pytest.mark.parametrize(
        ("start", "status", "is_exception"),
        [
            (PAST, LessonStatus.CANCELLED, True),
            (PAST, LessonStatus.COMPLETED, False),
            (PAST, LessonStatus.SCHEDULED, False),
            (AHEAD, LessonStatus.CANCELLED, True),
            (AHEAD, LessonStatus.COMPLETED, True),
            (AHEAD, LessonStatus.SCHEDULED, False),
        ],
    )
    def test_makes_a_settled_lesson_an_exception(self, make_lesson, start, status, is_exception):
        lesson = make_lesson(series_id=LessonSeriesId(uuid4()), scheduled_start=start)

        lesson.change_status(status)

        assert lesson.is_series_exception is is_exception

    # GIVEN a lesson of a series that was cancelled or completed ahead of time
    # WHEN it is scheduled again
    # THEN it is still an exception
    @pytest.mark.parametrize("status", [LessonStatus.CANCELLED, LessonStatus.COMPLETED])
    def test_keeps_the_exception_when_a_lesson_is_scheduled_again(self, make_lesson, status):
        lesson = make_lesson(series_id=LessonSeriesId(uuid4()), scheduled_start=AHEAD)
        lesson.change_status(status)

        lesson.change_status(LessonStatus.SCHEDULED)

        assert lesson.is_series_exception is True


class TestMarkAsSeriesException:
    # GIVEN a lesson of a series
    # WHEN it is marked as an exception
    # THEN it is one and stays in the series
    def test_marks_a_lesson_of_a_series(self, make_lesson):
        series_id = LessonSeriesId(uuid4())
        lesson = make_lesson(series_id=series_id)

        lesson.mark_as_series_exception()

        assert lesson.is_series_exception is True
        assert lesson.series_id == series_id

    # GIVEN a lesson without a series
    # WHEN it is marked as an exception
    # THEN it is not one
    def test_ignores_a_lesson_without_a_series(self, lesson):
        lesson.mark_as_series_exception()

        assert lesson.is_series_exception is False
