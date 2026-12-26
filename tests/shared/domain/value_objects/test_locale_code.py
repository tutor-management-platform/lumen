import pytest
from pydantic import TypeAdapter, ValidationError

from lumen.shared.domain.value_objects import LocaleCode

locale = TypeAdapter(LocaleCode)


class TestLocaleCode:
    # GIVEN a valid language tag
    # WHEN it is validated
    # THEN it is accepted without changes
    @pytest.mark.parametrize("raw", ["en", "pl", "en-US", "zh-Hans-CN"])
    def test_accepts_valid_tag(self, raw):
        assert locale.validate_python(raw) == raw

    # GIVEN a text that is not a language tag
    # WHEN it is validated
    # THEN it is refused
    @pytest.mark.parametrize("raw", ["", "1", "123", "e", "en_US", "en-"])
    def test_rejects_invalid_tag(self, raw):
        with pytest.raises(ValidationError):
            locale.validate_python(raw)
