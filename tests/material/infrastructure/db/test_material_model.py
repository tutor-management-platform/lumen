from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError

from lumen.material.domain.entities import Material
from lumen.material.infrastructure.db.mappers import material_mapper
from lumen.material.infrastructure.db.models import MaterialModel


class TestPersistence:
    async def test_round_trips_every_field(self, session, make_material, stored_category, tutor_id):
        material = make_material(description="Unit 4", category_id=stored_category.id)
        session.add(material)
        await session.flush()

        stored = await session.get(MaterialModel, material.id)

        assert stored.tutor_id == tutor_id
        assert stored.title == "Present perfect"
        assert stored.description == "Unit 4"
        assert stored.file_name == "present-perfect.pdf"
        assert stored.mime_type == "application/pdf"
        assert stored.file_size_bytes == 24_576
        assert stored.s3_object_key == "tutors/ada/present-perfect.pdf"
        assert stored.category_id == stored_category.id

    async def test_stores_a_material_without_a_category(self, session, make_material):
        material = make_material()
        session.add(material)
        await session.flush()

        stored = await session.get(MaterialModel, material.id)

        assert stored.category_id is None
        assert stored.description is None

    async def test_maps_to_the_domain_entity(self, session, make_material, tutor_id):
        material = make_material()
        session.add(material)
        await session.flush()

        entity = material_mapper.to_domain(material)

        assert entity == Material(
            id=material.id,
            tutor_id=tutor_id,
            title="Present perfect",
            file_name="present-perfect.pdf",
            mime_type="application/pdf",
            file_size_bytes=24_576,
            s3_object_key="tutors/ada/present-perfect.pdf",
            created_at=material.created_at,
            updated_at=material.updated_at,
        )

    async def test_allows_two_materials_with_the_same_title(self, session, make_material):
        session.add(make_material())
        session.add(make_material())

        await session.flush()


class TestFileSize:
    @pytest.mark.parametrize("size", [0, -1])
    async def test_rejects_a_non_positive_size(self, session, make_material, size):
        session.add(make_material(file_size_bytes=size))

        with pytest.raises(IntegrityError):
            await session.flush()


class TestCategoryOwnership:
    async def test_rejects_a_category_of_another_tutor(
        self, session, make_material, make_category, other_tutor_id
    ):
        foreign = make_category(tutor_id=other_tutor_id, name="Their grammar")
        session.add(foreign)
        await session.flush()

        session.add(make_material(category_id=foreign.id))

        with pytest.raises(IntegrityError):
            await session.flush()

    async def test_rejects_an_unknown_category(self, session, make_material):
        session.add(make_material(category_id=uuid4()))

        with pytest.raises(IntegrityError):
            await session.flush()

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


class TestOwnership:
    async def test_rejects_an_unknown_tutor(self, session, make_material):
        session.add(make_material(tutor_id=uuid4()))

        with pytest.raises(IntegrityError):
            await session.flush()

    async def test_is_removed_with_its_tutor(self, session, make_material, tutor_id):
        material = make_material()
        session.add(material)
        await session.flush()

        await session.execute(sa.text('DELETE FROM "user" WHERE id = :id'), {"id": tutor_id})

        remaining = await session.scalar(sa.select(sa.func.count()).select_from(MaterialModel))
        assert remaining == 0
