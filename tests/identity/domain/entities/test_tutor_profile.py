from decimal import Decimal
from uuid import uuid4

from lumen.identity.domain.entities import TutorProfile
from lumen.shared.domain.ids import UserId
from lumen.shared.domain.value_objects import Money


def test_sets_and_clears_the_default_price():
    profile = TutorProfile(user_id=UserId(uuid4()))

    profile.update_pricing(Money(amount=Decimal("150.00"), currency="PLN"))

    assert profile.default_lesson_price == Money(amount=Decimal("150.00"), currency="PLN")

    profile.update_pricing(None)

    assert profile.default_lesson_price is None


def test_profiles_compare_and_hash_by_user():
    user_id = UserId(uuid4())
    first = TutorProfile(user_id=user_id)
    second = TutorProfile(user_id=user_id)
    second.update_pricing(Money(amount=Decimal("1.00"), currency="EUR"))

    assert first == second
    assert len({first, second}) == 1
    assert first != TutorProfile(user_id=UserId(uuid4()))
    assert first != "not a profile"
