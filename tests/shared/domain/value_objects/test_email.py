import pytest
from pydantic import TypeAdapter, ValidationError

from lumen.shared.domain.value_objects import Email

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
