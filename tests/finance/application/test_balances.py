from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from lumen.finance.application.balances import GetBalancesUseCase, GetMonthlyFiguresUseCase
from lumen.finance.domain.balance import BalanceCalculator, MonthTotal, PaymentTotal
from lumen.identity.application.users import UserSummary
from lumen.identity.domain.user import Role
from lumen.scheduling.application.billing import BillableLesson, GetBillableLessonsUseCase
from lumen.scheduling.application.lessons import DescribeStudentLessonsUseCase
from lumen.scheduling.domain.absence import LessonAbsence
from lumen.scheduling.domain.lesson import Lesson, LessonStatus
from lumen.scheduling.domain.ports import LessonAbsenceRepository, LessonRepository
from lumen.shared.domain.ids import LessonId, TutorStudentId, UserId, WorkspaceId
from lumen.shared.domain.mixins import utcnow
from lumen.shared.domain.value_objects import Money
from lumen.workspace.domain.workspace import WorkspaceMembership

START = datetime(2026, 11, 3, 17, 0, tzinfo=UTC)
WORKSPACE_ID = WorkspaceId(uuid4())


@pytest.fixture
def other_student() -> TutorStudentId:
    return TutorStudentId(uuid4())


@pytest.fixture
def start():
    return utcnow() - timedelta(hours=1)


class TestGetBalances:
    @pytest.fixture
    def get_billable_lessons(self) -> AsyncMock:
        lesson = BillableLesson(
            lesson_id=LessonId(uuid4()),
            workspace_id=WORKSPACE_ID,
            scheduled_start=START,
            price=Money(amount=Decimal("90.00"), currency="PLN"),
        )
        return AsyncMock(return_value=[lesson])

    @pytest.fixture
    def get_membership_history(self, tutor_student_id, other_student) -> AsyncMock:
        return AsyncMock(
            return_value=[
                WorkspaceMembership(
                    workspace_id=WORKSPACE_ID,
                    tutor_student_id=member,
                    added_at=START - timedelta(days=7),
                )
                for member in (tutor_student_id, other_student)
            ]
        )

    @pytest.fixture
    def use_case(
        self, payment_repo, get_billable_lessons, get_membership_history, get_user
    ) -> GetBalancesUseCase:
        return GetBalancesUseCase(
            payment_repo,
            get_billable_lessons,
            get_membership_history,
            get_user,
            BalanceCalculator(),
        )

    # GIVEN a lesson of 90 PLN with two members, one of whom has paid 200 PLN
    # WHEN the tutor opens the balances
    # THEN the member without payments owes 90 PLN, and the other has 110 PLN left
    async def test_balances_the_payments_against_the_charges(
        self,
        use_case,
        payment_repo,
        get_billable_lessons,
        get_membership_history,
        tutor_id,
        tutor_student_id,
        other_student,
    ):
        payment_repo.totals_by_student.return_value = [
            PaymentTotal(
                tutor_student_id=tutor_student_id,
                currency="PLN",
                paid=Decimal("200.00"),
                last_paid_on=date(2026, 11, 5),
            )
        ]

        rows = await use_case(tutor_id)

        assert [(row.tutor_student_id, row.balance) for row in rows] == [
            (other_student, Decimal("-90.00")),
            (tutor_student_id, Decimal("110.00")),
        ]
        get_billable_lessons.assert_awaited_once_with(tutor_id)
        get_membership_history.assert_awaited_once_with(tutor_id)
        payment_repo.totals_by_student.assert_awaited_once_with(tutor_id)

    # GIVEN a lesson of 90 PLN with two members
    # WHEN the balances are asked for one of them
    # THEN only this student is returned, charged 90 PLN
    async def test_narrows_to_one_roster_entry(self, use_case, tutor_id, tutor_student_id):
        rows = await use_case(tutor_id, tutor_student_id)

        assert [row.tutor_student_id for row in rows] == [tutor_student_id]
        assert rows[0].charged == Decimal("90.00")


