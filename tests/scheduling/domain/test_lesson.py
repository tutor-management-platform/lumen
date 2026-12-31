from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest

from lumen.scheduling.domain.absence import AttendanceStatus, LessonAbsence
from lumen.scheduling.domain.lesson import Lesson, LessonStatus, MeetingPlatform
from lumen.shared.domain.ids import LessonSeriesId, TutorStudentId, WorkspaceId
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


class TestUpdateWithAGeneratedMeeting:
    @pytest.fixture
    def lesson(self, make_lesson):
        return make_lesson(
            meeting_url="https://meet.google.com/abc-mnop-xyz",
            meeting_platform=MeetingPlatform.GOOGLE_MEET,
            meeting_id="spaces/jQCFfuBOdN5z",
        )

    # GIVEN a lesson with a generated meeting
    # WHEN its link is replaced or removed
    # THEN the platform and the id of the meeting are cleared
    @pytest.mark.parametrize("meeting_url", ["https://meet.lumen.io/abc", None])
    def test_forgets_the_meeting_once_the_link_changes(self, lesson, unchanged, meeting_url):
        lesson.update(**(unchanged | {"meeting_url": meeting_url}))

        assert lesson.meeting_platform is None
        assert lesson.meeting_id is None

    # GIVEN a lesson with a generated meeting
    # WHEN its title is updated and the link stays the same
    # THEN the platform and the id of the meeting stay
    def test_keeps_the_meeting_while_the_link_stays(self, lesson, unchanged):
        lesson.update(**(unchanged | {"title": "Past simple"}))

        assert lesson.meeting_platform is MeetingPlatform.GOOGLE_MEET
        assert lesson.meeting_id == "spaces/jQCFfuBOdN5z"

    # GIVEN a lesson with a Google Meet meeting
    # WHEN it gets a new link generated in Zoom
    # THEN it has the platform and the id of the Zoom meeting
    def test_remembers_the_meeting_of_a_new_generated_link(self, lesson, unchanged):
        lesson.update(
            **(unchanged | {"meeting_url": "https://us05web.zoom.us/j/85746065432?pwd=abc"}),
            meeting_platform=MeetingPlatform.ZOOM,
            meeting_id="85746065432",
        )

        assert lesson.meeting_platform is MeetingPlatform.ZOOM
        assert lesson.meeting_id == "85746065432"

    # GIVEN a lesson with a Google Meet meeting
    # WHEN a Zoom meeting is sent together with the old link
    # THEN the lesson keeps the Google Meet meeting
    def test_ignores_a_meeting_while_the_link_stays(self, lesson, unchanged):
        lesson.update(**unchanged, meeting_platform=MeetingPlatform.ZOOM, meeting_id="85746065432")

        assert lesson.meeting_platform is MeetingPlatform.GOOGLE_MEET
        assert lesson.meeting_id == "spaces/jQCFfuBOdN5z"

    # GIVEN a lesson with a generated meeting
    # WHEN its link is removed and a Zoom meeting is sent
    # THEN the lesson has no meeting
    def test_ignores_a_meeting_without_a_link(self, lesson, unchanged):
        lesson.update(
            **(unchanged | {"meeting_url": None}),
            meeting_platform=MeetingPlatform.ZOOM,
            meeting_id="85746065432",
        )

        assert lesson.meeting_platform is None
        assert lesson.meeting_id is None


class TestAssignment:
    # GIVEN a lesson
    # WHEN a field gets a bad title, a duration that is not positive or a start without a time zone
    # THEN the value is refused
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

    # GIVEN a lesson of a series
    # WHEN its status is changed
    # THEN only a cancelled lesson becomes an exception of the series
    @pytest.mark.parametrize(
        ("status", "is_exception"),
        [
            (LessonStatus.CANCELLED, True),
            (LessonStatus.COMPLETED, False),
            (LessonStatus.SCHEDULED, False),
        ],
    )
    def test_makes_a_cancelled_lesson_an_exception(self, make_lesson, status, is_exception):
        lesson = make_lesson(series_id=LessonSeriesId(uuid4()))

        lesson.change_status(status)

        assert lesson.is_series_exception is is_exception

    # GIVEN a cancelled lesson of a series
    # WHEN it is scheduled again
    # THEN it is still an exception
    def test_keeps_the_exception_when_a_lesson_is_scheduled_again(self, make_lesson):
        lesson = make_lesson(series_id=LessonSeriesId(uuid4()))
        lesson.change_status(LessonStatus.CANCELLED)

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


AFTER_END = LESSON_END + timedelta(hours=1)


def absence(lesson: Lesson, chargeable: bool) -> LessonAbsence:
    return LessonAbsence(
        lesson_id=lesson.id,
        tutor_student_id=TutorStudentId(uuid4()),
        chargeable=chargeable,
        notified=True,
    )


