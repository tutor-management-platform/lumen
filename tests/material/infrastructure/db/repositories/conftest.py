import pytest

from lumen.material.domain.entities import Material, MaterialCategory
from lumen.material.infrastructure.db.repositories import (
    SqlAlchemyMaterialCategoryRepository,
    SqlAlchemyMaterialRepository,
)


@pytest.fixture
def materials(session) -> SqlAlchemyMaterialRepository:
    return SqlAlchemyMaterialRepository(session)


@pytest.fixture
def categories(session) -> SqlAlchemyMaterialCategoryRepository:
    return SqlAlchemyMaterialCategoryRepository(session)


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


@pytest.fixture
def make_category(tutor_id):
    def build(**overrides) -> MaterialCategory:
        return MaterialCategory(**({"tutor_id": tutor_id, "name": "Grammar"} | overrides))

    return build


@pytest.fixture
async def stored_category(categories, make_category) -> MaterialCategory:
    category = make_category()
    await categories.create(category)
    return category
