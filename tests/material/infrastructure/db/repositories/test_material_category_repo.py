from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError

from lumen.material.domain.enums import MaterialCategoryColor
from lumen.shared.domain.ids import MaterialCategoryId


class TestSave:
    async def test_round_trips_a_category(self, categories, stored_category):
        assert await categories.get_by_id(stored_category.id) == stored_category

    async def test_updates_an_existing_category_instead_of_inserting(
        self, categories, tutor_id, stored_category
    ):
        stored_category.update(name="Vocabulary", color=MaterialCategoryColor.TEAL)
        await categories.update(stored_category)

        listed = await categories.list_by_tutor(tutor_id)
        assert [(item.name, item.color) for item in listed] == [
            ("Vocabulary", MaterialCategoryColor.TEAL)
        ]

    async def test_round_trips_the_colour(self, categories, make_category):
        category = make_category(name="Vocabulary", color=MaterialCategoryColor.PINK)
        await categories.create(category)

        assert (await categories.get_by_id(category.id)).color is MaterialCategoryColor.PINK

    async def test_defaults_to_the_neutral_colour(self, categories, stored_category):
        assert (await categories.get_by_id(stored_category.id)).color is MaterialCategoryColor.SLATE

    async def test_returns_nothing_for_an_unknown_category(self, categories):
        assert await categories.get_by_id(MaterialCategoryId(uuid4())) is None

    async def test_rejects_a_duplicate_name_of_another_casing(
        self, categories, make_category, stored_category
    ):
        with pytest.raises(IntegrityError):
            await categories.create(make_category(name=stored_category.name.upper()))


class TestDelete:
    async def test_removes_the_category(self, categories, stored_category):
        await categories.delete(stored_category.id)

        assert await categories.get_by_id(stored_category.id) is None

    async def test_detaches_the_materials_of_the_removed_category(
        self, categories, materials, make_material, stored_category
    ):
        material = make_material(category_id=stored_category.id)
        await materials.create(material)

        await categories.delete(stored_category.id)

        assert (await materials.get_by_id(material.id)).category_id is None


class TestListByTutor:
    async def test_orders_the_categories_by_name_ignoring_case(
        self, categories, make_category, tutor_id
    ):
        await categories.create(make_category(name="vocabulary"))
        await categories.create(make_category(name="Grammar"))

        listed = await categories.list_by_tutor(tutor_id)

        assert [item.name for item in listed] == ["Grammar", "vocabulary"]

    async def test_hides_categories_of_another_tutor(
        self, categories, other_tutor_id, stored_category
    ):
        assert await categories.list_by_tutor(other_tutor_id) == []


class TestExists:
    async def test_finds_a_category_of_the_tutor(self, categories, tutor_id, stored_category):
        assert await categories.exists(tutor_id, stored_category.id) is True

    async def test_hides_a_category_of_another_tutor(
        self, categories, other_tutor_id, stored_category
    ):
        assert await categories.exists(other_tutor_id, stored_category.id) is False

    async def test_rejects_an_unknown_category(self, categories, tutor_id):
        assert await categories.exists(tutor_id, MaterialCategoryId(uuid4())) is False


class TestExistsWithName:
    @pytest.mark.parametrize("name", ["Grammar", "grammar", "GRAMMAR"])
    async def test_matches_the_name_ignoring_case(
        self, categories, tutor_id, stored_category, name
    ):
        assert await categories.exists_with_name(tutor_id, name) is True

    async def test_rejects_a_name_nobody_uses(self, categories, tutor_id, stored_category):
        assert await categories.exists_with_name(tutor_id, "Vocabulary") is False

    async def test_hides_a_name_of_another_tutor(self, categories, other_tutor_id, stored_category):
        assert await categories.exists_with_name(other_tutor_id, "Grammar") is False
