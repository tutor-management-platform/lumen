from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

import pytest

from lumen.scheduling.application.billing import BillableLesson, GetBillableLessonsUseCase
from lumen.scheduling.domain.attendance import AttendanceStatus, LessonAttendance
from lumen.scheduling.domain.lesson import LessonStatus
from lumen.shared.domain.ids import TutorStudentId
from lumen.shared.domain.mixins import utcnow
from lumen.shared.domain.value_objects import Money

PRICE = Money(amount=Decimal("90.00"), currency="PLN")


@pytest.fixture
def make_past_lesson(make_lesson, workspace):
    def build(days_ago: int = 3, **overrides):
        defaults = {
            "workspace_id": workspace.id,
            "scheduled_start": utcnow() - timedelta(days=days_ago),
            "price": PRICE,
        }
        return make_lesson(**(defaults | overrides))

    return build


@pytest.fixture
def absent() -> TutorStudentId:
    return TutorStudentId(uuid4())


@pytest.fixture
def excuse(absent):
    def build(lesson) -> LessonAttendance:
        return LessonAttendance(
            lesson_id=lesson.id,
            tutor_student_id=absent,
            status=AttendanceStatus.ABSENT,
            chargeable=False,
            notified=True,
        )

    return build


@pytest.fixture
def use_case(lesson_repo, attendance_repo) -> GetBillableLessonsUseCase:
    attendance_repo.list_uncharged_for_tutor.return_value = []
    return GetBillableLessonsUseCase(lesson_repo, attendance_repo)


class TestGetBillableLessons:
    # GIVEN a finished lesson of a class with a price
    # WHEN the billable lessons are requested
    # THEN the lesson is returned with its class, start and price
    async def test_turns_a_finished_lesson_into_a_billable_one(
        self, use_case, lesson_repo, make_past_lesson, workspace, tutor_id
    ):
        lesson = make_past_lesson()
        lesson_repo.list_billable.return_value = [lesson]

        assert await use_case(tutor_id) == [
            BillableLesson(
                lesson_id=lesson.id,
                workspace_id=workspace.id,
                scheduled_start=lesson.scheduled_start,
                price=PRICE,
            )
        ]
        lesson_repo.list_billable.assert_awaited_once()

    # GIVEN a finished lesson and a student whose absence is free of charge
    # WHEN the billable lessons are requested
    # THEN the student is excused from this lesson
    async def test_excuses_an_absence_without_charge(
        self, use_case, lesson_repo, attendance_repo, make_past_lesson, excuse, absent, tutor_id
    ):
        lesson = make_past_lesson()
        lesson_repo.list_billable.return_value = [lesson]
        attendance_repo.list_uncharged_for_tutor.return_value = [excuse(lesson)]

        [billable] = await use_case(tutor_id)

        assert billable.excused == frozenset({absent})

    # GIVEN a cancelled lesson that is charged, and a student whose absence is free of charge
    # WHEN the billable lessons are requested
    # THEN nobody is excused, because a charged cancellation applies to all
    async def test_charges_every_member_of_a_late_cancellation(
        self, use_case, lesson_repo, attendance_repo, make_past_lesson, excuse, tutor_id
    ):
        lesson = make_past_lesson(status=LessonStatus.CANCELLED, chargeable=True)
        lesson_repo.list_billable.return_value = [lesson]
        attendance_repo.list_uncharged_for_tutor.return_value = [excuse(lesson)]

        [billable] = await use_case(tutor_id)

        assert billable.excused == frozenset()

    # GIVEN a lesson that is still running, cancelled for free, without a price or outside a class
    # WHEN the billable lessons are requested
    # THEN the lesson is left out
    @pytest.mark.parametrize(
        "overrides",
        [
            {"scheduled_start": utcnow() - timedelta(minutes=10)},
            {"status": LessonStatus.CANCELLED},
            {"price": None},
            {"workspace_id": None},
        ],
        ids=["running", "free-cancellation", "no-price", "no-workspace"],
    )
    async def test_skips_an_unbillable_lesson(
        self, use_case, lesson_repo, make_past_lesson, tutor_id, overrides
    ):
        lesson_repo.list_billable.return_value = [make_past_lesson(**overrides)]

        assert await use_case(tutor_id) == []
