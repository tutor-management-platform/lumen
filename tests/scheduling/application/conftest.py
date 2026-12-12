from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from lumen.core.db.uow import UnitOfWork
from lumen.identity.application.dto.user import UserSummary
from lumen.identity.domain.enums import Role
from lumen.scheduling.application.calendar import LessonCalendarQueue
from lumen.scheduling.application.meeting import Meeting, MeetingProvider
from lumen.scheduling.domain.interfaces.repositories import (
    LessonAttendanceRepository,
    LessonRepository,
)
from lumen.shared.domain.ids import TutorStudentId, UserId
from lumen.workspace.application.dto import WorkspaceMember
from lumen.workspace.application.usecases import GetWorkspaceUseCase
from lumen.workspace.domain.entities import WorkspaceMembership
from lumen.workspace.domain.interfaces.repositories import WorkspaceRepository


@pytest.fixture
def uow() -> AsyncMock:
    return AsyncMock(spec=UnitOfWork)


@pytest.fixture
def lesson_repo(lesson) -> AsyncMock:
    repo = AsyncMock(spec=LessonRepository)
    repo.get_by_id.return_value = lesson
    return repo


@pytest.fixture
def calendar_queue() -> AsyncMock:
    return AsyncMock(spec=LessonCalendarQueue)


@pytest.fixture
def attendance_repo() -> AsyncMock:
    repo = AsyncMock(spec=LessonAttendanceRepository)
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
def workspace_repo(workspace) -> AsyncMock:
    repo = AsyncMock(spec=WorkspaceRepository)
    repo.get_by_id.return_value = workspace
    return repo


@pytest.fixture
def get_workspace(workspace_repo) -> GetWorkspaceUseCase:
    return GetWorkspaceUseCase(workspace_repo)


@pytest.fixture
def get_google_access_token() -> AsyncMock:
    return AsyncMock(return_value=None)


@pytest.fixture
def meeting_provider() -> AsyncMock:
    provider = AsyncMock(spec=MeetingProvider)
    provider.create_meeting.return_value = Meeting(
        space_name="spaces/jQCFfuBOdN5z", url="https://meet.google.com/abc-mnop-xyz"
    )
    return provider
