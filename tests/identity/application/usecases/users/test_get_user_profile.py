from unittest.mock import AsyncMock

import pytest

from lumen.core.errors import ResourceNotFoundError, StorageUnavailableError
from lumen.core.storage import FileStorage
from lumen.identity.application.usecases.users import GetCurrentUserUseCase, GetUserProfileUseCase


@pytest.fixture
def use_case(user_repo, file_storage) -> GetUserProfileUseCase:
    return GetUserProfileUseCase(GetCurrentUserUseCase(user_repo), file_storage)


class TestGetUserProfile:
    async def test_returns_the_profile_of_the_user(self, use_case, user):
        profile = await use_case(user.id)

        assert profile.id == user.id
        assert profile.email == user.email
        assert profile.photo_url is None

    async def test_says_the_user_has_a_password(self, use_case, user):
        assert (await use_case(user.id)).has_password is True

    async def test_says_a_google_only_user_has_no_password(self, use_case, user_repo, make_user):
        google_user = make_user(password_hash=None)
        user_repo.get_by_id.return_value = google_user

        assert (await use_case(google_user.id)).has_password is False

    async def test_rejects_an_unknown_user(self, use_case, user_repo, user):
        user_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError, match=str(user.id)):
            await use_case(user.id)

    async def test_signs_an_inline_link_to_the_avatar(self, user_repo, user):
        storage = AsyncMock(spec=FileStorage)
        storage.generate_presigned_download_url.return_value = "https://storage.test/a"
        user.change_avatar(f"{user.avatar_prefix}/019273a4.png")

        profile = await GetUserProfileUseCase(GetCurrentUserUseCase(user_repo), storage)(user.id)

        assert profile.photo_url == "https://storage.test/a"
        storage.generate_presigned_download_url.assert_awaited_once_with(
            f"{user.avatar_prefix}/019273a4.png", "019273a4.png", inline=True
        )

    @pytest.mark.parametrize(
        "error", [ResourceNotFoundError("File", "k"), StorageUnavailableError("down")]
    )
    async def test_has_no_photo_when_the_link_cannot_be_signed(self, user_repo, user, error):
        storage = AsyncMock(spec=FileStorage)
        storage.generate_presigned_download_url.side_effect = error
        user.change_avatar(f"{user.avatar_prefix}/019273a4.png")

        assert (
            await GetUserProfileUseCase(GetCurrentUserUseCase(user_repo), storage)(user.id)
        ).photo_url is None
