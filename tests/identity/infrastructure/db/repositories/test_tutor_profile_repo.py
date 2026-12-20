from decimal import Decimal
from uuid import uuid4

import pytest

from lumen.identity.domain.entities import TutorProfile
from lumen.shared.domain.ids import UserId
from lumen.shared.domain.value_objects import Money


class TestTutorProfileRepository:
    @pytest.mark.parametrize(
        "price",
        [None, Money(amount=Decimal("150.00"), currency="EUR")],
        ids=["no-price", "priced"],
    )
    async def test_round_trips_the_price_and_its_currency(
        self, users, profiles, make_stored_user, price
    ):
        user = make_stored_user()
        await users.create(user)
        profile = TutorProfile(user_id=user.id)
        profile.update_pricing(price)

        await profiles.create(profile)

        assert (await profiles.get_by_user_id(user.id)).default_lesson_price == price

    async def test_updates_an_existing_profile(self, users, profiles, make_stored_user):
        user = make_stored_user()
        await users.create(user)
        profile = TutorProfile(user_id=user.id)
        await profiles.create(profile)

        profile.update_pricing(Money(amount=Decimal("200.00"), currency="PLN"))
        await profiles.update(profile)

        assert (await profiles.get_by_user_id(user.id)).default_lesson_price == Money(
            amount=Decimal("200.00"), currency="PLN"
        )

    async def test_returns_nothing_for_an_unknown_user(self, profiles):
        assert await profiles.get_by_user_id(UserId(uuid4())) is None

    async def test_is_removed_together_with_its_user(
        self, users, profiles, session, make_stored_user
    ):
        user = make_stored_user()
        await users.create(user)
        await profiles.create(TutorProfile(user_id=user.id))
        await session.commit()

        await users.delete(user.id)

        assert await profiles.get_by_user_id(user.id) is None
