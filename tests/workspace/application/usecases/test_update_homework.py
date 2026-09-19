from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from lumen.core.errors import ResourceNotFoundError
from lumen.workspace.application.dto.homework import UpdateHomeworkCommand
from lumen.workspace.application.use_cases.update_homework import UpdateHomeworkUseCase
from lumen.shared.domain.ids import HomeworkId, UserId, WorkspaceId


@pytest.fixture
def uow():
    return AsyncMock()


@pytest.fixture
def homework_repo():
    return AsyncMock()


@pytest.fixture
def workspace_repo():
    return AsyncMock()


@pytest.fixture
def use_case(homework_repo, workspace_repo, uow):
    return UpdateHomeworkUseCase(homework_repo, workspace_repo, uow)


async def test_update_homework_success(use_case, homework_repo, workspace_repo, uow):
    tutor_id = UserId(uuid4())
    homework_id = HomeworkId(uuid4())
    workspace_id = WorkspaceId(uuid4())

    homework_mock = AsyncMock()
    homework_mock.workspace_id = workspace_id
    homework_repo.get_by_id.return_value = homework_mock

    workspace_mock = AsyncMock()
    workspace_mock.tutor_id = tutor_id
    workspace_repo.get_by_id.return_value = workspace_mock

    command = UpdateHomeworkCommand(
        title="Updated title",
        description=None,
        due_date=None,
        status=None,
    )

    await use_case(tutor_id, homework_id, command)

    homework_repo.get_by_id.assert_called_once_with(homework_id)
    workspace_repo.get_by_id.assert_called_once_with(workspace_id)
    homework_mock.update.assert_called_once_with(
        title="Updated title",
        description=None,
        due_date=None,
        status=None,
    )
    homework_repo.update.assert_called_once_with(homework_mock)
    uow.commit.assert_called_once()


async def test_update_homework_not_found(use_case, homework_repo):
    tutor_id = UserId(uuid4())
    homework_id = HomeworkId(uuid4())

    homework_repo.get_by_id.return_value = None

    command = UpdateHomeworkCommand()

    with pytest.raises(ResourceNotFoundError) as exc:
        await use_case(tutor_id, homework_id, command)

    assert "Homework" in str(exc.value)


async def test_update_homework_wrong_owner(use_case, homework_repo, workspace_repo):
    tutor_id = UserId(uuid4())
    homework_id = HomeworkId(uuid4())
    workspace_id = WorkspaceId(uuid4())

    homework_mock = AsyncMock()
    homework_mock.workspace_id = workspace_id
    homework_repo.get_by_id.return_value = homework_mock

    workspace_mock = AsyncMock()
    workspace_mock.tutor_id = UserId(uuid4())  # Different owner
    workspace_repo.get_by_id.return_value = workspace_mock

    command = UpdateHomeworkCommand()

    with pytest.raises(ResourceNotFoundError):
        await use_case(tutor_id, homework_id, command)
