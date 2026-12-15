from datetime import UTC, datetime, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest

from lumen.core.errors import InvalidInputError, InvalidStateError
from lumen.identity.domain.entities import User
from lumen.identity.domain.entities.user import MAX_AVATAR_BYTES, avatar_mime_type
from lumen.identity.domain.enums import Role
from lumen.shared.domain.ids import UserId


def make_user(**overrides) -> User:
    defaults = {
        "email": "tutor@lumen.io",
        "password_hash": "hashed",
        "full_name": "Ada Lovelace",
        "role": Role.TUTOR,
    }
    return User(**(defaults | overrides))


class TestCreate:
    def test_generates_an_identifier(self):
        assert make_user().id != make_user().id

    def test_applies_the_default_localisation(self):
        user = make_user()

        assert user.timezone == ZoneInfo("Europe/Warsaw")
        assert user.locale == "en"

    def test_starts_active_with_no_login_recorded(self):
        user = make_user()

        assert user.is_active
        assert user.deactivated_at is None
        assert user.last_login_at is None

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
            phone="+48221234567",
            bio="Mathematician",
            timezone=ZoneInfo("UTC"),
            locale="pl",
        )

        assert user.full_name == "Ada King"
        assert user.phone == "+48221234567"
        assert user.timezone == ZoneInfo("UTC")
        assert user.locale == "pl"

    def test_clears_the_optional_fields(self):
        user = make_user()
        user.update_profile("Ada", "+48221234567", "bio", ZoneInfo("Europe/Warsaw"), "en")

        user.update_profile("Ada", None, None, ZoneInfo("Europe/Warsaw"), "en")

        assert user.phone is None
        assert user.bio is None

    def test_touches_the_update_timestamp(self):
        user = make_user()
        user.updated_at = datetime.now(UTC) - timedelta(hours=1)

        user.update_profile("Ada", None, None, ZoneInfo("Europe/Warsaw"), "en")

        assert user.updated_at > user.created_at


class TestChangePassword:
    def test_replaces_the_hash(self):
        user = make_user()

        user.change_password("new-hash")

        assert user.password_hash == "new-hash"

    def test_keeps_the_token_version(self):
        user = make_user()

        user.change_password("new-hash")

        assert user.token_version == 0


class TestResetPassword:
    def test_starts_at_token_version_zero(self):
        assert make_user().token_version == 0

    def test_replaces_the_hash(self):
        user = make_user()

        user.reset_password("new-hash")

        assert user.password_hash == "new-hash"

    def test_bumps_the_token_version_on_every_reset(self):
        user = make_user()

        user.reset_password("second-hash")
        user.reset_password("third-hash")

        assert user.token_version == 2

    def test_touches_the_update_timestamp(self):
        user = make_user()
        before = datetime.now(UTC) - timedelta(hours=1)
        user.updated_at = before

        user.reset_password("new-hash")

        assert user.updated_at > before

    def test_sets_a_password_on_an_account_without_one(self):
        user = make_user(password_hash=None)

        user.reset_password("new-hash")

        assert user.has_password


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


class TestAvatarPrefix:
    def test_keeps_avatars_under_the_users_id(self):
        user = make_user()

        assert user.avatar_prefix == f"avatars/{user.id}"


class TestAvatarMimeType:
    def test_normalises_case_and_parameters(self):
        assert avatar_mime_type("Image/PNG; charset=binary", 1024) == "image/png"

    def test_accepts_the_size_limit(self):
        assert avatar_mime_type("image/jpeg", MAX_AVATAR_BYTES) == "image/jpeg"

    @pytest.mark.parametrize(
        ("content_type", "size_bytes"),
        [("application/pdf", 1024), ("image/png", 0), ("image/png", MAX_AVATAR_BYTES + 1)],
    )
    def test_rejects_anything_but_a_small_image(self, content_type, size_bytes):
        with pytest.raises(InvalidInputError):
            avatar_mime_type(content_type, size_bytes)
