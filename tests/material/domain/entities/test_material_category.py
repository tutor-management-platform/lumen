from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from lumen.material.domain.entities import MaterialCategory
from lumen.material.domain.enums import MaterialCategoryColor

PAST = datetime(2020, 1, 1, tzinfo=UTC)


class TestCreate:
    def test_trims_the_name(self, tutor_id):
        category = MaterialCategory(tutor_id=tutor_id, name="  IELTS Prep  ")

        assert category.name == "IELTS Prep"

    @pytest.mark.parametrize("name", ["", "   ", "x" * 101], ids=["empty", "blank", "too-long"])
    def test_rejects_a_name_outside_the_limits(self, tutor_id, name):
        with pytest.raises(ValidationError):
            MaterialCategory(tutor_id=tutor_id, name=name)

    def test_accepts_a_name_at_the_limit(self, tutor_id):
        category = MaterialCategory(tutor_id=tutor_id, name="x" * 100)

        assert len(category.name) == 100


class TestColor:
    def test_accepts_the_colour_in_any_casing(self, tutor_id):
        category = MaterialCategory(tutor_id=tutor_id, name="Grammar", color="teal")

        assert category.color is MaterialCategoryColor.TEAL

    def test_rejects_a_colour_outside_the_palette(self, tutor_id):
        with pytest.raises(ValidationError, match="color"):
            MaterialCategory(tutor_id=tutor_id, name="Grammar", color="CHARTREUSE")


class TestUpdate:
    def test_replaces_the_name_and_the_colour_and_stamps_the_update_time(self, category):
        category.updated_at = PAST

        category.update(name="Vocabulary", color=MaterialCategoryColor.PINK)

        assert (category.name, category.color) == ("Vocabulary", MaterialCategoryColor.PINK)
        assert category.updated_at > PAST
