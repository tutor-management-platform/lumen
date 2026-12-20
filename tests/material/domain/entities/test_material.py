import pytest
from pydantic import ValidationError


class TestCreate:
    def test_trims_the_title(self, make_material):
        assert make_material(title="  Present perfect  ").title == "Present perfect"

    def test_accepts_a_storage_key_at_the_limit(self, make_material):
        assert len(make_material(s3_object_key="x" * 512).s3_object_key) == 512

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

    def test_validates_on_assignment(self, material):
        with pytest.raises(ValidationError):
            material.file_size_bytes = 0


class TestDescription:
    @pytest.mark.parametrize("description", [None, "", "   "], ids=["none", "empty", "blank"])
    def test_treats_a_blank_description_as_absent(self, make_material, description):
        assert make_material(description=description).description is None

    def test_keeps_a_real_description_trimmed(self, make_material):
        assert make_material(description="  Unit 4  ").description == "Unit 4"
