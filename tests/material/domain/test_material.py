import pytest
from pydantic import ValidationError


class TestCreate:
    # GIVEN a title with spaces around it
    # WHEN a material is created with it
    # THEN the title is kept without these spaces
    def test_trims_the_title(self, make_material):
        assert make_material(title="  Present perfect  ").title == "Present perfect"

    # GIVEN a storage key of exactly 512 characters
    # WHEN a material is created with it
    # THEN the key is accepted
    def test_accepts_a_storage_key_at_the_limit(self, make_material):
        assert len(make_material(s3_object_key="x" * 512).s3_object_key) == 512

    # GIVEN a field that is empty, too long or not positive
    # WHEN a material is created with it
    # THEN the value is refused
    @pytest.mark.parametrize(
        ("field", "value"),
        [
            ("title", ""),
            ("title", "   "),
            ("title", "x" * 256),
            ("file_name", ""),
            ("file_name", "x" * 256),
            ("mime_type", ""),
            ("mime_type", "x" * 101),
            ("s3_object_key", ""),
            ("s3_object_key", "x" * 513),
            ("file_size_bytes", 0),
            ("file_size_bytes", -1),
        ],
        ids=[
            "title-empty",
            "title-blank",
            "title-too-long",
            "file-name-empty",
            "file-name-too-long",
            "mime-type-empty",
            "mime-type-too-long",
            "key-empty",
            "key-too-long",
            "size-zero",
            "size-negative",
        ],
    )
    def test_rejects_a_field_outside_its_limits(self, make_material, field, value):
        with pytest.raises(ValidationError):
            make_material(**{field: value})

    # GIVEN a valid material
    # WHEN its file size is set to zero
    # THEN the change is refused
    def test_validates_on_assignment(self, material):
        with pytest.raises(ValidationError):
            material.file_size_bytes = 0


class TestDescription:
    # GIVEN a description that is missing, empty or blank
    # WHEN a material is created with it
    # THEN the material has no description
    @pytest.mark.parametrize("description", [None, "", "   "], ids=["none", "empty", "blank"])
    def test_treats_a_blank_description_as_absent(self, make_material, description):
        assert make_material(description=description).description is None

    # GIVEN a description with spaces around it
    # WHEN a material is created with it
    # THEN the description is kept without these spaces
    def test_keeps_a_real_description_trimmed(self, make_material):
        assert make_material(description="  Unit 4  ").description == "Unit 4"
