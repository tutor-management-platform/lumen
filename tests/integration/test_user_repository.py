from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest

from lumen.identity.domain.entities.tutor_profile import TutorProfile
from lumen.identity.domain.entities.user import User
from lumen.identity.domain.role import Role
from lumen.identity.infrastructure.repositories import (
    SqlAlchemyTutorProfileRepository,
    SqlAlchemyUserRepository,
)
from lumen.shared.domain.ids import UserId
from lumen.shared.domain.value_objects import LocaleCode, Money, PhoneNumber


@pytest.fixture
def users(session) -> SqlAlchemyUserRepository:
    return SqlAlchemyUserRepository(session)


@pytest.fixture
def profiles(session) -> SqlAlchemyTutorProfileRepository:
    return SqlAlchemyTutorProfileRepository(session)


def make_user(email: str = "tutor@lumen.io") -> User:
    return User.create(
        email=email, password_hash="hashed", full_name="Ada Lovelace", role=Role.TUTOR
    )


class TestSave:
    async def test_round_trips_a_new_user(self, users):
        user = make_user()

        await users.save(user)

        assert await users.find_by_id(user.id) == user

    async def test_round_trips_every_field(self, users):
        user = make_user()
        user.update_profile(
            full_name="Ada King",
            phone=PhoneNumber("+48221234567"),
            avatar_url="https://cdn.lumen.io/a.png",
            bio="Mathematician",
            timezone=ZoneInfo("America/New_York"),
            locale=LocaleCode("pl"),
        )
        user.record_login()
        user.change_password("second-hash")

        await users.save(user)
        loaded = await users.find_by_id(user.id)

        assert loaded.full_name == "Ada King"
        assert loaded.phone == PhoneNumber("+48221234567")
        assert loaded.avatar_url == "https://cdn.lumen.io/a.png"
        assert loaded.bio == "Mathematician"
        assert loaded.timezone == ZoneInfo("America/New_York")
        assert loaded.locale == LocaleCode("pl")
        assert loaded.role == Role.TUTOR
        assert loaded.password_hash == "second-hash"
        assert loaded.token_version == 1
        assert loaded.last_login_at is not None

    async def test_updates_an_existing_user_instead_of_inserting(self, users):
        user = make_user()
        await users.save(user)

        user.update_profile("Ada King", None, None, None, user.timezone, user.locale)
        await users.save(user)

        assert (await users.find_by_id(user.id)).full_name == "Ada King"
        assert len(await users.find_by_ids([user.id])) == 1

    async def test_keeps_the_optional_fields_empty(self, users):
        user = make_user()

        await users.save(user)
        loaded = await users.find_by_id(user.id)

        assert loaded.phone is None
        assert loaded.avatar_url is None
        assert loaded.bio is None
        assert loaded.last_login_at is None
        assert loaded.deactivated_at is None

    async def test_stores_a_user_without_a_password(self, users):
        user = make_user()
        user.password_hash = None

        await users.save(user)

        assert not (await users.find_by_id(user.id)).has_password


class TestQueries:
    async def test_find_by_id_returns_nothing_for_an_unknown_user(self, users):
        assert await users.find_by_id(UserId(uuid4())) is None

    async def test_finds_by_email(self, users):
        user = make_user()
        await users.save(user)

        assert await users.find_by_email("tutor@lumen.io") == user

    async def test_find_by_email_returns_nothing_for_an_unknown_address(self, users):
        assert await users.find_by_email("nobody@lumen.io") is None

    async def test_reports_an_existing_email(self, users):
        await users.save(make_user())

        assert await users.exists_by_email("tutor@lumen.io")
        assert not await users.exists_by_email("other@lumen.io")

    async def test_finds_several_users_by_id(self, users):
        first = make_user("first@lumen.io")
        second = make_user("second@lumen.io")
        await users.save(first)
        await users.save(second)

        found = await users.find_by_ids([first.id, second.id, UserId(uuid4())])

        assert {user.id for user in found} == {first.id, second.id}

    async def test_finds_no_users_for_an_empty_list(self, users):
        assert await users.find_by_ids([]) == []


class TestDelete:
    async def test_deletes_by_id(self, users):
        user = make_user()
        await users.save(user)

        await users.delete_by_id(user.id)

        assert await users.find_by_id(user.id) is None

    async def test_deletes_only_users_deactivated_before_the_cutoff(self, users):
        old = make_user("old@lumen.io")
        recent = make_user("recent@lumen.io")
        active = make_user("active@lumen.io")
        old.deactivate()
        old.deactivated_at = datetime.now(UTC) - timedelta(days=40)
        recent.deactivate()
        for user in (old, recent, active):
            await users.save(user)

        deleted = await users.delete_deactivated_before(datetime.now(UTC) - timedelta(days=30))

        assert deleted == 1
        assert await users.find_by_id(old.id) is None
        assert await users.find_by_id(recent.id) is not None
        assert await users.find_by_id(active.id) is not None


class TestTutorProfile:
    async def test_round_trips_a_profile_without_a_price(self, users, profiles):
        user = make_user()
        await users.save(user)
        profile = TutorProfile.create(user.id)

        await profiles.save(profile)

        assert (await profiles.find_by_user_id(user.id)).default_lesson_price is None

    async def test_round_trips_the_price_and_its_currency(self, users, profiles):
        user = make_user()
        await users.save(user)
        profile = TutorProfile.create(user.id)
        profile.update_pricing(Money(Decimal("150.00"), "EUR"))

        await profiles.save(profile)

        assert (await profiles.find_by_user_id(user.id)).default_lesson_price == Money(
            Decimal("150.00"), "EUR"
        )

    async def test_updates_an_existing_profile(self, users, profiles):
        user = make_user()
        await users.save(user)
        profile = TutorProfile.create(user.id)
        await profiles.save(profile)

        profile.update_pricing(Money(Decimal("200.00"), "PLN"))
        await profiles.save(profile)

        assert (await profiles.find_by_user_id(user.id)).default_lesson_price == Money(
            Decimal("200.00"), "PLN"
        )

    async def test_returns_nothing_for_an_unknown_user(self, profiles):
        assert await profiles.find_by_user_id(UserId(uuid4())) is None

    async def test_is_removed_together_with_its_user(self, users, profiles, session):
        user = make_user()
        await users.save(user)
        await profiles.save(TutorProfile.create(user.id))
        await session.commit()

        await users.delete_by_id(user.id)

        assert await profiles.find_by_user_id(user.id) is None
