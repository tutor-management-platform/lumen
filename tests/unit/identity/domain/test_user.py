from datetime import UTC, datetime, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest

from lumen.core.errors import InvalidStateError
from lumen.identity.domain.entities.user import DEFAULT_LOCALE, DEFAULT_TIMEZONE, User
from lumen.identity.domain.role import Role
from lumen.shared.domain.ids import UserId
from lumen.shared.domain.value_objects import LocaleCode, PhoneNumber


def make_user(**overrides) -> User:
    defaults = {
        "email": "tutor@lumen.io",
        "password_hash": "hashed",
        "full_name": "Ada Lovelace",
        "role": Role.TUTOR,
    }
    return User.create(**(defaults | overrides))


class TestCreate:
    def test_generates_an_identifier(self):
        assert make_user().id != make_user().id

    def test_applies_the_default_localisation(self):
        user = make_user()

        assert user.timezone == DEFAULT_TIMEZONE
        assert user.locale == DEFAULT_LOCALE

    def test_starts_active_with_no_login_recorded(self):
        user = make_user()

        assert user.is_active
        assert user.deactivated_at is None
        assert user.last_login_at is None

    def test_starts_at_token_version_zero(self):
        assert make_user().token_version == 0

    def test_normalises_the_email(self):
        assert make_user(email="  Tutor@Lumen.IO  ").email == "tutor@lumen.io"

    def test_rejects_an_invalid_email(self):
        with pytest.raises(ValueError, match="email"):
            make_user(email="not-an-email")

    def test_oauth_user_has_no_password(self):
        assert not make_user(password_hash=None).has_password


class TestUpdateProfile:
    def test_replaces_every_field(self):
        user = make_user()

        user.update_profile(
            full_name="Ada King",
            phone=PhoneNumber("+48221234567"),
            avatar_url="https://cdn.lumen.io/a.png",
            bio="Mathematician",
            timezone=ZoneInfo("UTC"),
            locale=LocaleCode("pl"),
        )

        assert user.full_name == "Ada King"
        assert user.phone == PhoneNumber("+48221234567")
        assert user.timezone == ZoneInfo("UTC")
        assert user.locale == LocaleCode("pl")

    def test_clears_the_optional_fields(self):
        user = make_user()
        user.update_profile(
            "Ada", PhoneNumber("+48221234567"), "url", "bio", DEFAULT_TIMEZONE, DEFAULT_LOCALE
        )

        user.update_profile("Ada", None, None, None, DEFAULT_TIMEZONE, DEFAULT_LOCALE)

        assert user.phone is None
        assert user.avatar_url is None
        assert user.bio is None

    def test_touches_the_update_timestamp(self):
        user = make_user()
        user.updated_at = datetime.now(UTC) - timedelta(hours=1)

        user.update_profile("Ada", None, None, None, DEFAULT_TIMEZONE, DEFAULT_LOCALE)

        assert user.updated_at > user.created_at


class TestChangePassword:
    def test_replaces_the_hash(self):
        user = make_user()

        user.change_password("new-hash")

        assert user.password_hash == "new-hash"

    def test_bumps_the_token_version_to_revoke_refresh_tokens(self):
        user = make_user()

        user.change_password("new-hash")
        user.change_password("newer-hash")

        assert user.token_version == 2


class TestRecordLogin:
    def test_stores_the_moment_of_the_login(self):
        user = make_user()

        user.record_login()

        assert user.last_login_at is not None
        assert user.updated_at == user.last_login_at


class TestDeactivate:
    def test_marks_the_user_inactive(self):
        user = make_user()

        user.deactivate()

        assert not user.is_active
        assert user.deactivated_at is not None

    def test_rejects_a_second_deactivation(self):
        user = make_user()
        user.deactivate()

        with pytest.raises(InvalidStateError, match="already deactivated"):
            user.deactivate()


class TestReactivate:
    def test_clears_the_deactivation(self):
        user = make_user()
        user.deactivate()

        user.reactivate()

        assert user.is_active
        assert user.deactivated_at is None

    def test_rejects_reactivating_an_active_user(self):
        with pytest.raises(InvalidStateError, match="already active"):
            make_user().reactivate()


class TestEquality:
    def test_users_with_the_same_id_are_equal(self):
        user_id = UserId(uuid4())
        first = make_user()
        second = make_user(email="other@lumen.io")
        first.id = user_id
        second.id = user_id

        assert first == second
        assert len({first, second}) == 1

    def test_users_with_different_ids_are_not_equal(self):
        assert make_user() != make_user()

    def test_is_not_equal_to_another_type(self):
        assert make_user() != "not a user"
