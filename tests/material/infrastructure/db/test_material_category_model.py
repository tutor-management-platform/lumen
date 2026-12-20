from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError

from lumen.material.infrastructure.db.models import MaterialCategoryModel


class TestNameUniqueness:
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
