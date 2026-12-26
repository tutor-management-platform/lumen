import pytest
from pydantic import TypeAdapter, ValidationError

from lumen.shared.domain.value_objects import PhoneNumber

phone = TypeAdapter(PhoneNumber)


class TestPhoneNumber:
    # GIVEN a phone number with spaces
    # WHEN it is validated
    # THEN it is in the E.164 format, without the spaces
    def test_formats_to_e164(self):
        assert phone.validate_python("+48 22 123 45 67") == "+48221234567"

    # GIVEN a phone number that is already in the E.164 format
    # WHEN it is validated
    # THEN it does not change
    def test_already_normalised_number_is_unchanged(self):
        assert phone.validate_python("+48221234567") == "+48221234567"

    # GIVEN a text that is not a full phone number with a country code
    # WHEN it is validated
    # THEN it is refused
    @pytest.mark.parametrize(
        "raw",
        ["", "not a number", "12345", "+48 22 123", "221234567"],
        ids=["empty", "text", "too-short", "truncated", "no-country-code"],
    )
    def test_rejects_invalid_number(self, raw):
        with pytest.raises(ValidationError):
            phone.validate_python(raw)
