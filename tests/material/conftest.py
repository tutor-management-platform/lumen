from uuid import uuid4

import pytest

from lumen.material.domain.category import MaterialCategory
from lumen.material.domain.material import Material
from lumen.shared.domain.ids import UserId


@pytest.fixture
def tutor_id() -> UserId:
    return UserId(uuid4())


@pytest.fixture
def other_tutor_id() -> UserId:
    return UserId(uuid4())


@pytest.fixture
def category(tutor_id) -> MaterialCategory:
    return MaterialCategory(tutor_id=tutor_id, name="Grammar")


@pytest.fixture
def make_material(tutor_id):
    def build(**overrides) -> Material:
        defaults = {
            "tutor_id": tutor_id,
            "title": "Present perfect",
            "file_name": "present-perfect.pdf",
            "mime_type": "application/pdf",
            "file_size_bytes": 24_576,
            "s3_object_key": "materials/ada/present-perfect.pdf",
        }
        return Material(**(defaults | overrides))

    return build


@pytest.fixture
def material(make_material) -> Material:
    return make_material()
