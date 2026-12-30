from unittest.mock import ANY, AsyncMock

import pytest
from uuid6 import uuid7

from lumen.core.outbox import Outbox
from lumen.core.storage import ObjectInfo
from lumen.core.storage.objects import build_key
from lumen.core.storage.outbox import DeleteStoredFile
from lumen.identity.application.avatars import (
    ConfirmAvatarUploadCommand,
    ConfirmAvatarUploadUseCase,
    DeleteAvatarUseCase,
    ReserveAvatarUploadCommand,
    ReserveAvatarUploadUseCase,
)
from lumen.identity.application.users import GetCurrentUserUseCase, GetUserProfileUseCase
from lumen.shared.errors import InvalidInputError, InvalidStateError, ResourceNotFoundError


@pytest.fixture
def user_repo(user_repo, user) -> AsyncMock:
    user_repo.get_by_id.return_value = user
    return user_repo


@pytest.fixture
def outbox() -> AsyncMock:
    return AsyncMock(spec=Outbox)


def command(**overrides) -> ReserveAvatarUploadCommand:
    fields = {"mime_type": "image/png", "file_size_bytes": 1024}
    return ReserveAvatarUploadCommand(**fields | overrides)


class TestReserveAvatarUpload:
    @pytest.fixture
    def use_case(self, user_repo, file_storage) -> ReserveAvatarUploadUseCase:
        return ReserveAvatarUploadUseCase(user_repo, file_storage)

    # GIVEN an image of an allowed type
    # WHEN the user reserves an upload for it
    # THEN the key is in the folder of this user and has the extension of the type
    @pytest.mark.parametrize(
        ("mime_type", "extension"), [("image/png", ".png"), ("image/jpeg", ".jpg")], ids=str
    )
    async def test_reserves_a_key_under_the_users_avatar_prefix_with_the_verified_extension(
        self, use_case, user, mime_type, extension
    ):
        upload = await use_case(user.id, command(mime_type=mime_type))

        assert upload.key.startswith(f"avatars/{user.id}/")
        assert upload.key.endswith(extension)

    # GIVEN a content type in mixed case
    # WHEN the user reserves an upload with it
    # THEN the link is signed for the type in lower case
    async def test_signs_the_normalised_content_type(self, use_case, user):
        upload = await use_case(user.id, command(mime_type="Image/PNG"))

        assert upload.required_headers["Content-Type"] == "image/png"

    # GIVEN a file that is not an image
    # WHEN the user reserves an upload for it
    # THEN the type is refused
    async def test_rejects_a_non_image(self, use_case, user):
        with pytest.raises(InvalidInputError):
            await use_case(user.id, command(mime_type="application/pdf"))

    # GIVEN a user who no longer exists
    # WHEN an upload is reserved
    # THEN the user is reported as not found
    async def test_rejects_an_unknown_user(self, use_case, user_repo, user):
        user_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(user.id, command())


def uploaded(file_storage, user, content_type: str = "image/png", size: int = 1024) -> str:
    key = build_key(user.avatar_prefix, "me.png")
    file_storage.stored[key] = ObjectInfo(key=key, size_bytes=size, content_type=content_type)
    return key


