import pytest

from lumen.core.errors import ResourceNotFoundError, StorageUnavailableError
from lumen.workspace.application.usecases.delete_homework import DeleteHomeworkUseCase


@pytest.fixture
def use_case(homework_repo, workspace_repo, uow, storage) -> DeleteHomeworkUseCase:
    return DeleteHomeworkUseCase(homework_repo, workspace_repo, uow, storage)


class TestDeleteHomework:
    async def test_deletes_the_homework_and_its_files(
        self, use_case, homework_repo, uow, storage, homework, tutor_id
    ):
        storage.list_object_keys.return_value = ["homeworks/x/a.pdf", "homeworks/x/b.pdf"]

        await use_case(tutor_id, homework.id)

        homework_repo.delete.assert_awaited_once_with(homework.id)
        uow.commit.assert_awaited_once()
        storage.list_object_keys.assert_awaited_once_with(f"homeworks/{homework.id}")
        assert [call.args[0] for call in storage.delete_object.await_args_list] == [
            "homeworks/x/a.pdf",
            "homeworks/x/b.pdf",
        ]

    async def test_survives_a_storage_outage(
        self, use_case, homework_repo, uow, storage, homework, tutor_id
    ):
        storage.list_object_keys.side_effect = StorageUnavailableError("down")

        await use_case(tutor_id, homework.id)

        homework_repo.delete.assert_awaited_once_with(homework.id)
        uow.commit.assert_awaited_once()

    @pytest.mark.parametrize("owner", ["missing", "foreign"])
    async def test_leaves_a_homework_the_tutor_does_not_own(
        self, use_case, homework_repo, uow, storage, homework, tutor_id, other_tutor_id, owner
    ):
        if owner == "missing":
            homework_repo.get_by_id.return_value = None
        caller = tutor_id if owner == "missing" else other_tutor_id

        with pytest.raises(ResourceNotFoundError):
            await use_case(caller, homework.id)

        homework_repo.delete.assert_not_awaited()
        uow.commit.assert_not_awaited()
        storage.list_object_keys.assert_not_awaited()
