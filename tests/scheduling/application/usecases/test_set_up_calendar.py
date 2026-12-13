from unittest.mock import AsyncMock, call
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest

from lumen.core.outbox import Outbox
from lumen.identity.domain.entities import User
from lumen.identity.domain.enums import Role
from lumen.scheduling.application.calendar import CalendarProvider, SyncLessonCalendar
from lumen.scheduling.application.usecases import SetUpCalendarUseCase
from lumen.scheduling.domain.interfaces.repositories import CalendarSyncRepository
from lumen.shared.domain.ids import LessonId

ACCESS_TOKEN = "ya29.access"
CALENDAR_ID = "lumen@group.calendar.google.com"
NEW_CALENDAR_ID = "fresh@group.calendar.google.com"


@pytest.fixture
def user(tutor_id) -> User:
    return User(
        id=tutor_id,
        email="ada@lumen.io",
        password_hash="hashed",
        full_name="Ada Lovelace",
        role=Role.TUTOR,
        timezone=ZoneInfo("Europe/Lisbon"),
    )


@pytest.fixture
def upcoming() -> list[LessonId]:
    return [LessonId(uuid4()), LessonId(uuid4())]


@pytest.fixture
def lesson_repo(lesson_repo, upcoming) -> AsyncMock:
    lesson_repo.list_upcoming_ids.return_value = upcoming
    return lesson_repo


@pytest.fixture
def calendar_sync_repo() -> AsyncMock:
    repo = AsyncMock(spec=CalendarSyncRepository)
    repo.get_active_calendar.return_value = None
    repo.get_calendar.return_value = None
    return repo


@pytest.fixture
def outbox() -> AsyncMock:
    return AsyncMock(spec=Outbox)


@pytest.fixture
def get_access_token() -> AsyncMock:
    return AsyncMock(return_value=ACCESS_TOKEN)


@pytest.fixture
def get_user(user) -> AsyncMock:
    return AsyncMock(return_value=user)


@pytest.fixture
def calendar_provider() -> AsyncMock:
    provider = AsyncMock(spec=CalendarProvider)
    provider.create_calendar.return_value = NEW_CALENDAR_ID
    return provider


@pytest.fixture
def use_case(
    uow,
    calendar_sync_repo,
    lesson_repo,
    outbox,
    get_access_token,
    get_user,
    calendar_provider,
) -> SetUpCalendarUseCase:
    return SetUpCalendarUseCase(
        uow,
        calendar_sync_repo,
        lesson_repo,
        outbox,
        get_access_token,
        get_user,
        calendar_provider,
    )


class TestNewCalendar:
    async def test_creates_a_lumen_calendar_in_the_tutors_time_zone(
        self, use_case, calendar_provider, tutor_id
    ):
        await use_case(tutor_id)

        calendar_provider.create_calendar.assert_awaited_once_with(
            ACCESS_TOKEN, "Lumen", "Europe/Lisbon"
        )

    async def test_activates_the_sync(self, use_case, calendar_sync_repo, uow, tutor_id):
        await use_case(tutor_id)

        calendar_sync_repo.activate.assert_awaited_once_with(tutor_id, NEW_CALENDAR_ID)
        uow.commit.assert_awaited_once()

    async def test_queues_the_upcoming_lessons(self, use_case, outbox, upcoming, tutor_id):
        await use_case(tutor_id)

        event = SyncLessonCalendar(tutor_id=tutor_id)
        assert outbox.enqueue.await_args_list == [call(lesson_id, event) for lesson_id in upcoming]


class TestKnownCalendar:
    async def test_resumes_a_paused_calendar(
        self, use_case, calendar_sync_repo, calendar_provider, outbox, tutor_id
    ):
        calendar_sync_repo.get_calendar.return_value = CALENDAR_ID

        await use_case(tutor_id)

        calendar_provider.create_calendar.assert_not_awaited()
        calendar_sync_repo.activate.assert_awaited_once_with(tutor_id, CALENDAR_ID)
        assert outbox.enqueue.await_count == 2

    async def test_leaves_an_active_calendar_alone(
        self, use_case, calendar_sync_repo, calendar_provider, outbox, tutor_id
    ):
        calendar_sync_repo.get_active_calendar.return_value = CALENDAR_ID

        await use_case(tutor_id)

        calendar_provider.create_calendar.assert_not_awaited()
        calendar_sync_repo.activate.assert_not_awaited()
        outbox.enqueue.assert_not_awaited()


class TestNoAccess:
    async def test_pauses_the_sync(
        self, use_case, get_access_token, calendar_sync_repo, calendar_provider, uow, tutor_id
    ):
        get_access_token.return_value = None

        await use_case(tutor_id)

        calendar_sync_repo.pause.assert_awaited_once_with(tutor_id)
        calendar_provider.create_calendar.assert_not_awaited()
        uow.commit.assert_awaited_once()
