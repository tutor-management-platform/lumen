from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError

from lumen.material.domain.entities import MaterialCategory
from lumen.material.infrastructure.db.mappers import material_category_mapper
from lumen.material.infrastructure.db.models import MaterialCategoryModel


class TestPersistence:
    async def test_round_trips_every_field(self, session, make_category, tutor_id):
        category = make_category(name="IELTS Prep")
        session.add(category)
        await session.flush()

        stored = await session.get(MaterialCategoryModel, category.id)

        assert stored.tutor_id == tutor_id
        assert stored.name == "IELTS Prep"
        assert stored.created_at is not None
        assert stored.updated_at is not None

    async def test_maps_to_the_domain_entity(self, session, stored_category, tutor_id):
        entity = material_category_mapper.to_domain(stored_category)

        assert entity == MaterialCategory(
            id=stored_category.id,
            tutor_id=tutor_id,
            name="Grammar",
            created_at=stored_category.created_at,
            updated_at=stored_category.updated_at,
        )


class TestNameUniqueness:
    async def test_rejects_a_duplicate_name_for_the_same_tutor(
        self, session, stored_category, make_category
    ):
        session.add(make_category())

        with pytest.raises(IntegrityError):
            await session.flush()

    async def test_rejects_a_duplicate_differing_only_in_case(
        self, session, stored_category, make_category
    ):
        session.add(make_category(name="GRAMMAR"))

        with pytest.raises(IntegrityError):
            await session.flush()

    async def test_allows_the_same_name_for_another_tutor(
        self, session, stored_category, make_category, other_tutor_id
    ):
        session.add(make_category(tutor_id=other_tutor_id))

        await session.flush()

    async def test_allows_a_different_name_for_the_same_tutor(
        self, session, stored_category, make_category
    ):
        session.add(make_category(name="Words"))

        await session.flush()


class TestOwnership:
    async def test_rejects_an_unknown_tutor(self, session, make_category):
        session.add(make_category(tutor_id=uuid4()))

        with pytest.raises(IntegrityError):
            await session.flush()

    async def test_is_removed_with_its_tutor(self, session, stored_category, tutor_id):
        await session.execute(sa.text('DELETE FROM "user" WHERE id = :id'), {"id": tutor_id})

        remaining = await session.scalar(
            sa.select(sa.func.count()).select_from(MaterialCategoryModel)
        )
        assert remaining == 0
