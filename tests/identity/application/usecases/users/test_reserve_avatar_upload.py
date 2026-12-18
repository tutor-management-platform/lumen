import pytest

from lumen.core.errors import InvalidInputError, ResourceNotFoundError
from lumen.identity.application.dto.avatar import ReserveAvatarUploadCommand
from lumen.identity.application.usecases.users import ReserveAvatarUploadUseCase
from lumen.identity.domain.entities.user import MAX_AVATAR_BYTES


@pytest.fixture
def use_case(user_repo, file_storage) -> ReserveAvatarUploadUseCase:
    return ReserveAvatarUploadUseCase(user_repo, file_storage)


def command(**overrides) -> ReserveAvatarUploadCommand:
    fields = {"mime_type": "image/png", "file_size_bytes": 1024}
    return ReserveAvatarUploadCommand(**fields | overrides)


class TestReserveAvatarUpload:
    async def test_reserves_a_key_under_the_users_avatar_prefix(self, use_case, user):
        upload = await use_case(user.id, command())

        assert upload.key.startswith(f"avatars/{user.id}/")
        assert upload.key.endswith(".png")

    async def test_takes_the_extension_from_the_verified_type(self, use_case, user):
        upload = await use_case(user.id, command(mime_type="image/jpeg"))

        assert upload.key.endswith(".jpg")

    async def test_signs_the_normalised_content_type(self, use_case, user):
        upload = await use_case(user.id, command(mime_type="Image/PNG"))

        assert upload.required_headers["Content-Type"] == "image/png"

    async def test_rejects_a_non_image(self, use_case, user):
        with pytest.raises(InvalidInputError):
            await use_case(user.id, command(mime_type="application/pdf"))

    async def test_rejects_a_file_over_the_limit(self, use_case, user):
        with pytest.raises(InvalidInputError):
            await use_case(user.id, command(file_size_bytes=MAX_AVATAR_BYTES + 1))

    async def test_rejects_an_unknown_user(self, use_case, user_repo, user):
        user_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(user.id, command())