class TestConfirmAvatarUpload:
    @pytest.fixture
    def use_case(self, uow, user_repo, file_storage, outbox) -> ConfirmAvatarUploadUseCase:
        return ConfirmAvatarUploadUseCase(
            uow,
            user_repo,
            file_storage,
            outbox,
            GetUserProfileUseCase(GetCurrentUserUseCase(user_repo), file_storage),
        )

    # GIVEN an image that the user has uploaded
    # WHEN the user confirms the upload
    # THEN the image is the avatar of the user, the profile has a link to it, and no file is deleted
    async def test_points_the_user_at_the_uploaded_avatar(
        self, use_case, user, user_repo, uow, file_storage, outbox
    ):
        key = uploaded(file_storage, user)

        profile = await use_case(user.id, ConfirmAvatarUploadCommand(key=key))

        assert user.avatar_key == key
        assert profile.photo_url == f"https://storage.test/{key}?signature=download"
        user_repo.update.assert_awaited_once_with(user)
        uow.commit.assert_awaited_once()
        outbox.enqueue.assert_not_awaited()

    # GIVEN a user with an avatar and a newly uploaded image
    # WHEN the user confirms the upload
    # THEN the commit also saves the request to delete the file of the old avatar
    async def test_asks_to_delete_the_replaced_avatar(
        self, use_case, user, uow, file_storage, outbox
    ):
        previous = uploaded(file_storage, user)
        user.change_avatar(previous)
        key = uploaded(file_storage, user)
        uow.commit.side_effect = lambda: outbox.enqueue.assert_awaited_once_with(
            ANY, DeleteStoredFile(key=previous)
        )

        await use_case(user.id, ConfirmAvatarUploadCommand(key=key))

        uow.commit.assert_awaited_once()

    # GIVEN a user whose avatar is already the uploaded image
    # WHEN the user confirms the same upload again
    # THEN its file is not deleted
    async def test_keeps_the_file_of_an_upload_confirmed_twice(
        self, use_case, user, file_storage, outbox
    ):
        key = uploaded(file_storage, user)
        user.change_avatar(key)

        await use_case(user.id, ConfirmAvatarUploadCommand(key=key))

        outbox.enqueue.assert_not_awaited()

    # GIVEN a key that belongs to another user, another folder or was never reserved
    # WHEN the user confirms an upload with it
    # THEN the key is refused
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

    # GIVEN a reserved key without an uploaded file
    # WHEN the user confirms the upload
    # THEN the request is refused
    async def test_rejects_a_key_that_was_never_uploaded(self, use_case, user):
        key = build_key(user.avatar_prefix, "me.png")

        with pytest.raises(InvalidStateError):
            await use_case(user.id, ConfirmAvatarUploadCommand(key=key))

    # GIVEN an uploaded file that is not an image
    # WHEN the user confirms the upload
    # THEN it is refused, the request to delete the file is saved, and the user does not change
    async def test_discards_an_upload_that_is_not_an_image(
        self, use_case, user, user_repo, uow, file_storage, outbox
    ):
        key = uploaded(file_storage, user, content_type="application/pdf")
        uow.commit.side_effect = lambda: outbox.enqueue.assert_awaited_once_with(
            ANY, DeleteStoredFile(key=key)
        )

        with pytest.raises(InvalidInputError):
            await use_case(user.id, ConfirmAvatarUploadCommand(key=key))

        uow.commit.assert_awaited_once()
        user_repo.update.assert_not_awaited()


class TestDeleteAvatar:
    @pytest.fixture
    def use_case(self, uow, user_repo, outbox) -> DeleteAvatarUseCase:
        return DeleteAvatarUseCase(uow, user_repo, outbox)

    # GIVEN a user with an avatar
    # WHEN the user deletes it
    # THEN the user has no avatar, and the same commit saves the request to delete its file
    async def test_clears_the_avatar_and_asks_to_delete_the_file(
        self, use_case, user, user_repo, uow, outbox
    ):
        user.change_avatar(f"avatars/{user.id}/old.png")
        uow.commit.side_effect = lambda: outbox.enqueue.assert_awaited_once_with(
            ANY, DeleteStoredFile(key=f"avatars/{user.id}/old.png")
        )

        await use_case(user.id)

        assert user.avatar_key is None
        user_repo.update.assert_awaited_once_with(user)
        uow.commit.assert_awaited_once()

    # GIVEN a user without an avatar
    # WHEN the user deletes it
    # THEN nothing is stored or deleted
    async def test_does_nothing_without_an_avatar(self, use_case, user, user_repo, outbox):
        await use_case(user.id)

        user_repo.update.assert_not_awaited()
        outbox.enqueue.assert_not_awaited()
