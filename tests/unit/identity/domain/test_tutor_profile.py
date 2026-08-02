from decimal import Decimal
from uuid import uuid4

from lumen.identity.domain.entities.tutor_profile import TutorProfile
from lumen.shared.domain.ids import UserId
from lumen.shared.domain.value_objects import Money


class TestCreate:
    def test_starts_without_a_price(self):
        profile = TutorProfile.create(UserId(uuid4()))

        assert profile.default_lesson_price is None

    def test_keeps_the_user_it_belongs_to(self):
        user_id = UserId(uuid4())

        assert TutorProfile.create(user_id).user_id == user_id


class TestUpdatePricing:
    def test_sets_the_price(self):
        profile = TutorProfile.create(UserId(uuid4()))

        profile.update_pricing(Money(Decimal("150.00"), "PLN"))

        assert profile.default_lesson_price == Money(Decimal("150.00"), "PLN")

    def test_clears_the_price(self):
        profile = TutorProfile.create(UserId(uuid4()))
        profile.update_pricing(Money(Decimal("150.00"), "PLN"))

        profile.update_pricing(None)

        assert profile.default_lesson_price is None


class TestEquality:
    def test_profiles_of_the_same_user_are_equal(self):
        user_id = UserId(uuid4())
        first = TutorProfile.create(user_id)
        second = TutorProfile.create(user_id)
        second.update_pricing(Money(Decimal("1.00"), "EUR"))

        assert first == second
        assert len({first, second}) == 1

    def test_profiles_of_different_users_are_not_equal(self):
        assert TutorProfile.create(UserId(uuid4())) != TutorProfile.create(UserId(uuid4()))