class TestGetMonthlyFigures:
    @pytest.fixture
    def get_billable_lessons(self, start) -> AsyncMock:
        lesson = BillableLesson(
            lesson_id=LessonId(uuid4()),
            workspace_id=WORKSPACE_ID,
            scheduled_start=start,
            price=Money(amount=Decimal("90.00"), currency="PLN"),
        )
        return AsyncMock(return_value=[lesson])

    @pytest.fixture
    def get_membership_history(self, tutor_student_id, start) -> AsyncMock:
        return AsyncMock(
            return_value=[
                WorkspaceMembership(
                    workspace_id=WORKSPACE_ID,
                    tutor_student_id=member,
                    added_at=start - timedelta(days=7),
                )
                for member in (tutor_student_id, TutorStudentId(uuid4()))
            ]
        )

    @pytest.fixture
    def use_case(
        self, payment_repo, get_billable_lessons, get_membership_history, get_user
    ) -> GetMonthlyFiguresUseCase:
        return GetMonthlyFiguresUseCase(
            payment_repo,
            get_billable_lessons,
            get_membership_history,
            get_user,
            BalanceCalculator(),
        )

    # GIVEN a tutor with a lesson in the current month
    # WHEN the figures for 12 months are asked for
    # THEN there are 12 figures, and the last one is for the current month of the tutor
    async def test_covers_the_requested_months_up_to_the_current_one(
        self, use_case, tutor, tutor_id
    ):
        figures = await use_case(tutor_id, 12)

        current = utcnow().astimezone(tutor.timezone).date().replace(day=1)
        assert len(figures) == 12
        assert figures[-1].month == current

    # GIVEN a lesson with two members at 90 PLN and 100 PLN received this month
    # WHEN the figures for three months are asked for
    # THEN 180 PLN is earned in total, and 100 PLN is received in the last month
    async def test_sets_the_received_against_the_earned(
        self, use_case, payment_repo, tutor, tutor_id
    ):
        current = utcnow().astimezone(tutor.timezone).date().replace(day=1)
        payment_repo.totals_by_month.return_value = [
            MonthTotal(month=current, currency="PLN", amount=Decimal("100.00"))
        ]

        figures = await use_case(tutor_id, 3)

        assert sum(figure.earned for figure in figures) == Decimal("180.00")
        assert figures[-1].received == Decimal("100.00")

    # GIVEN a tutor with lessons and members
    # WHEN the figures for six months are asked for
    # THEN the payments are read from the first month of this window
    async def test_reads_payments_from_the_first_month_of_the_window(
        self, use_case, payment_repo, get_billable_lessons, get_membership_history, tutor_id
    ):
        figures = await use_case(tutor_id, 6)

        get_billable_lessons.assert_awaited_once_with(tutor_id)
        get_membership_history.assert_awaited_once_with(tutor_id)
        payment_repo.totals_by_month.assert_awaited_once_with(tutor_id, figures[0].month)


class TestChargesMatchWhatTheStudentSees:
    @pytest.fixture
    def joined(self) -> datetime:
        return utcnow() - timedelta(days=30)

    @pytest.fixture
    def lessons(self, tutor_id, joined) -> dict[str, Lesson]:
        price = Money(amount=Decimal("90.00"), currency="PLN")

        def lesson(start: datetime, **overrides) -> Lesson:
            defaults = {
                "tutor_id": tutor_id,
                "workspace_id": WORKSPACE_ID,
                "scheduled_start": start,
                "duration_minutes": 60,
                "price": price,
            }
            return Lesson(**(defaults | overrides))

        def cancelled(start: datetime, chargeable: bool) -> Lesson:
            built = lesson(start)
            built.change_status(LessonStatus.CANCELLED, chargeable)
            return built

        past, later = utcnow() - timedelta(days=3), utcnow() + timedelta(days=3)
        return {
            "scheduled": lesson(later),
            "completed": lesson(past),
            "without a price": lesson(past, price=None),
            "cancelled with payment": cancelled(past, chargeable=True),
            "planned and cancelled with payment": cancelled(later, chargeable=True),
            "cancelled without payment": cancelled(past, chargeable=False),
            "charged absence": lesson(past - timedelta(days=1)),
            "excused absence": lesson(past - timedelta(days=2)),
            "before joining": lesson(joined - timedelta(days=1)),
        }

    @pytest.fixture
    def membership(self, tutor_student_id, joined) -> WorkspaceMembership:
        return WorkspaceMembership(
            workspace_id=WORKSPACE_ID, tutor_student_id=tutor_student_id, added_at=joined
        )

    @pytest.fixture
    def absence_repo(self, lessons, tutor_student_id) -> AsyncMock:
        absences = [
            LessonAbsence(
                lesson_id=lessons[name].id,
                tutor_student_id=tutor_student_id,
                chargeable=chargeable,
                notified=True,
            )
            for name, chargeable in (("charged absence", True), ("excused absence", False))
        ]
        repo = AsyncMock(spec=LessonAbsenceRepository)
        repo.list_for_students.return_value = absences
        repo.list_uncharged_for_tutor.return_value = [
            absence for absence in absences if not absence.chargeable
        ]
        return repo

    # GIVEN lessons in every state that decides a charge, for one member of the class
    # WHEN the balance charges them and the student sees whether each one is paid
    # THEN the student pays exactly for the lessons the balance charges
    async def test_pays_matches_the_charges_of_the_balance(
        self, lessons, membership, absence_repo, tutor_id, tutor_student_id
    ):
        lesson_repo = AsyncMock(spec=LessonRepository)
        lesson_repo.list_billable.return_value = list(lessons.values())
        tutor = UserSummary(
            id=tutor_id, full_name="Ada Lovelace", email="ada@lumen.io", role=Role.TUTOR
        )
        describe = DescribeStudentLessonsUseCase(
            absence_repo, AsyncMock(return_value=[membership]), AsyncMock(return_value=[tutor])
        )

        charges = BalanceCalculator().charges(
            await GetBillableLessonsUseCase(lesson_repo, absence_repo)(tutor_id), [membership]
        )
        seen = await describe(UserId(uuid4()), list(lessons.values()))

        charged = {charge.lesson_id for charge in charges}
        assert {name: lesson.id in charged for name, lesson in lessons.items()} == {
            name: entry.pays is True for name, entry in zip(lessons, seen, strict=True)
        }
        assert {name for name, lesson in lessons.items() if lesson.id in charged} == {
            "completed",
            "cancelled with payment",
            "planned and cancelled with payment",
            "charged absence",
        }
        assert all(charge.tutor_student_id == tutor_student_id for charge in charges)
