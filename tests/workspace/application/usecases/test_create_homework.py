from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from lumen.core.errors import AccessDeniedError, ResourceNotFoundError
from lumen.workspace.application.dto.homework import CreateHomeworkCommand
from lumen.workspace.application.use_cases.create_homework import CreateHomeworkUseCase
from lumen.shared.domain.ids import UserId, WorkspaceId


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
    return CreateHomeworkUseCase(homework_repo, workspace_repo, uow)


async def test_create_homework_success(use_case, workspace_repo, homework_repo, uow):
    tutor_id = UserId(uuid4())
    workspace_id = WorkspaceId(uuid4())

    workspace_mock = AsyncMock()
    workspace_mock.tutor_id = tutor_id
    workspace_repo.get_by_id.return_value = workspace_mock

    command = CreateHomeworkCommand(
        workspace_id=workspace_id,
        title="Test title",
        description="Test desc",
        due_date=None,
    )

    homework = await use_case(tutor_id, command)

    workspace_repo.get_by_id.assert_called_once_with(workspace_id)
    homework_repo.save.assert_called_once_with(homework)
    uow.commit.assert_called_once()

    assert homework.title == "Test title"
    assert homework.description == "Test desc"
    assert homework.workspace_id == workspace_id


async def test_create_homework_workspace_not_found(use_case, workspace_repo):
    tutor_id = UserId(uuid4())
    workspace_id = WorkspaceId(uuid4())

    workspace_repo.get_by_id.return_value = None

    command = CreateHomeworkCommand(
        workspace_id=workspace_id,
        title="Test title",
        description="Test desc",
        due_date=None,
    )

    with pytest.raises(AccessDeniedError) as exc:
        await use_case(tutor_id, command)

    assert "Workspace not found or doesn't belong to the tutor" in str(exc.value)


async def test_create_homework_wrong_owner(use_case, workspace_repo):
    tutor_id = UserId(uuid4())
    workspace_id = WorkspaceId(uuid4())

    workspace_mock = AsyncMock()
    workspace_mock.tutor_id = UserId(uuid4())  # Different owner
    workspace_repo.get_by_id.return_value = workspace_mock

    command = CreateHomeworkCommand(
        workspace_id=workspace_id,
        title="Test title",
        description="Test desc",
        due_date=None,
    )

    with pytest.raises(AccessDeniedError):
        await use_case(tutor_id, command)
