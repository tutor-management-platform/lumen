from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest

from lumen.identity.domain.user import MAX_AVATAR_BYTES, TutorProfile, avatar_mime_type
from lumen.shared.domain.ids import UserId
from lumen.shared.domain.value_objects import Money
from lumen.shared.errors import InvalidInputError, InvalidStateError


# GIVEN a user without a password hash
# WHEN the user is asked for a password
# THEN there is none
def test_an_oauth_user_has_no_password(make_user):
    assert not make_user(password_hash=None).has_password


class TestUpdateProfile:
    # GIVEN a user with default values
    # WHEN the profile is updated twice, the second time without a phone number and a bio
    # THEN every field has the new value, and the two missing ones are cleared
    def test_replaces_every_field_and_clears_the_optional_ones(self, make_user):
        user = make_user()

        user.update_profile("Ada King", "+48221234567", "Mathematician", ZoneInfo("UTC"), "pl")

        assert (user.full_name, user.phone, user.bio, user.timezone, user.locale) == (
            "Ada King",
            "+48221234567",
            "Mathematician",
            ZoneInfo("UTC"),
            "pl",
        )

        user.update_profile("Ada", None, None, ZoneInfo("Europe/Warsaw"), "en")

        assert (user.phone, user.bio) == (None, None)

    # GIVEN a user last updated an hour ago
    # WHEN the profile is updated
    # THEN the update time moves forward
    def test_touches_the_update_timestamp(self, make_user):
        user = make_user()
        user.updated_at = datetime.now(UTC) - timedelta(hours=1)

        user.update_profile("Ada", None, None, ZoneInfo("Europe/Warsaw"), "en")

        assert user.updated_at > user.created_at


class TestChangePassword:
    # GIVEN a user with a password
    # WHEN the password is changed
    # THEN the new hash is stored and tokens of the earlier version are outdated
    def test_replaces_the_hash_and_bumps_the_token_version(self, make_user):
        user = make_user()

        user.change_password("new-hash")

        assert (user.password_hash, user.token_version) == ("new-hash", 1)

    # GIVEN a user who signed up without a password
    # WHEN a password is set twice
    # THEN the last hash is kept and each time counts as a new token version
    def test_sets_a_first_password_and_bumps_the_token_version_on_every_change(self, make_user):
        user = make_user(password_hash=None)

        user.change_password("second-hash")
        user.change_password("third-hash")

        assert (user.password_hash, user.token_version) == ("third-hash", 2)

    # GIVEN a user last updated an hour ago
    # WHEN the password is changed
    # THEN the update time moves forward
    def test_touches_the_update_timestamp(self, make_user):
        user = make_user()
        before = datetime.now(UTC) - timedelta(hours=1)
        user.updated_at = before

        user.change_password("new-hash")

        assert user.updated_at > before


class TestRevokeCredentials:
    # GIVEN an account with a password and tokens of its current version
    # WHEN its credentials are revoked
    # THEN no password opens it and its token version has moved on
    def test_leaves_no_password_and_outdates_the_tokens_issued_before(self, make_user):
        user = make_user(token_version=4)

        user.revoke_credentials()

        assert not user.has_password
        assert user.token_version == 5

    # GIVEN an account last updated an hour ago
    # WHEN its credentials are revoked
    # THEN the account counts as updated now
    def test_touches_the_update_timestamp(self, make_user):
        user = make_user()
        before = datetime.now(UTC) - timedelta(hours=1)
        user.updated_at = before

        user.revoke_credentials()

        assert user.updated_at > before


class TestRecordLogin:
    # GIVEN a user who has never logged in
    # WHEN a login is recorded
    # THEN the time of the login is set and is also the time of the update
    def test_stores_the_moment_of_the_login(self, make_user):
        user = make_user()

        user.record_login()

        assert user.last_login_at is not None
        assert user.updated_at == user.last_login_at


class TestDeactivate:
    # GIVEN an active user
    # WHEN the user is deactivated
    # THEN the user is inactive and has the time of the deactivation
    def test_marks_the_user_inactive(self, make_user):
        user = make_user()

        user.deactivate()

        assert not user.is_active
        assert user.deactivated_at is not None

    # GIVEN a deactivated user
    # WHEN the user is deactivated again
    # THEN the change is refused
    def test_rejects_a_second_deactivation(self, make_user):
        user = make_user()
        user.deactivate()

        with pytest.raises(InvalidStateError, match="already deactivated"):
            user.deactivate()


class TestReactivate:
    # GIVEN a deactivated user
    # WHEN the user is reactivated
    # THEN the user is active, and the time of the deactivation is cleared
    def test_clears_the_deactivation(self, make_user):
        user = make_user()
        user.deactivate()

        user.reactivate()

        assert user.is_active
        assert user.deactivated_at is None

    # GIVEN an active user
    # WHEN the user is reactivated
    # THEN the change is refused
    def test_rejects_reactivating_an_active_user(self, make_user):
        with pytest.raises(InvalidStateError, match="already active"):
            make_user().reactivate()


# GIVEN two users with one id and different addresses, and one more user
# WHEN they are compared
# THEN the first two are equal and have the same hash, and the other user is different
def test_users_compare_and_hash_by_id_only(make_user):
    first = make_user()
    second = make_user(email="other@lumen.io")
    second.id = first.id

    assert first == second
    assert len({first, second}) == 1
    assert first != make_user()
    assert first != "not a user"


class TestAvatarMimeType:
    # GIVEN an image type in mixed case with a parameter
    # WHEN it is checked
    # THEN the type is returned in lower case without the parameter
    def test_normalises_case_and_parameters(self):
        assert avatar_mime_type("Image/PNG; charset=binary", 1024) == "image/png"

    # GIVEN an image of exactly the largest allowed size
    # WHEN it is checked
    # THEN it is accepted
    def test_accepts_the_size_limit(self):
        assert avatar_mime_type("image/jpeg", MAX_AVATAR_BYTES) == "image/jpeg"

    # GIVEN a file that is not an image, is empty or is too large
    # WHEN it is checked
    # THEN it is refused
    @pytest.mark.parametrize(
        ("content_type", "size_bytes"),
        [("application/pdf", 1024), ("image/png", 0), ("image/png", MAX_AVATAR_BYTES + 1)],
        ids=["not-an-image", "empty", "too-large"],
    )
    def test_rejects_anything_but_a_small_image(self, content_type, size_bytes):
        with pytest.raises(InvalidInputError):
            avatar_mime_type(content_type, size_bytes)


# GIVEN a tutor profile without a default price
# WHEN a price is set and then removed
# THEN the profile has the price and then has none
def test_sets_and_clears_the_default_price():
    profile = TutorProfile(user_id=UserId(uuid4()))

    profile.update_pricing(Money(amount=Decimal("150.00"), currency="PLN"))

    assert profile.default_lesson_price == Money(amount=Decimal("150.00"), currency="PLN")

    profile.update_pricing(None)

    assert profile.default_lesson_price is None


# GIVEN two profiles of one user with different prices and one profile of another user
# WHEN they are compared
# THEN the first two are equal and have the same hash, and the other profile is different
def test_profiles_compare_and_hash_by_user():
    user_id = UserId(uuid4())
    first = TutorProfile(user_id=user_id)
    second = TutorProfile(user_id=user_id)
    second.update_pricing(Money(amount=Decimal("1.00"), currency="EUR"))

    assert first == second
    assert len({first, second}) == 1
    assert first != TutorProfile(user_id=UserId(uuid4()))
    assert first != "not a profile"
