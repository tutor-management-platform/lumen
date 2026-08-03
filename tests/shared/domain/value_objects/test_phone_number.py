import pytest
from pydantic import TypeAdapter, ValidationError

from lumen.shared.domain.value_objects import PhoneNumber

phone = TypeAdapter(PhoneNumber)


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
