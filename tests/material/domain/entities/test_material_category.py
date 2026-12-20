from datetime import UTC, datetime
from uuid import uuid4

import pytest
from pydantic import ValidationError

from lumen.material.domain.entities import MaterialCategory
from lumen.material.domain.enums import MaterialCategoryColor
from lumen.shared.domain.ids import UserId

PAST = datetime(2020, 1, 1, tzinfo=UTC)


@pytest.fixture
def tutor_id() -> UserId:
    return UserId(uuid4())


class TestCreate:
    def test_generates_an_id_and_timestamps(self, tutor_id):
        category = MaterialCategory(tutor_id=tutor_id, name="Grammar")

        assert category.id is not None
        assert category.created_at is not None
        assert category.updated_at is not None

    def test_gives_every_category_its_own_id(self, tutor_id):
        first = MaterialCategory(tutor_id=tutor_id, name="Grammar")
        second = MaterialCategory(tutor_id=tutor_id, name="Words")

        assert first.id != second.id

    def test_trims_the_name(self, tutor_id):
        category = MaterialCategory(tutor_id=tutor_id, name="  IELTS Prep  ")

        assert category.name == "IELTS Prep"

    @pytest.mark.parametrize("name", ["", "   ", "x" * 101])
    def test_rejects_a_name_outside_the_limits(self, tutor_id, name):
        with pytest.raises(ValidationError):
            MaterialCategory(tutor_id=tutor_id, name=name)

    def test_accepts_a_name_at_the_limit(self, tutor_id):
        category = MaterialCategory(tutor_id=tutor_id, name="x" * 100)

        assert len(category.name) == 100

    def test_requires_a_tutor(self):
        with pytest.raises(ValidationError):
            MaterialCategory(name="Grammar")


class TestAssignment:
    def test_validates_on_assignment(self, tutor_id):
        category = MaterialCategory(tutor_id=tutor_id, name="Grammar")

        with pytest.raises(ValidationError):
            category.name = ""


class TestColor:
    def test_starts_neutral(self, tutor_id):
        category = MaterialCategory(tutor_id=tutor_id, name="Grammar")

        assert category.color is MaterialCategoryColor.SLATE

    def test_keeps_the_chosen_colour(self, tutor_id):
        category = MaterialCategory(
            tutor_id=tutor_id, name="Grammar", color=MaterialCategoryColor.TEAL
        )

        assert category.color is MaterialCategoryColor.TEAL

    def test_accepts_the_colour_in_any_casing(self, tutor_id):
        category = MaterialCategory(tutor_id=tutor_id, name="Grammar", color="teal")

        assert category.color is MaterialCategoryColor.TEAL

    def test_rejects_a_colour_outside_the_palette(self, tutor_id):
        with pytest.raises(ValidationError, match="color"):
            MaterialCategory(tutor_id=tutor_id, name="Grammar", color="CHARTREUSE")


class TestUpdate:
    def test_replaces_the_name_and_the_colour(self, tutor_id):
        category = MaterialCategory(tutor_id=tutor_id, name="Grammar")

        category.update(name="Vocabulary", color=MaterialCategoryColor.PINK)

        assert category.name == "Vocabulary"
        assert category.color is MaterialCategoryColor.PINK

    def test_marks_the_category_as_touched(self, tutor_id):
        category = MaterialCategory(tutor_id=tutor_id, name="Grammar")
        before = category.updated_at = PAST

        category.update(name="Vocabulary", color=MaterialCategoryColor.PINK)

        assert category.updated_at > before
