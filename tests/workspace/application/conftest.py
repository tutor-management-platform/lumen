from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from lumen.core.db.uow import UnitOfWork
from lumen.identity.domain.entities import User
from lumen.identity.domain.enums import Role
from lumen.identity.domain.interfaces.repositories import UserRepository
from lumen.student.domain.interfaces.repositories import TutorStudentRepository
from lumen.workspace.domain.interfaces.repositories import (
    WorkspaceMaterialRepository,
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
def attachment_repo() -> AsyncMock:
    repo = AsyncMock(spec=WorkspaceMaterialRepository)
    repo.exists.return_value = False
    repo.list_by_workspace.return_value = []
    repo.count_by_workspace.return_value = 0
    return repo


@pytest.fixture
def get_material(material) -> AsyncMock:
    return AsyncMock(return_value=material)


@pytest.fixture
def get_materials_by_ids() -> AsyncMock:
    return AsyncMock(return_value=[])


@pytest.fixture
def tutor_student_repo(roster_entry) -> AsyncMock:
    repo = AsyncMock(spec=TutorStudentRepository)
    repo.get_by_id.return_value = roster_entry
    repo.get_by_ids.return_value = [roster_entry]
    return repo


@pytest.fixture
def make_student():
    def build(**overrides) -> User:
        defaults = {
            "id": uuid4(),
            "full_name": "John Doe",
            "email": "john@lumen.io",
            "password_hash": "hashed",
            "photo_url": None,
            "role": Role.STUDENT,
        }
        return User(**(defaults | overrides))

    return build


@pytest.fixture
def student_user(make_student, student_id) -> User:
    return make_student(id=student_id)


@pytest.fixture
def user_repo(student_user) -> AsyncMock:
    repo = AsyncMock(spec=UserRepository)
    repo.get_by_id.return_value = student_user
    repo.get_by_ids.return_value = [student_user]
    return repo


@pytest.fixture
def uow() -> AsyncMock:
    return AsyncMock(spec=UnitOfWork)
