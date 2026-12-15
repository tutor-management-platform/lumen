import pytest

from lumen.identity.application.usecases.users import DeleteAvatarUseCase


@pytest.fixture
def use_case(uow, user_repo, file_storage) -> DeleteAvatarUseCase:
    return DeleteAvatarUseCase(uow, user_repo, file_storage)


class TestDeleteAvatar:
    async def test_clears_the_avatar_and_removes_the_file(
        self, use_case, user, user_repo, uow, file_storage
    ):
        user.change_avatar(f"avatars/{user.id}/old.png")

        await use_case(user.id)

        assert user.avatar_key is None
        user_repo.update.assert_awaited_once_with(user)
        uow.commit.assert_awaited_once()
        assert file_storage.deleted == [f"avatars/{user.id}/old.png"]

    async def test_does_nothing_without_an_avatar(self, use_case, user, user_repo, file_storage):
        await use_case(user.id)

        user_repo.update.assert_not_awaited()
        assert file_storage.deleted == []
