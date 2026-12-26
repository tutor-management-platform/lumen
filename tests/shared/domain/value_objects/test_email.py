import pytest
from pydantic import TypeAdapter, ValidationError

from lumen.shared.domain.value_objects import Email

email = TypeAdapter(Email)


class TestEmail:
    # GIVEN a valid email address
    # WHEN it is validated
    # THEN it is accepted without changes
    @pytest.mark.parametrize(
        "raw", ["tutor@lumen.io", "first.last+tag@sub.domain.co", "a_b-c@x.dev"]
    )
    def test_accepts_valid_address(self, raw):
        assert email.validate_python(raw) == raw

    # GIVEN a text that is not an email address
    # WHEN it is validated
    # THEN it is refused
    @pytest.mark.parametrize(
        "raw", ["", "no-at-sign", "@nolocal.io", "spaced out@x.io", "missing@tld"]
    )
    def test_rejects_invalid_address(self, raw):
        with pytest.raises(ValidationError):
            email.validate_python(raw)

    # GIVEN an email address in mixed case with spaces around it
    # WHEN it is validated
    # THEN it is in lower case and without the spaces
    def test_normalises_case_and_surrounding_space(self):
        assert email.validate_python("  Tutor@Lumen.IO  ") == "tutor@lumen.io"

    # GIVEN an address that is short enough only until it is in lower case
    # WHEN it is validated
    # THEN it is refused at once and not when it is validated again
    def test_measures_the_address_in_lower_case(self):
        with pytest.raises(ValidationError):
            email.validate_python("İ" * 81 + "@example.com")
