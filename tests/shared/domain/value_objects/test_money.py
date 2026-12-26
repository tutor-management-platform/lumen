from decimal import Decimal

import pytest
from pydantic import ValidationError

from lumen.shared.domain.value_objects import MAX_AMOUNT, Money


class TestMoney:
    # GIVEN an amount and a currency in lower case with spaces around it
    # WHEN money is created
    # THEN the amount is kept, and the currency is in upper case without the spaces
    def test_keeps_amount_and_uppercases_currency(self):
        money = Money(amount=Decimal("120.50"), currency=" pln ")

        assert money.amount == Decimal("120.50")
        assert money.currency == "PLN"

    # GIVEN an amount of zero
    # WHEN money is created
    # THEN the amount is accepted
    def test_allows_zero(self):
        assert Money(amount=Decimal("0"), currency="EUR").amount == Decimal("0")

    # GIVEN a negative amount
    # WHEN money is created
    # THEN the amount is refused
    def test_rejects_negative_amount(self):
        with pytest.raises(ValidationError):
            Money(amount=Decimal("-0.01"), currency="PLN")

    # GIVEN the largest amount that the database column can store
    # WHEN money is created
    # THEN the amount is accepted
    def test_allows_the_largest_amount_the_column_can_store(self):
        assert Money(amount=MAX_AMOUNT, currency="PLN").amount == MAX_AMOUNT

    # GIVEN an amount that is one cent over the largest one
    # WHEN money is created
    # THEN the amount is refused
    def test_rejects_an_amount_the_column_cannot_store(self):
        with pytest.raises(ValidationError):
            Money(amount=MAX_AMOUNT + Decimal("0.01"), currency="PLN")

    # GIVEN an amount with three decimal places
    # WHEN money is created
    # THEN the amount is refused
    def test_rejects_more_than_two_decimal_places(self):
        with pytest.raises(ValidationError):
            Money(amount=Decimal("10.001"), currency="PLN")

    # GIVEN an amount that is not a number or is infinite
    # WHEN money is created
    # THEN the amount is refused
    @pytest.mark.parametrize("raw", ["NaN", "Infinity"])
    def test_rejects_non_finite_amount(self, raw):
        with pytest.raises(ValidationError):
            Money(amount=Decimal(raw), currency="PLN")

    # GIVEN a currency code that is empty, too short, too long or unknown
    # WHEN money is created
    # THEN the currency is refused
    @pytest.mark.parametrize("code", ["", "PL", "PLNN", "XYZ", "123", "ßbc"])
    def test_rejects_unknown_currency(self, code):
        with pytest.raises(ValidationError):
            Money(amount=Decimal("1.00"), currency=code)

    # GIVEN a money value
    # WHEN its amount is changed
    # THEN the change is refused
    def test_is_immutable(self):
        money = Money(amount=Decimal("1.00"), currency="PLN")

        with pytest.raises(ValidationError):
            money.amount = Decimal("2.00")


class TestOf:
    # GIVEN an amount and a currency
    # WHEN money is built from the pair
    # THEN it has both values
    def test_builds_money_from_a_complete_pair(self):
        assert Money.of(Decimal("1.00"), "PLN") == Money(amount=Decimal("1.00"), currency="PLN")

    # GIVEN a pair without an amount, without a currency or without both
    # WHEN money is built from the pair
    # THEN there is no money
    @pytest.mark.parametrize(
        ("amount", "currency"),
        [(None, "PLN"), (Decimal("1.00"), None), (None, None)],
    )
    def test_answers_none_for_an_incomplete_pair(self, amount, currency):
        assert Money.of(amount, currency) is None

    # GIVEN an amount and an unknown currency
    # WHEN money is built from the pair
    # THEN the currency is refused
    def test_still_validates_the_currency(self):
        with pytest.raises(ValidationError):
            Money.of(Decimal("1.00"), "XYZ")
