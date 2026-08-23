from decimal import Decimal

import pytest
from pydantic import ValidationError

from lumen.shared.domain.value_objects import MAX_AMOUNT, Money


class TestMoney:
    def test_keeps_amount_and_uppercases_currency(self):
        money = Money(amount=Decimal("120.50"), currency=" pln ")

        assert money.amount == Decimal("120.50")
        assert money.currency == "PLN"

    def test_allows_zero(self):
        assert Money(amount=Decimal("0"), currency="EUR").amount == Decimal("0")

    def test_rejects_negative_amount(self):
        with pytest.raises(ValidationError):
            Money(amount=Decimal("-0.01"), currency="PLN")

    def test_allows_the_largest_amount_the_column_can_store(self):
        assert Money(amount=MAX_AMOUNT, currency="PLN").amount == MAX_AMOUNT

    def test_rejects_an_amount_the_column_cannot_store(self):
        with pytest.raises(ValidationError):
            Money(amount=MAX_AMOUNT + Decimal("0.01"), currency="PLN")

    def test_rejects_more_than_two_decimal_places(self):
        with pytest.raises(ValidationError):
            Money(amount=Decimal("10.001"), currency="PLN")

    @pytest.mark.parametrize("raw", ["NaN", "Infinity"])
    def test_rejects_non_finite_amount(self, raw):
        with pytest.raises(ValidationError):
            Money(amount=Decimal(raw), currency="PLN")

    @pytest.mark.parametrize("code", ["", "PL", "PLNN", "XYZ", "123"])
    def test_rejects_unknown_currency(self, code):
        with pytest.raises(ValidationError):
            Money(amount=Decimal("1.00"), currency=code)

    def test_is_immutable(self):
        money = Money(amount=Decimal("1.00"), currency="PLN")

        with pytest.raises(ValidationError):
            money.amount = Decimal("2.00")

    def test_equal_amounts_and_currencies_are_equal(self):
        assert Money(amount=Decimal("1.00"), currency="PLN") == Money(
            amount=Decimal("1.00"), currency="PLN"
        )


class TestOf:
    def test_builds_money_from_a_complete_pair(self):
        assert Money.of(Decimal("1.00"), "PLN") == Money(amount=Decimal("1.00"), currency="PLN")

    @pytest.mark.parametrize(
        ("amount", "currency"),
        [(None, "PLN"), (Decimal("1.00"), None), (None, None)],
    )
    def test_answers_none_for_an_incomplete_pair(self, amount, currency):
        assert Money.of(amount, currency) is None

    def test_still_validates_the_currency(self):
        with pytest.raises(ValidationError):
            Money.of(Decimal("1.00"), "XYZ")
