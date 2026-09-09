from uuid import uuid4

from lumen.shared.domain.ids import MaterialCategoryId


class TestExists:
    async def test_finds_a_category_of_the_tutor(self, categories, tutor_id, stored_category):
        assert await categories.exists(tutor_id, stored_category.id) is True

    async def test_hides_a_category_of_another_tutor(
        self, categories, other_tutor_id, stored_category
    ):
        assert await categories.exists(other_tutor_id, stored_category.id) is False

    async def test_rejects_an_unknown_category(self, categories, tutor_id):
        assert await categories.exists(tutor_id, MaterialCategoryId(uuid4())) is False
