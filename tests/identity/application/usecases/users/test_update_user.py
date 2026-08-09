from zoneinfo import ZoneInfo

import pytest

from lumen.core.errors import ResourceNotFoundError
from lumen.identity.application.dto.user import UpdateUserCommand
from lumen.identity.application.usecases.users import UpdateUserUseCase
from lumen.identity.domain.enums import Role


@pytest.fixture
def use_case(uow, user_repo) -> UpdateUserUseCase:
    return UpdateUserUseCase(uow, user_repo)


class TestUpdateUser:
    async def test_writes_every_field_given(self, use_case, user_repo, user):
        command = UpdateUserCommand(
            full_name="Ada King",
            phone_number="+48221234567",
            avatar_url="https://cdn.lumen.io/ada.png",
            bio="Mathematician",
            timezone="America/New_York",
            locale="pl",
        )

        updated = await use_case.execute(user.id, command)

        assert updated.full_name == "Ada King"
        assert updated.phone == "+48221234567"
        assert updated.avatar_url == "https://cdn.lumen.io/ada.png"
        assert updated.bio == "Mathematician"
        assert updated.timezone == ZoneInfo("America/New_York")
        assert updated.locale == "pl"
        user_repo.update.assert_awaited_once_with(user)

    async def test_keeps_the_fields_left_out(self, use_case, user):
        user.update_profile(
            full_name="Ada Lovelace",
            phone="+48221234567",
            avatar_url="https://cdn.lumen.io/ada.png",
            bio="Mathematician",
            timezone=ZoneInfo("Europe/Warsaw"),
            locale="en",
        )

        updated = await use_case.execute(user.id, UpdateUserCommand(full_name="Ada King"))

        assert updated.full_name == "Ada King"
        assert updated.phone == "+48221234567"
        assert updated.avatar_url == "https://cdn.lumen.io/ada.png"
        assert updated.bio == "Mathematician"
        assert updated.timezone == ZoneInfo("Europe/Warsaw")
        assert updated.locale == "en"

    async def test_bumps_the_update_timestamp(self, use_case, user):
        before = user.updated_at

        updated = await use_case.execute(user.id, UpdateUserCommand(bio="Mathematician"))

        assert updated.updated_at > before

    async def test_leaves_the_email_and_role_alone(self, use_case, user):
        updated = await use_case.execute(user.id, UpdateUserCommand(full_name="Ada King"))

        assert updated.email == "tutor@lumen.io"
        assert updated.role is Role.TUTOR

    async def test_rejects_an_unknown_user(self, use_case, user_repo, user):
        user_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case.execute(user.id, UpdateUserCommand(full_name="Ada King"))

        user_repo.update.assert_not_awaited()

    @pytest.mark.parametrize(
        ("field", "value"),
        [
            ("full_name", ""),
            ("full_name", "x" * 151),
            ("phone_number", "not-a-phone"),
            ("avatar_url", "x" * 2049),
            ("bio", "x" * 1001),
            ("timezone", "Mars/Olympus"),
            ("locale", "english!"),
        ],
    )
    def test_rejects_an_invalid_field(self, field, value):
        with pytest.raises(ValueError, match=field):
            UpdateUserCommand(**{field: value})
