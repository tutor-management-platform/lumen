from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from lumen.core.db.uow import UnitOfWork
from lumen.identity.application.dto.user import UserSummary
from lumen.identity.application.services import IdentityQueryService
from lumen.identity.domain.enums import Role
from lumen.student.domain.interfaces.repositories import TutorStudentRepository
from lumen.workspace.domain.interfaces.repositories import (
    WorkspaceMembershipRepository,
    WorkspaceRepository,
)


@pytest.fixture
def workspace_repo(workspace) -> AsyncMock:
    repo = AsyncMock(spec=WorkspaceRepository)
    repo.get_by_id.return_value = workspace
    return repo


@pytest.fixture
def membership_repo() -> AsyncMock:
    repo = AsyncMock(spec=WorkspaceMembershipRepository)
    repo.exists.return_value = False
    repo.list_by_workspace.return_value = []
    return repo


@pytest.fixture
def tutor_student_repo() -> AsyncMock:
    repo = AsyncMock(spec=TutorStudentRepository)
    repo.exists.return_value = True
    return repo


@pytest.fixture
def make_summary():
    def build(**overrides) -> UserSummary:
        defaults = {
            "id": uuid4(),
            "full_name": "John Doe",
            "email": "john@lumen.io",
            "avatar_url": None,
            "role": Role.STUDENT,
        }
        return UserSummary(**(defaults | overrides))

    return build


@pytest.fixture
def student_summary(make_summary, student_id) -> UserSummary:
    return make_summary(id=student_id)


@pytest.fixture
def identity_query_service(student_summary) -> AsyncMock:
    service = AsyncMock(spec=IdentityQueryService)
    service.get_by_id.return_value = student_summary
    service.get_by_ids.return_value = [student_summary]
    return service


@pytest.fixture
def uow() -> AsyncMock:
    return AsyncMock(spec=UnitOfWork)
