from zoneinfo import ZoneInfo

import pytest

from lumen.core.errors import ResourceNotFoundError
from lumen.identity.application.dto.user import UpdateUserCommand
from lumen.identity.application.usecases.users import (
    GetCurrentUserUseCase,
    GetUserProfileUseCase,
    UpdateUserUseCase,
)


@pytest.fixture
def use_case(uow, user_repo, file_storage) -> UpdateUserUseCase:
    return UpdateUserUseCase(
        uow, user_repo, GetUserProfileUseCase(GetCurrentUserUseCase(user_repo), file_storage)
    )


class TestUpdateUser:
    async def test_writes_every_field_given(self, use_case, user_repo, user):
        command = UpdateUserCommand(
            full_name="Ada King",
            phone_number="+48221234567",
            bio="Mathematician",
            timezone="America/New_York",
            locale="pl",
        )

        updated = await use_case(user.id, command)

        assert (
            updated.full_name,
            updated.phone,
            updated.bio,
            updated.timezone,
            updated.locale,
        ) == ("Ada King", "+48221234567", "Mathematician", ZoneInfo("America/New_York"), "pl")
        user_repo.update.assert_awaited_once_with(user)

    async def test_keeps_the_fields_left_out(self, use_case, user):
        user.update_profile(
            full_name="Ada Lovelace",
            phone="+48221234567",
            bio="Mathematician",
            timezone=ZoneInfo("Europe/Warsaw"),
            locale="en",
        )

        updated = await use_case(user.id, UpdateUserCommand(full_name="Ada King"))

        assert (
            updated.full_name,
            updated.phone,
            updated.bio,
            updated.timezone,
            updated.locale,
        ) == ("Ada King", "+48221234567", "Mathematician", ZoneInfo("Europe/Warsaw"), "en")

    async def test_clears_the_phone_and_bio_sent_as_null(self, use_case, user):
        user.update_profile(
            full_name="Ada Lovelace",
            phone="+48221234567",
            bio="Mathematician",
            timezone=ZoneInfo("Europe/Warsaw"),
            locale="en",
        )

        updated = await use_case(user.id, UpdateUserCommand(phone_number=None, bio=None))

        assert (updated.phone, updated.bio, updated.full_name) == (None, None, "Ada Lovelace")

    async def test_rejects_an_unknown_user(self, use_case, user_repo, user):
        user_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(user.id, UpdateUserCommand(full_name="Ada King"))

        user_repo.update.assert_not_awaited()

    @pytest.mark.parametrize(
        ("field", "value"),
        [
            ("full_name", ""),
            ("full_name", "x" * 151),
            ("bio", "x" * 1001),
            ("locale", "english!"),
        ],
        ids=["name-empty", "name-too-long", "bio-too-long", "locale-unknown"],
    )
    def test_rejects_an_invalid_field(self, field, value):
        with pytest.raises(ValueError, match=field):
            UpdateUserCommand(**{field: value})
