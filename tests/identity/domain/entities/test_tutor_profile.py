from decimal import Decimal
from uuid import uuid4

from lumen.identity.domain.entities import TutorProfile
from lumen.shared.domain.ids import UserId
from lumen.shared.domain.value_objects import Money


class TestCreate:
    def test_starts_without_a_price(self):
        profile = TutorProfile(user_id=UserId(uuid4()))

        assert profile.default_lesson_price is None

    def test_keeps_the_user_it_belongs_to(self):
        user_id = UserId(uuid4())

        assert TutorProfile(user_id=user_id).user_id == user_id


class TestUpdatePricing:
    def test_sets_the_price(self):
        profile = TutorProfile(user_id=UserId(uuid4()))

        profile.update_pricing(Money(amount=Decimal("150.00"), currency="PLN"))

        assert profile.default_lesson_price == Money(amount=Decimal("150.00"), currency="PLN")

    def test_clears_the_price(self):
        profile = TutorProfile(user_id=UserId(uuid4()))
        profile.update_pricing(Money(amount=Decimal("150.00"), currency="PLN"))

        profile.update_pricing(None)

        assert profile.default_lesson_price is None


class TestEquality:
    def test_profiles_of_the_same_user_are_equal(self):
        user_id = UserId(uuid4())
        first = TutorProfile(user_id=user_id)
        second = TutorProfile(user_id=user_id)
        second.update_pricing(Money(amount=Decimal("1.00"), currency="EUR"))

        assert first == second
        assert len({first, second}) == 1

    def test_profiles_of_different_users_are_not_equal(self):
        assert TutorProfile(user_id=UserId(uuid4())) != TutorProfile(user_id=UserId(uuid4()))
