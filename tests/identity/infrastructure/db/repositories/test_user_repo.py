from datetime import UTC, datetime, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy.exc import IntegrityError

from lumen.identity.domain.enums import Role
from lumen.shared.domain.ids import UserId


class TestSave:
    async def test_round_trips_a_new_user(self, users, make_stored_user):
        user = make_stored_user()

        await users.create(user)

        assert await users.get_by_id(user.id) == user

    async def test_round_trips_every_field(self, users, make_stored_user):
        user = make_stored_user()
        user.update_profile(
            full_name="Ada King",
            phone="+48221234567",
            bio="Mathematician",
            timezone=ZoneInfo("America/New_York"),
            locale="pl",
        )
        user.change_avatar(f"avatars/{user.id}/019273a4-0000-7000-8000-000000000001.png")
        user.record_login()
        user.change_password("second-hash")

        await users.create(user)
        loaded = await users.get_by_id(user.id)

        assert loaded.full_name == "Ada King"
        assert loaded.phone == "+48221234567"
        assert loaded.avatar_key == f"avatars/{user.id}/019273a4-0000-7000-8000-000000000001.png"
        assert loaded.bio == "Mathematician"
        assert loaded.timezone == ZoneInfo("America/New_York")
        assert loaded.locale == "pl"
        assert loaded.role == Role.TUTOR
        assert loaded.password_hash == "second-hash"
        assert loaded.last_login_at is not None

    async def test_updates_an_existing_user_instead_of_inserting(self, users, make_stored_user):
        user = make_stored_user()
        await users.create(user)

        user.update_profile("Ada King", None, None, user.timezone, user.locale)
        await users.update(user)

        assert (await users.get_by_id(user.id)).full_name == "Ada King"
        assert len(await users.get_by_ids([user.id])) == 1

    async def test_keeps_the_optional_fields_empty(self, users, make_stored_user):
        user = make_stored_user()

        await users.create(user)
        loaded = await users.get_by_id(user.id)

        assert loaded.phone is None
        assert loaded.avatar_key is None
        assert loaded.bio is None
        assert loaded.last_login_at is None
        assert loaded.deactivated_at is None

    async def test_starts_at_token_version_zero(self, users, make_stored_user):
        user = make_stored_user()

        await users.create(user)

        assert (await users.get_by_id(user.id)).token_version == 0

    async def test_persists_the_token_version_bumped_by_a_reset(self, users, make_stored_user):
        user = make_stored_user()
        await users.create(user)

        user.reset_password("second-hash")
        await users.update(user)
        loaded = await users.get_by_id(user.id)

        assert loaded.token_version == 1
        assert loaded.password_hash == "second-hash"

    async def test_stores_a_user_without_a_password(self, users, make_stored_user):
        user = make_stored_user()
        user.password_hash = None

        await users.create(user)

        assert not (await users.get_by_id(user.id)).has_password

    async def test_refuses_an_email_that_differs_only_by_case(self, users, make_stored_user):
        user = make_stored_user()
        await users.create(user)

        with pytest.raises(IntegrityError):
            await users.create(
                user.model_copy(update={"id": UserId(uuid4()), "email": "Tutor@Lumen.io"})
            )


class TestQueries:
    async def test_find_by_id_returns_nothing_for_an_unknown_user(self, users):
        assert await users.get_by_id(UserId(uuid4())) is None

    async def test_finds_a_user_for_update(self, users, make_stored_user):
        user = make_stored_user()
        await users.create(user)

        assert await users.get_for_update(user.id) == user

    async def test_find_for_update_returns_nothing_for_an_unknown_user(self, users):
        assert await users.get_for_update(UserId(uuid4())) is None

    async def test_finds_by_email(self, users, make_stored_user):
        user = make_stored_user()
        await users.create(user)

        assert await users.get_by_email("tutor@lumen.io") == user

    async def test_finds_by_email_in_any_case(self, users, make_stored_user):
        user = make_stored_user()
        await users.create(user)

        assert await users.get_by_email("Tutor@LUMEN.io") == user

    async def test_find_by_email_returns_nothing_for_an_unknown_address(self, users):
        assert await users.get_by_email("nobody@lumen.io") is None

    async def test_reports_an_existing_email(self, users, make_stored_user):
        await users.create(make_stored_user())

        assert await users.exists_by_email("tutor@lumen.io")
        assert not await users.exists_by_email("other@lumen.io")

    async def test_reports_an_existing_email_in_any_case(self, users, make_stored_user):
        await users.create(make_stored_user())

        assert await users.exists_by_email("TUTOR@lumen.io")

    async def test_finds_several_users_by_id(self, users, make_stored_user):
        first = make_stored_user("first@lumen.io")
        second = make_stored_user("second@lumen.io")
        await users.create(first)
        await users.create(second)

        found = await users.get_by_ids([first.id, second.id, UserId(uuid4())])

        assert {user.id for user in found} == {first.id, second.id}

    async def test_finds_no_users_for_an_empty_list(self, users):
        assert await users.get_by_ids([]) == []


class TestDelete:
    async def test_deletes_by_id(self, users, make_stored_user):
        user = make_stored_user()
        await users.create(user)

        await users.delete(user.id)

        assert await users.get_by_id(user.id) is None

    async def test_deletes_only_users_deactivated_before_the_cutoff(self, users, make_stored_user):
        old = make_stored_user("old@lumen.io")
        recent = make_stored_user("recent@lumen.io")
        active = make_stored_user("active@lumen.io")
        old.deactivate()
        old.deactivated_at = datetime.now(UTC) - timedelta(days=40)
        old.change_avatar("avatars/old/a.png")
        recent.deactivate()
        for user in (old, recent, active):
            await users.create(user)

        deleted = await users.delete_deactivated_before(datetime.now(UTC) - timedelta(days=30))

        assert deleted == ["avatars/old/a.png"]
        assert await users.get_by_id(old.id) is None
        assert await users.get_by_id(recent.id) is not None
        assert await users.get_by_id(active.id) is not None
