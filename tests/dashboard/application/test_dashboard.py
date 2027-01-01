from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from lumen.dashboard.application.dashboard import (
    Dashboard,
    DashboardHomework,
    GetDashboardUseCase,
)
from lumen.finance.application.balances import MoneySummary
from lumen.finance.domain.balance import Balance, MonthlyFigure
from lumen.identity.application.users import UserSummary
from lumen.identity.domain.user import Role
from lumen.scheduling.domain.lesson import Lesson
from lumen.shared.domain.ids import TutorStudentId, UserId, WorkspaceId
from lumen.shared.domain.mixins import utcnow
from lumen.workspace.application.workspaces import WorkspaceService
from lumen.workspace.domain.homework import Homework, HomeworkToReview

TUTOR_ID = UserId(uuid4())
MATH = WorkspaceId(uuid4())
ART = WorkspaceId(uuid4())
JOHN = TutorStudentId(uuid4())
KATE = TutorStudentId(uuid4())


def lesson(hours: int, **overrides) -> Lesson:
    defaults = {
        "tutor_id": TUTOR_ID,
        "workspace_id": MATH,
        "scheduled_start": utcnow() + timedelta(hours=hours),
        "duration_minutes": 60,
    }
    return Lesson(**(defaults | overrides))


def student(name: str) -> UserSummary:
    return UserSummary(
        id=UserId(uuid4()),
        full_name=name,
        email="student@lumen.io",
        photo_url=f"https://storage.test/{name}",
        role=Role.STUDENT,
    )


def balance(student: TutorStudentId, amount: str, currency: str = "PLN") -> Balance:
    return Balance(tutor_student_id=student, currency=currency, paid=Decimal(amount))


@pytest.fixture
def get_lessons() -> AsyncMock:
    return AsyncMock(return_value=[])


@pytest.fixture
def get_money() -> AsyncMock:
    return AsyncMock(return_value=MoneySummary(balances=[], month=[]))


@pytest.fixture
def students() -> dict[TutorStudentId, UserSummary]:
    return {JOHN: student("John Doe"), KATE: student("Kate Moss")}


@pytest.fixture
def get_students(students) -> AsyncMock:
    async def find(tutor_student_ids):
        return {entry_id: students[entry_id] for entry_id in tutor_student_ids}

    return AsyncMock(side_effect=find)


@pytest.fixture
def workspace_service() -> AsyncMock:
    service = AsyncMock(spec=WorkspaceService)
    service.names.return_value = {MATH: "Math", ART: "Art"}
    service.list_to_review.return_value = []
    return service


@pytest.fixture
def use_case(get_lessons, get_money, get_students, workspace_service) -> GetDashboardUseCase:
    return GetDashboardUseCase(get_lessons, get_money, get_students, workspace_service)


# GIVEN a tutor without lessons, homework and payments
# WHEN the dashboard is opened
# THEN every section is empty
async def test_is_empty_for_a_new_tutor(use_case):
    dashboard = await use_case(TUTOR_ID)

    assert dashboard == Dashboard(lessons=[], homeworks=[], debts=[], month=[])


class TestLessons:
    # GIVEN a tutor
    # WHEN the dashboard is opened
    # THEN the lessons of the last eight and of the next fourteen days are asked for
    async def test_asks_for_the_current_week_and_the_next_lessons(self, use_case, get_lessons):
        before = utcnow()

        await use_case(TUTOR_ID)

        tutor_id, start, end = get_lessons.await_args.args
        assert tutor_id == TUTOR_ID
        assert before <= start + timedelta(days=8) <= utcnow()
        assert end - start == timedelta(days=22)

    # GIVEN a lesson in a class and a lesson without one
    # WHEN the dashboard is opened
    # THEN only the first has the name of the class
    async def test_names_the_class_of_a_lesson(self, use_case, get_lessons):
        get_lessons.return_value = [lesson(1), lesson(3, workspace_id=None)]

        dashboard = await use_case(TUTOR_ID)

        assert [item.workspace_name for item in dashboard.lessons] == ["Math", None]


# GIVEN a homework that four students have handed in, and one of another class handed in by one
# WHEN the dashboard is opened
# THEN each has its class, the first three students and the number of all works
async def test_shows_who_waits_for_a_review(use_case, workspace_service, students):
    waiting = {TutorStudentId(uuid4()): student(name) for name in ("Ann", "Ben", "Cat", "Dan")}
    students.update(waiting)
    essay = Homework(workspace_id=MATH, title="Essay", description="")
    sketch = Homework(workspace_id=ART, title="Sketch", description="")
    workspace_service.list_to_review.return_value = [
        HomeworkToReview(homework=essay, tutor_student_ids=list(waiting)),
        HomeworkToReview(homework=sketch, tutor_student_ids=[JOHN]),
    ]

    dashboard = await use_case(TUTOR_ID)

    assert dashboard.homeworks == [
        DashboardHomework(
            homework=essay, workspace_name="Math", students=list(waiting.values())[:3], to_review=4
        ),
        DashboardHomework(
            homework=sketch, workspace_name="Art", students=[students[JOHN]], to_review=1
        ),
    ]
    workspace_service.list_to_review.assert_awaited_once_with(TUTOR_ID)


# GIVEN a student who owes in two currencies, one who owes in one and also paid ahead in another
# WHEN the dashboard is opened
# THEN every debt has the name of the student, the prepayment is left out, the month is passed on
async def test_lists_every_debt_and_the_month(use_case, get_money):
    month = MonthlyFigure(month=date(2026, 12, 1), currency="PLN", earned=Decimal(270))
    get_money.return_value = MoneySummary(
        balances=[
            balance(JOHN, "-180"),
            balance(KATE, "-90"),
            balance(JOHN, "-20", "EUR"),
            balance(KATE, "50", "EUR"),
        ],
        month=[month],
    )

    dashboard = await use_case(TUTOR_ID)

    assert [
        (item.full_name, item.balance.balance, item.balance.currency) for item in dashboard.debts
    ] == [
        ("John Doe", Decimal("-180"), "PLN"),
        ("Kate Moss", Decimal("-90"), "PLN"),
        ("John Doe", Decimal("-20"), "EUR"),
    ]
    assert dashboard.month == [month]
