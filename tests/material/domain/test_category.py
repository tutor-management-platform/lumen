from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from lumen.material.domain.category import MaterialCategory, MaterialCategoryColor

PAST = datetime(2020, 1, 1, tzinfo=UTC)


class TestCreate:
    # GIVEN a name with spaces around it
    # WHEN a category is created with it
    # THEN the name is kept without these spaces
    def test_trims_the_name(self, tutor_id):
        category = MaterialCategory(tutor_id=tutor_id, name="  IELTS Prep  ")

        assert category.name == "IELTS Prep"

    # GIVEN a name that is empty, blank or longer than 100 characters
    # WHEN a category is created with it
    # THEN the name is refused
    @pytest.mark.parametrize("name", ["", "   ", "x" * 101], ids=["empty", "blank", "too-long"])
    def test_rejects_a_name_outside_the_limits(self, tutor_id, name):
        with pytest.raises(ValidationError):
            MaterialCategory(tutor_id=tutor_id, name=name)

    # GIVEN a name of exactly 100 characters
    # WHEN a category is created with it
    # THEN the name is accepted
    def test_accepts_a_name_at_the_limit(self, tutor_id):
        category = MaterialCategory(tutor_id=tutor_id, name="x" * 100)

        assert len(category.name) == 100


class TestColor:
    # GIVEN the name of a colour in lower case
    # WHEN a category is created with it
    # THEN the category has this colour
    def test_accepts_the_colour_in_any_casing(self, tutor_id):
        category = MaterialCategory(tutor_id=tutor_id, name="Grammar", color="teal")

        assert category.color is MaterialCategoryColor.TEAL

    # GIVEN a colour that is not in the palette
    # WHEN a category is created with it
    # THEN the colour is refused
    def test_rejects_a_colour_outside_the_palette(self, tutor_id):
        with pytest.raises(ValidationError, match="color"):
            MaterialCategory(tutor_id=tutor_id, name="Grammar", color="CHARTREUSE")


class TestUpdate:
    # GIVEN a category that was changed long ago
    # WHEN its name and colour are updated
    # THEN it has the new values and a new time of the last change
    def test_replaces_the_name_and_the_colour_and_stamps_the_update_time(self, category):
        category.updated_at = PAST

        category.update(name="Vocabulary", color=MaterialCategoryColor.PINK)

        assert (category.name, category.color) == ("Vocabulary", MaterialCategoryColor.PINK)
        assert category.updated_at > PAST
