import pytest

from lumen.shared.domain.enums import CaseInsensitiveStrEnum


class Colour(CaseInsensitiveStrEnum):
    RED = "RED"
    GREEN = "GREEN"


class TestCaseInsensitiveStrEnum:
    @pytest.mark.parametrize("value", ["RED", "red", "Red", "rEd"])
    def test_accepts_any_casing(self, value):
        assert Colour(value) is Colour.RED

    def test_still_rejects_an_unknown_name(self):
        with pytest.raises(ValueError, match="BLUE"):
            Colour("BLUE")

    def test_rejects_a_non_string(self):
        with pytest.raises(ValueError, match="1"):
            Colour(1)

    def test_keeps_the_upper_case_value(self):
        assert Colour("green").value == "GREEN"
