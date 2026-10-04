from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from lumen.core.errors import ResourceNotFoundError
from lumen.shared.domain.ids import HomeworkId, WorkspaceId
from lumen.workspace.application.usecases.get_assigned_homework import GetAssignedHomeworkUseCase
from lumen.workspace.domain.interfaces.repositories import WorkspaceRepository
from lumen.workspace.domain.interfaces.repositories.homework_repo import HomeworkRepository


@pytest.fixture
def homework_repo(homework) -> AsyncMock:
    repo = AsyncMock(spec=HomeworkRepository)
    repo.get_by_id.return_value = homework
    return repo


@pytest.fixture
def workspace_repo(workspace_id) -> AsyncMock:
    repo = AsyncMock(spec=WorkspaceRepository)
    repo.get_workspace_ids_by_student.return_value = [workspace_id]
    return repo


@pytest.fixture
def use_case(homework_repo, workspace_repo) -> GetAssignedHomeworkUseCase:
    return GetAssignedHomeworkUseCase(homework_repo, workspace_repo)


async def test_returns_homework_of_a_workspace_the_student_belongs_to(
    use_case, homework, student_id
):
    assert await use_case(student_id, homework.id) == homework


async def test_hides_homework_of_another_workspace(use_case, workspace_repo, homework, student_id):
    workspace_repo.get_workspace_ids_by_student.return_value = [WorkspaceId(uuid4())]

    with pytest.raises(ResourceNotFoundError):
        await use_case(student_id, homework.id)


async def test_reports_missing_homework_the_same_way(use_case, homework_repo, student_id):
    homework_repo.get_by_id.return_value = None

    with pytest.raises(ResourceNotFoundError):
        await use_case(student_id, HomeworkId(uuid4()))
