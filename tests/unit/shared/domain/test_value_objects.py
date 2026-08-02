from decimal import Decimal

import pytest
from pydantic import TypeAdapter, ValidationError

from lumen.shared.domain.value_objects import Email, LocaleCode, Money, PhoneNumber

email = TypeAdapter(Email)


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
        money = Money(Decimal("120.50"), " pln ")

        assert money.amount == Decimal("120.50")
        assert money.currency == "PLN"

    def test_allows_zero(self):
        assert Money(Decimal("0"), "EUR").amount == Decimal("0")

    def test_rejects_negative_amount(self):
        with pytest.raises(ValueError, match="cannot be negative"):
            Money(Decimal("-0.01"), "PLN")

    def test_rejects_more_than_two_decimal_places(self):
        with pytest.raises(ValueError, match="Max 2 decimal places"):
            Money(Decimal("10.001"), "PLN")

    @pytest.mark.parametrize("raw", ["NaN", "Infinity"])
    def test_rejects_non_finite_amount(self, raw):
        with pytest.raises(ValueError, match="finite"):
            Money(Decimal(raw), "PLN")

    @pytest.mark.parametrize("code", ["", "PL", "PLNN", "XYZ", "123"])
    def test_rejects_unknown_currency(self, code):
        with pytest.raises(ValueError, match="Invalid currency code"):
            Money(Decimal("1.00"), code)


class TestPhoneNumber:
    def test_formats_to_e164(self):
        assert PhoneNumber("+48 22 123 45 67").value == "+48221234567"

    def test_already_normalised_number_is_unchanged(self):
        assert PhoneNumber("+48221234567").value == "+48221234567"

    @pytest.mark.parametrize("raw", ["", "not a number", "12345", "+48 22 123"])
    def test_rejects_invalid_number(self, raw):
        with pytest.raises(ValueError, match="Invalid phone number"):
            PhoneNumber(raw)

    def test_rejects_number_without_country_code(self):
        with pytest.raises(ValueError, match="Invalid phone number"):
            PhoneNumber("221234567")

    def test_differently_formatted_numbers_are_equal(self):
        assert PhoneNumber("+48 22 123 45 67") == PhoneNumber("+48221234567")


class TestLocaleCode:
    @pytest.mark.parametrize("raw", ["en", "pl", "en-US", "zh-Hans-CN"])
    def test_accepts_valid_tag(self, raw):
        assert LocaleCode(raw).value == raw

    @pytest.mark.parametrize("raw", ["", "1", "123", "e", "en_US", "en-"])
    def test_rejects_invalid_tag(self, raw):
        with pytest.raises(ValueError, match="Invalid locale"):
            LocaleCode(raw)

    def test_language_strips_region(self):
        assert LocaleCode("en-US").language == "en"


class TestImmutability:
    @pytest.mark.parametrize(
        ("value_object", "attribute"),
        [
            (Money(Decimal("1.00"), "PLN"), "amount"),
            (PhoneNumber("+48221234567"), "value"),
            (LocaleCode("en"), "value"),
        ],
    )
    def test_cannot_be_reassigned(self, value_object, attribute):
        with pytest.raises(AttributeError):
            setattr(value_object, attribute, "anything")
