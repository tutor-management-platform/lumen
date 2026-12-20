from datetime import UTC, datetime, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy.exc import IntegrityError

from lumen.shared.domain.ids import UserId


class TestSave:
    @pytest.mark.parametrize("filled", [True, False], ids=["every-field", "optional-fields-empty"])
    async def test_round_trips_a_new_user(self, users, make_stored_user, filled):
        user = make_stored_user()
        if filled:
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
        else:
            user.password_hash = None

        await users.create(user)

        assert (await users.get_by_id(user.id)).model_dump() == user.model_dump()

    async def test_updates_an_existing_user_instead_of_inserting(self, users, make_stored_user):
        user = make_stored_user()
        await users.create(user)

        user.update_profile("Ada King", None, None, user.timezone, user.locale)
        user.reset_password("second-hash")
        await users.update(user)

        assert (await users.get_by_id(user.id)).model_dump() == user.model_dump()
        assert len(await users.get_by_ids([user.id])) == 1

    async def test_refuses_an_email_that_differs_only_by_case(self, users, make_stored_user):
        user = make_stored_user()
        await users.create(user)

        with pytest.raises(IntegrityError):
            await users.create(
                user.model_copy(update={"id": UserId(uuid4()), "email": "Tutor@Lumen.io"})
            )


class TestQueries:
    async def test_finds_a_user_for_update_and_nothing_for_an_unknown_id(
        self, users, make_stored_user
    ):
        user = make_stored_user()
        await users.create(user)

        assert await users.get_for_update(user.id) == user
        assert await users.get_for_update(UserId(uuid4())) is None
        assert await users.get_by_id(UserId(uuid4())) is None

    async def test_finds_by_email_in_any_case(self, users, make_stored_user):
        user = make_stored_user()
        await users.create(user)

        assert await users.get_by_email("Tutor@LUMEN.io") == user
        assert await users.get_by_email("nobody@lumen.io") is None

    async def test_reports_an_existing_email_in_any_case(self, users, make_stored_user):
        await users.create(make_stored_user())

        assert await users.exists_by_email("TUTOR@lumen.io")
        assert not await users.exists_by_email("other@lumen.io")

    async def test_finds_several_users_by_id(self, users, make_stored_user):
        first = make_stored_user("first@lumen.io")
        second = make_stored_user("second@lumen.io")
        await users.create(first)
        await users.create(second)

        found = await users.get_by_ids([first.id, second.id, UserId(uuid4())])

        assert {user.id for user in found} == {first.id, second.id}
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
