from unittest.mock import AsyncMock, sentinel
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest

from lumen.core.db.uow import UnitOfWork
from lumen.identity.application.users import UserSummary
from lumen.identity.domain.user import Role, User
from lumen.scheduling.application.calendar import LessonCalendarQueue
from lumen.scheduling.application.ports import Meeting, MeetingProvider
from lumen.scheduling.domain.ports import (
    LessonAbsenceRepository,
    LessonRepository,
    LessonSeriesRepository,
)
from lumen.shared.domain.ids import TutorStudentId, UserId
from lumen.workspace.application.members import WorkspaceMember
from lumen.workspace.domain.workspace import WorkspaceMembership


@pytest.fixture
def uow() -> AsyncMock:
    return AsyncMock(spec=UnitOfWork)


@pytest.fixture
def lesson_repo(lesson) -> AsyncMock:
    repo = AsyncMock(spec=LessonRepository)
    repo.get_by_id.return_value = lesson
    repo.get_for_tutor.return_value = lesson
    return repo


@pytest.fixture
def series_repo() -> AsyncMock:
    repo = AsyncMock(spec=LessonSeriesRepository)
    repo.get_for_tutor.return_value = sentinel.summary
    return repo


@pytest.fixture
def calendar_queue() -> AsyncMock:
    return AsyncMock(spec=LessonCalendarQueue)


@pytest.fixture
def absence_repo() -> AsyncMock:
    repo = AsyncMock(spec=LessonAbsenceRepository)
    repo.list_by_lesson.return_value = []
    return repo


@pytest.fixture
def make_member(workspace):
    def build(full_name: str = "John Doe") -> WorkspaceMember:
        return WorkspaceMember(
            membership=WorkspaceMembership(
                workspace_id=workspace.id, tutor_student_id=TutorStudentId(uuid4())
            ),
            student=UserSummary(
                id=UserId(uuid4()),
                full_name=full_name,
                email="john@lumen.io",
                photo_url=None,
                role=Role.STUDENT,
            ),
        )

    return build


@pytest.fixture
def member(make_member) -> WorkspaceMember:
    return make_member()


@pytest.fixture
def get_members(member) -> AsyncMock:
    return AsyncMock(return_value=[member])


@pytest.fixture
def get_workspace(workspace) -> AsyncMock:
    return AsyncMock(return_value=workspace)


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
def get_user(user) -> AsyncMock:
    return AsyncMock(return_value=user)


@pytest.fixture
def get_google_access_token() -> AsyncMock:
    return AsyncMock(return_value=None)


@pytest.fixture
def meeting_provider() -> AsyncMock:
    provider = AsyncMock(spec=MeetingProvider)
    provider.create_meeting.return_value = Meeting(
        meeting_id="spaces/jQCFfuBOdN5z", url="https://meet.google.com/abc-mnop-xyz"
    )
    return provider