class TestAttendanceOfMember:
    # GIVEN a lesson that a member missed, before and after it ends
    # WHEN the attendance of the member is asked
    # THEN the member is absent
    @pytest.mark.parametrize("now", [BEFORE_START, AFTER_END], ids=["planned", "past"])
    def test_marks_a_recorded_absence(self, make_lesson, now):
        lesson = make_lesson()

        assert (
            lesson.attendance_of_member(now, True, absence(lesson, False))
            is AttendanceStatus.ABSENT
        )

    # GIVEN a completed lesson of a class without an absence of the member
    # WHEN the attendance of a member and of someone not in the class yet is asked
    # THEN the member attended, and the other has no attendance
    @pytest.mark.parametrize(
        ("joined", "attendance"), [(True, AttendanceStatus.ATTENDED), (False, None)]
    )
    def test_counts_a_member_of_a_completed_lesson_as_attended(
        self, make_lesson, joined, attendance
    ):
        assert make_lesson().attendance_of_member(AFTER_END, joined, None) is attendance

    # GIVEN a lesson that has not ended and one cancelled
    # WHEN the attendance of a member without an absence is asked
    # THEN there is no attendance
    @pytest.mark.parametrize("cancelled", [False, True], ids=["scheduled", "cancelled"])
    def test_has_no_attendance_for_a_lesson_not_held(self, make_lesson, cancelled):
        lesson = make_lesson()
        now = BEFORE_START
        if cancelled:
            lesson.change_status(LessonStatus.CANCELLED)
            now = AFTER_END

        assert lesson.attendance_of_member(now, True, None) is None


class TestIsChargedToMember:
    @pytest.fixture
    def priced(self, make_lesson):
        def build(**overrides):
            return make_lesson(
                **({"workspace_id": WorkspaceId(uuid4()), "price": PRICE} | overrides)
            )

        return build

    # GIVEN a lesson of a class with a price that has not ended yet
    # WHEN a member asks whether it is charged
    # THEN there is no answer yet
    def test_has_no_answer_while_the_lesson_is_scheduled(self, priced):
        assert priced().is_charged_to_member(BEFORE_START, joined=True, absence=None) is None

    # GIVEN a lesson of a class with a price that has ended
    # WHEN a member who was in the class asks whether it is charged
    # THEN it is charged
    def test_charges_a_completed_lesson(self, priced):
        assert priced().is_charged_to_member(AFTER_END, joined=True, absence=None) is True

    # GIVEN a completed lesson of a class without a price
    # WHEN a member asks whether it is charged
    # THEN it is not charged
    def test_does_not_charge_a_lesson_without_a_price(self, priced):
        lesson = priced(price=None)

        assert lesson.is_charged_to_member(AFTER_END, joined=True, absence=None) is False

    # GIVEN a lesson cancelled with payment due, now and before its date
    # WHEN a member asks whether it is charged
    # THEN it is charged
    @pytest.mark.parametrize("now", [BEFORE_START, AFTER_END], ids=["planned", "past"])
    def test_charges_a_lesson_cancelled_with_payment(self, priced, now):
        lesson = priced()
        lesson.change_status(LessonStatus.CANCELLED, chargeable=True)

        assert lesson.is_charged_to_member(now, joined=True, absence=None) is True

    # GIVEN a lesson cancelled without payment
    # WHEN a member asks whether it is charged
    # THEN it is not charged
    def test_does_not_charge_a_lesson_cancelled_without_payment(self, priced):
        lesson = priced()
        lesson.change_status(LessonStatus.CANCELLED)

        assert lesson.is_charged_to_member(AFTER_END, joined=True, absence=None) is False

    # GIVEN a completed lesson that a member missed, with or without being excused from payment
    # WHEN the member asks whether it is charged
    # THEN only the absence without an excuse is charged
    @pytest.mark.parametrize(("chargeable", "charged"), [(True, True), (False, False)])
    def test_charges_an_absence_unless_it_is_excused(self, priced, chargeable, charged):
        lesson = priced()

        assert (
            lesson.is_charged_to_member(AFTER_END, joined=True, absence=absence(lesson, chargeable))
            is charged
        )

    # GIVEN a lesson cancelled with payment due that a member missed with an excuse
    # WHEN the member asks whether it is charged
    # THEN the excuse does not apply, and it is charged
    def test_ignores_an_excuse_for_a_cancelled_lesson(self, priced):
        lesson = priced()
        lesson.change_status(LessonStatus.CANCELLED, chargeable=True)

        assert (
            lesson.is_charged_to_member(AFTER_END, joined=True, absence=absence(lesson, False))
            is True
        )

    # GIVEN a completed lesson that started before the student joined the class
    # WHEN the student asks whether it is charged
    # THEN it is not charged
    def test_does_not_charge_a_lesson_before_the_student_joined(self, priced):
        assert priced().is_charged_to_member(AFTER_END, joined=False, absence=None) is False

    # GIVEN a completed lesson with a price but without a class
    # WHEN it is asked whether it is charged
    # THEN it is not charged
    def test_does_not_charge_a_lesson_without_a_workspace(self, priced):
        lesson = priced(workspace_id=None)

        assert lesson.is_charged_to_member(AFTER_END, joined=True, absence=None) is False
