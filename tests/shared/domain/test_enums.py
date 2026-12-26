import pytest

from lumen.shared.domain.enums import CaseInsensitiveStrEnum


class Colour(CaseInsensitiveStrEnum):
    RED = "RED"
    GREEN = "GREEN"


class TestCaseInsensitiveStrEnum:
    # GIVEN the name of an enum value in any letter case
    # WHEN the enum is built from it
    # THEN it is the same value
    @pytest.mark.parametrize("value", ["RED", "red", "Red", "rEd"])
    def test_accepts_any_casing(self, value):
        assert Colour(value) is Colour.RED

    # GIVEN a name that the enum does not have
    # WHEN the enum is built from it
    # THEN the name is refused
    def test_still_rejects_an_unknown_name(self):
        with pytest.raises(ValueError, match="BLUE"):
            Colour("BLUE")

    # GIVEN a number instead of a name
    # WHEN the enum is built from it
    # THEN the number is refused
    def test_rejects_a_non_string(self):
        with pytest.raises(ValueError, match="1"):
            Colour(1)

    # GIVEN the name of an enum value in lower case
    # WHEN the enum is built from it
    # THEN its value is in upper case
    def test_keeps_the_upper_case_value(self):
        assert Colour("green").value == "GREEN"
