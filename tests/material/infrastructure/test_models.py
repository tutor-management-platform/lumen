from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError

from lumen.material.infrastructure.models import MaterialCategoryModel, MaterialModel


@pytest.fixture
def make_category(tutor_id):
    def build(**overrides) -> MaterialCategoryModel:
        defaults = {"tutor_id": tutor_id, "name": "Grammar"}
        return MaterialCategoryModel(**(defaults | overrides))

    return build


@pytest.fixture
def make_material(tutor_id):
    def build(**overrides) -> MaterialModel:
        defaults = {
            "tutor_id": tutor_id,
            "title": "Present perfect",
            "file_name": "present-perfect.pdf",
            "mime_type": "application/pdf",
            "file_size_bytes": 24_576,
            "s3_object_key": "tutors/ada/present-perfect.pdf",
        }
        return MaterialModel(**(defaults | overrides))

    return build


@pytest.fixture
async def stored_category(session, make_category) -> MaterialCategoryModel:
    category = make_category()
    session.add(category)
    await session.flush()
    return category


class TestTitle:
    # GIVEN two materials with the same title
    # WHEN both are stored
    # THEN the database accepts them
    async def test_allows_two_materials_with_the_same_title(self, session, make_material):
        session.add(make_material())
        session.add(make_material())

        await session.flush()


class TestFileSize:
    # GIVEN a material with a file size of zero or less
    # WHEN it is stored
    # THEN the database refuses it
    @pytest.mark.parametrize("size", [0, -1])
    async def test_rejects_a_non_positive_size(self, session, make_material, size):
        session.add(make_material(file_size_bytes=size))

        with pytest.raises(IntegrityError):
            await session.flush()


class TestCategoryOwnership:
    # GIVEN a category of another tutor
    # WHEN a material of the tutor is stored in it
    # THEN the database refuses it
    async def test_rejects_a_category_of_another_tutor(
        self, session, make_material, make_category, other_tutor_id
    ):
        foreign = make_category(tutor_id=other_tutor_id, name="Their grammar")
        session.add(foreign)
        await session.flush()

        session.add(make_material(category_id=foreign.id))

        with pytest.raises(IntegrityError):
            await session.flush()

    # GIVEN the id of a category that does not exist
    # WHEN a material is stored with it
    # THEN the database refuses it
    async def test_rejects_an_unknown_category(self, session, make_material):
        session.add(make_material(category_id=uuid4()))

        with pytest.raises(IntegrityError):
            await session.flush()

    # GIVEN a stored material in a category
    # WHEN the category is deleted in the database
    # THEN the material stays without a category and keeps its tutor and title
    async def test_survives_the_deletion_of_its_category(
        self, session, make_material, stored_category, tutor_id
    ):
        material = make_material(category_id=stored_category.id)
        session.add(material)
        await session.flush()

        await session.execute(
            sa.text("DELETE FROM material_category WHERE id = :id"), {"id": stored_category.id}
        )
        await session.refresh(material)

        assert material.category_id is None
        assert material.tutor_id == tutor_id
        assert material.title == "Present perfect"


class TestMaterialOwnership:
    # GIVEN the id of a tutor that does not exist
    # WHEN a material is stored with it
    # THEN the database refuses it
    async def test_rejects_an_unknown_tutor(self, session, make_material):
        session.add(make_material(tutor_id=uuid4()))

        with pytest.raises(IntegrityError):
            await session.flush()

    # GIVEN a stored material of a tutor
    # WHEN the tutor is deleted in the database
    # THEN the material is removed too
    async def test_is_removed_with_its_tutor(self, session, make_material, tutor_id):
        material = make_material()
        session.add(material)
        await session.flush()

        await session.execute(sa.text('DELETE FROM "user" WHERE id = :id'), {"id": tutor_id})

        remaining = await session.scalar(sa.select(sa.func.count()).select_from(MaterialModel))
        assert remaining == 0


class TestNameUniqueness:
    # GIVEN a stored category of the tutor
    # WHEN another tutor stores a category with the same name
    # THEN the database accepts it
    async def test_allows_the_same_name_for_another_tutor(
        self, session, stored_category, make_category, other_tutor_id
    ):
        session.add(make_category(tutor_id=other_tutor_id))

        await session.flush()

    # GIVEN a stored category of the tutor
    # WHEN the tutor stores a category with a different name
    # THEN the database accepts it
    async def test_allows_a_different_name_for_the_same_tutor(
        self, session, stored_category, make_category
    ):
        session.add(make_category(name="Words"))

        await session.flush()


class TestMaterialCategoryOwnership:
    # GIVEN the id of a tutor that does not exist
    # WHEN a category is stored with it
    # THEN the database refuses it
    async def test_rejects_an_unknown_tutor(self, session, make_category):
        session.add(make_category(tutor_id=uuid4()))

        with pytest.raises(IntegrityError):
            await session.flush()

    # GIVEN a stored category of a tutor
    # WHEN the tutor is deleted in the database
    # THEN the category is removed too
    async def test_is_removed_with_its_tutor(self, session, stored_category, tutor_id):
        await session.execute(sa.text('DELETE FROM "user" WHERE id = :id'), {"id": tutor_id})

        remaining = await session.scalar(
            sa.select(sa.func.count()).select_from(MaterialCategoryModel)
        )
        assert remaining == 0
