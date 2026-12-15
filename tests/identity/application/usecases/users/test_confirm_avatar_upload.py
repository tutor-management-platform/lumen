import pytest
from uuid6 import uuid7

from lumen.core.errors import InvalidInputError, InvalidStateError
from lumen.core.storage import ObjectInfo
from lumen.core.storage.models import build_key
from lumen.identity.application.dto.avatar import ConfirmAvatarUploadCommand
from lumen.identity.application.usecases.users import (
    ConfirmAvatarUploadUseCase,
    GetCurrentUserUseCase,
    GetUserProfileUseCase,
)


@pytest.fixture
def use_case(uow, user_repo, file_storage) -> ConfirmAvatarUploadUseCase:
    return ConfirmAvatarUploadUseCase(
        uow,
        user_repo,
        file_storage,
        GetUserProfileUseCase(GetCurrentUserUseCase(user_repo), file_storage),
    )


def uploaded(file_storage, user, content_type: str = "image/png", size: int = 1024) -> str:
    key = build_key(user.avatar_prefix, "me.png")
    file_storage.stored[key] = ObjectInfo(key=key, size_bytes=size, content_type=content_type)
    return key


class TestConfirmAvatarUpload:
    async def test_points_the_user_at_the_uploaded_avatar(
        self, use_case, user, user_repo, uow, file_storage
    ):
        key = uploaded(file_storage, user)

        profile = await use_case(user.id, ConfirmAvatarUploadCommand(key=key))

        assert user.avatar_key == key
        assert profile.photo_url == f"https://storage.test/{key}?signature=download"
        user_repo.update.assert_awaited_once_with(user)
        uow.commit.assert_awaited_once()

    async def test_deletes_the_replaced_avatar(self, use_case, user, file_storage):
        previous = uploaded(file_storage, user)
        user.change_avatar(previous)
        key = uploaded(file_storage, user)

        await use_case(user.id, ConfirmAvatarUploadCommand(key=key))

        assert file_storage.deleted == [previous]

    @pytest.mark.parametrize(
        "key",
        [
            lambda user: build_key(f"avatars/{uuid7()}", "me.png"),
            lambda user: build_key(f"materials/{user.id}", "me.png"),
            lambda user: f"{user.avatar_prefix}/../{uuid7()}.png",
            lambda user: f"{user.avatar_prefix}/avatar.png",
        ],
        ids=["another-user", "another-prefix", "traversal", "not-reserved-name"],
    )
    async def test_rejects_a_key_that_is_not_this_users_upload(self, use_case, user, key):
        with pytest.raises(InvalidInputError):
            await use_case(user.id, ConfirmAvatarUploadCommand(key=key(user)))

    async def test_rejects_a_key_that_was_never_uploaded(self, use_case, user):
        key = build_key(user.avatar_prefix, "me.png")

        with pytest.raises(InvalidStateError):
            await use_case(user.id, ConfirmAvatarUploadCommand(key=key))

    async def test_discards_an_upload_that_is_not_an_image(
        self, use_case, user, user_repo, file_storage
    ):
        key = uploaded(file_storage, user, content_type="application/pdf")

        with pytest.raises(InvalidInputError):
            await use_case(user.id, ConfirmAvatarUploadCommand(key=key))

        assert file_storage.deleted == [key]
        user_repo.update.assert_not_awaited()
