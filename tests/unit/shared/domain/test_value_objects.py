from decimal import Decimal

import pytest
from pydantic import TypeAdapter, ValidationError

from lumen.shared.domain.value_objects import Email, LocaleCode, Money, PhoneNumber

email = TypeAdapter(Email)
phone = TypeAdapter(PhoneNumber)
locale = TypeAdapter(LocaleCode)


class TestEmail:
    @pytest.mark.parametrize(
        "raw", ["tutor@lumen.io", "first.last+tag@sub.domain.co", "a_b-c@x.dev"]
    )
    def test_accepts_valid_address(self, raw):
        assert email.validate_python(raw) == raw

    @pytest.mark.parametrize(
        "raw", ["", "no-at-sign", "@nolocal.io", "spaced out@x.io", "missing@tld"]
    )
    def test_rejects_invalid_address(self, raw):
        with pytest.raises(ValidationError):
            email.validate_python(raw)

    def test_normalises_case_and_surrounding_space(self):
        assert email.validate_python("  Tutor@Lumen.IO  ") == "tutor@lumen.io"

    def test_addresses_differing_only_in_case_collapse_to_one(self):
        assert email.validate_python("Tutor@Lumen.io") == email.validate_python("tutor@lumen.io")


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


class TestPhoneNumber:
    def test_formats_to_e164(self):
        assert phone.validate_python("+48 22 123 45 67") == "+48221234567"

    def test_already_normalised_number_is_unchanged(self):
        assert phone.validate_python("+48221234567") == "+48221234567"

    @pytest.mark.parametrize("raw", ["", "not a number", "12345", "+48 22 123"])
    def test_rejects_invalid_number(self, raw):
        with pytest.raises(ValidationError):
            phone.validate_python(raw)

    def test_rejects_number_without_country_code(self):
        with pytest.raises(ValidationError):
            phone.validate_python("221234567")

    def test_differently_formatted_numbers_normalise_to_one(self):
        assert phone.validate_python("+48 22 123 45 67") == phone.validate_python("+48221234567")


class TestLocaleCode:
    @pytest.mark.parametrize("raw", ["en", "pl", "en-US", "zh-Hans-CN"])
    def test_accepts_valid_tag(self, raw):
        assert locale.validate_python(raw) == raw

    @pytest.mark.parametrize("raw", ["", "1", "123", "e", "en_US", "en-"])
    def test_rejects_invalid_tag(self, raw):
        with pytest.raises(ValidationError):
            locale.validate_python(raw)
