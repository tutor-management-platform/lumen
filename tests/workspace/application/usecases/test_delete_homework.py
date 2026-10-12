from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from lumen.core.errors import ResourceNotFoundError, StorageUnavailableError
from lumen.core.storage import FileStorage
from lumen.shared.domain.ids import HomeworkId, UserId, WorkspaceId
from lumen.workspace.application.usecases.delete_homework import DeleteHomeworkUseCase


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
def storage():
    storage = AsyncMock(spec=FileStorage)
    storage.list_object_keys.return_value = []
    return storage


@pytest.fixture
def use_case(homework_repo, workspace_repo, uow, storage):
    return DeleteHomeworkUseCase(homework_repo, workspace_repo, uow, storage)


@pytest.fixture
def owned_homework(homework_repo, workspace_repo):
    tutor_id = UserId(uuid4())
    homework_mock = AsyncMock()
    homework_mock.id = HomeworkId(uuid4())
    homework_mock.workspace_id = WorkspaceId(uuid4())
    homework_repo.get_by_id.return_value = homework_mock
    workspace_mock = AsyncMock()
    workspace_mock.tutor_id = tutor_id
    workspace_repo.get_by_id.return_value = workspace_mock
    return tutor_id, homework_mock.id


async def test_delete_homework_success(use_case, homework_repo, workspace_repo, uow):
    tutor_id = UserId(uuid4())
    homework_id = HomeworkId(uuid4())
    workspace_id = WorkspaceId(uuid4())

    homework_mock = AsyncMock()
    homework_mock.id = homework_id
    homework_mock.workspace_id = workspace_id
    homework_repo.get_by_id.return_value = homework_mock

    workspace_mock = AsyncMock()
    workspace_mock.tutor_id = tutor_id
    workspace_repo.get_by_id.return_value = workspace_mock

    await use_case(tutor_id, homework_id)

    homework_repo.get_by_id.assert_called_once_with(homework_id)
    workspace_repo.get_by_id.assert_called_once_with(workspace_id)
    homework_repo.delete.assert_called_once_with(homework_id)
    uow.commit.assert_called_once()


async def test_delete_homework_not_found(use_case, homework_repo):
    tutor_id = UserId(uuid4())
    homework_id = HomeworkId(uuid4())

    homework_repo.get_by_id.return_value = None

    with pytest.raises(ResourceNotFoundError):
        await use_case(tutor_id, homework_id)


async def test_delete_homework_wrong_owner(use_case, homework_repo, workspace_repo):
    tutor_id = UserId(uuid4())
    homework_id = HomeworkId(uuid4())
    workspace_id = WorkspaceId(uuid4())

    homework_mock = AsyncMock()
    homework_mock.id = homework_id
    homework_mock.workspace_id = workspace_id
    homework_repo.get_by_id.return_value = homework_mock

    workspace_mock = AsyncMock()
    workspace_mock.tutor_id = UserId(uuid4())  # Different owner
    workspace_repo.get_by_id.return_value = workspace_mock

    with pytest.raises(ResourceNotFoundError):
        await use_case(tutor_id, homework_id)


async def test_delete_homework_removes_its_files(use_case, storage, uow, owned_homework):
    tutor_id, homework_id = owned_homework
    storage.list_object_keys.return_value = ["homeworks/x/a.pdf", "homeworks/x/b.pdf"]

    await use_case(tutor_id, homework_id)

    storage.list_object_keys.assert_awaited_once_with(f"homeworks/{homework_id}")
    assert [call.args[0] for call in storage.delete_object.await_args_list] == [
        "homeworks/x/a.pdf",
        "homeworks/x/b.pdf",
    ]
    uow.commit.assert_awaited_once()


async def test_delete_homework_survives_a_storage_outage(use_case, storage, uow, owned_homework):
    tutor_id, homework_id = owned_homework
    storage.list_object_keys.side_effect = StorageUnavailableError("down")

    await use_case(tutor_id, homework_id)

    uow.commit.assert_awaited_once()


async def test_delete_homework_leaves_storage_alone_for_a_foreign_homework(
    use_case, storage, workspace_repo, owned_homework
):
    tutor_id, homework_id = owned_homework
    workspace_repo.get_by_id.return_value.tutor_id = UserId(uuid4())

    with pytest.raises(ResourceNotFoundError):
        await use_case(tutor_id, homework_id)
    storage.list_object_keys.assert_not_awaited()
