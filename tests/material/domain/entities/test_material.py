from uuid import uuid4

import pytest
from pydantic import ValidationError

from lumen.material.domain.entities import Material
from lumen.shared.domain.ids import MaterialCategoryId, UserId


@pytest.fixture
def make_material():
    tutor_id = UserId(uuid4())

    def build(**overrides) -> Material:
        defaults = {
            "tutor_id": tutor_id,
            "title": "Present perfect",
            "file_name": "present-perfect.pdf",
            "mime_type": "application/pdf",
            "file_size_bytes": 24_576,
            "s3_object_key": "tutors/ada/present-perfect.pdf",
        }
        return Material(**(defaults | overrides))

    return build


class TestCreate:
    def test_generates_an_id_and_timestamps(self, make_material):
        material = make_material()

        assert material.id is not None
        assert material.created_at is not None
        assert material.updated_at is not None

    def test_starts_without_a_category(self, make_material):
        assert make_material().category_id is None

    def test_keeps_the_assigned_category(self, make_material):
        category_id = MaterialCategoryId(uuid4())

        assert make_material(category_id=category_id).category_id == category_id

    def test_trims_the_title(self, make_material):
        assert make_material(title="  Present perfect  ").title == "Present perfect"

    def test_allows_two_materials_to_share_a_title(self, make_material):
        first = make_material()
        second = make_material()

        assert first.title == second.title
        assert first.id != second.id


class TestDescription:
    def test_defaults_to_absent(self, make_material):
        assert make_material().description is None

    @pytest.mark.parametrize("description", ["", "   "])
    def test_normalizes_a_blank_description_to_absent(self, make_material, description):
        assert make_material(description=description).description is None

    def test_keeps_a_real_description(self, make_material):
        assert make_material(description="  Unit 4  ").description == "Unit 4"


class TestValidation:
    @pytest.mark.parametrize("title", ["", "   ", "x" * 256])
    def test_rejects_a_title_outside_the_limits(self, make_material, title):
        with pytest.raises(ValidationError):
            make_material(title=title)

    @pytest.mark.parametrize("file_name", ["", "x" * 256])
    def test_rejects_a_file_name_outside_the_limits(self, make_material, file_name):
        with pytest.raises(ValidationError):
            make_material(file_name=file_name)

    @pytest.mark.parametrize("mime_type", ["", "x" * 101])
    def test_rejects_a_mime_type_outside_the_limits(self, make_material, mime_type):
        with pytest.raises(ValidationError):
            make_material(mime_type=mime_type)

    @pytest.mark.parametrize("key", ["", "x" * 513])
    def test_rejects_a_storage_key_outside_the_limits(self, make_material, key):
        with pytest.raises(ValidationError):
            make_material(s3_object_key=key)

    def test_accepts_a_storage_key_at_the_limit(self, make_material):
        assert len(make_material(s3_object_key="x" * 512).s3_object_key) == 512

    @pytest.mark.parametrize("size", [0, -1])
    def test_rejects_a_non_positive_file_size(self, make_material, size):
        with pytest.raises(ValidationError):
            make_material(file_size_bytes=size)

    def test_validates_on_assignment(self, make_material):
        material = make_material()

        with pytest.raises(ValidationError):
            material.file_size_bytes = 0
