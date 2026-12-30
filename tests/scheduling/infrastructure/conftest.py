from collections.abc import AsyncIterator, Iterator
from datetime import UTC, date, datetime, time
from zoneinfo import ZoneInfo

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.identity.domain.user import Role, User
from lumen.identity.infrastructure.repositories import SqlAlchemyUserRepository
from lumen.scheduling.domain.lesson import Lesson
from lumen.scheduling.domain.recurrence import RecurrenceRule, Weekday
from lumen.scheduling.domain.series import LessonSeries, LessonTemplate
from lumen.scheduling.infrastructure.repositories.lesson import SqlAlchemyLessonRepository
from lumen.scheduling.infrastructure.repositories.series import SqlAlchemyLessonSeriesRepository
from lumen.shared.domain.ids import UserId
from lumen.workspace.domain.workspace import Workspace
from lumen.workspace.infrastructure.repositories.workspace import SqlAlchemyWorkspaceRepository

SCHEDULED_START = datetime(2026, 9, 1, 17, 0, tzinfo=UTC)


@pytest.fixture
def lessons(session) -> SqlAlchemyLessonRepository:
    return SqlAlchemyLessonRepository(session)


@pytest.fixture
def series_repo(session) -> SqlAlchemyLessonSeriesRepository:
    return SqlAlchemyLessonSeriesRepository(session)


@pytest.fixture
def statements(session) -> Iterator[list[str]]:
    executed: list[str] = []

    def record(connection, cursor, statement, parameters, context, executemany):
        executed.extend([statement] * (len(parameters) if executemany else 1))

    engine = session.bind.sync_engine
    sa.event.listen(engine, "before_cursor_execute", record)
    yield executed
    sa.event.remove(engine, "before_cursor_execute", record)


@pytest.fixture
async def other_session(session) -> AsyncIterator[AsyncSession]:
    async with AsyncSession(session.bind) as other:
        await other.execute(sa.text("SET lock_timeout = '200ms'"))
        yield other


@pytest.fixture
async def stored_users(session):
    users = SqlAlchemyUserRepository(session)

    async def build(email: str) -> User:
        user = User(email=email, password_hash="hashed", full_name="Ada Lovelace", role=Role.TUTOR)
        await users.create(user)
        return user

    return build


@pytest.fixture
async def tutor_id(stored_users) -> UserId:
    return UserId((await stored_users("tutor@lumen.io")).id)


@pytest.fixture
async def other_tutor_id(stored_users) -> UserId:
    return UserId((await stored_users("eve@lumen.io")).id)


@pytest.fixture
async def workspace(session, tutor_id) -> Workspace:
    workspace = Workspace(tutor_id=tutor_id, name="Math")
    await SqlAlchemyWorkspaceRepository(session).create(workspace)
    return workspace


@pytest.fixture
def make_lesson(tutor_id):
    def build(**overrides) -> Lesson:
        defaults = {
            "tutor_id": tutor_id,
            "scheduled_start": SCHEDULED_START,
            "duration_minutes": 60,
        }
        return Lesson(**(defaults | overrides))

    return build


@pytest.fixture
def lesson(make_lesson) -> Lesson:
    return make_lesson()


@pytest.fixture
def make_series(tutor_id):
    def build(**overrides) -> LessonSeries:
        template = {
            name: overrides.pop(name)
            for name in overrides.keys() & LessonTemplate.model_fields.keys()
        }
        defaults = {
            "tutor_id": tutor_id,
            "rule": RecurrenceRule(
                weekdays=(Weekday.TU,),
                interval_weeks=1,
                start_time=time(19, 0),
                timezone=ZoneInfo("Europe/Warsaw"),
                first_date=date(2026, 9, 1),
                last_date=date(2026, 12, 29),
            ),
            "template": LessonTemplate(**({"duration_minutes": 60} | template)),
        }
        return LessonSeries(**(defaults | overrides))

    return build
