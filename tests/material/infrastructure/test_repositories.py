from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError

from lumen.material.domain.category import MaterialCategory, MaterialCategoryColor
from lumen.material.domain.material import Material
from lumen.shared.domain.ids import MaterialCategoryId, MaterialId
from lumen.shared.domain.mixins import utcnow
from lumen.shared.errors import ResourceNotFoundError
from lumen.shared.pagination import Page, PageRequest

FIRST_PAGE = PageRequest(page=0, size=10)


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


class TestSaveMaterial:
    # GIVEN a material with a description and a category
    # WHEN it is stored and read back
    # THEN the stored material has the same values
    async def test_round_trips_every_field(
        self, materials, make_material, stored_category, tutor_id
    ):
        material = make_material(description="Bring the workbook", category_id=stored_category.id)

        await materials.create(material)

        stored = await materials.get_for_tutor(tutor_id, material.id)
        assert stored.model_dump() == material.model_dump()

    # GIVEN a stored material
    # WHEN its title is changed and updated
    # THEN the new title is read back, and there is still one material
    async def test_updates_an_existing_material_instead_of_inserting(
        self, materials, material, tutor_id
    ):
        await materials.create(material)

        material.title = "Past simple"
        await materials.update(material)

        assert (await materials.get_for_tutor(tutor_id, material.id)).title == "Past simple"
        assert (await materials.list_for_tutor(tutor_id, None, FIRST_PAGE)).total == 1


class TestGetMaterialForTutor:
    # GIVEN two stored materials of the tutor
    # WHEN one of them is read by id
    # THEN this material is returned
    async def test_finds_the_requested_material(self, materials, make_material, tutor_id):
        requested, other = make_material(), make_material()
        for material in (other, requested):
            await materials.create(material)

        assert await materials.get_for_tutor(tutor_id, requested.id) == requested

    # GIVEN a material of the tutor, first not stored and then stored
    # WHEN another tutor reads it by id
    # THEN both answers are the same "not found" error
    async def test_answers_the_same_for_a_missing_and_a_foreign_material(
        self, materials, material, other_tutor_id
    ):
        with pytest.raises(ResourceNotFoundError) as missing:
            await materials.get_for_tutor(other_tutor_id, material.id)
        await materials.create(material)
        with pytest.raises(ResourceNotFoundError) as foreign:
            await materials.get_for_tutor(other_tutor_id, material.id)

        assert str(missing.value) == str(foreign.value) == f"Material not found: {material.id}"


class TestDeleteMaterial:
    # GIVEN a stored material
    # WHEN it is deleted
    # THEN it can no longer be read
    async def test_removes_the_material(self, materials, material, tutor_id):
        await materials.create(material)

        await materials.delete(material.id)

        assert await materials.get_by_ids(tutor_id, [material.id]) == []

    # GIVEN the id of a material that does not exist
    # WHEN it is deleted
    # THEN nothing happens and no error is raised
    async def test_ignores_an_unknown_material(self, materials):
        await materials.delete(MaterialId(uuid4()))


class TestListMaterialsForTutor:
    # GIVEN two materials created an hour apart
    # WHEN the materials are listed
    # THEN the newer one comes first
    async def test_returns_the_newest_materials_first(self, materials, make_material, tutor_id):
        now = utcnow()
        newer = make_material(created_at=now)
        older = make_material(created_at=now - timedelta(hours=1))
        for material in (newer, older):
            await materials.create(material)

        page = await materials.list_for_tutor(tutor_id, None, FIRST_PAGE)

        assert page == Page(items=[newer, older], total=2)

    # GIVEN a material of the tutor and a material of another tutor
    # WHEN the tutor lists the materials
    # THEN only the own material is returned
    async def test_leaves_out_the_materials_of_another_tutor(
        self, materials, material, make_material, tutor_id, other_tutor_id
    ):
        for stored in (material, make_material(tutor_id=other_tutor_id)):
            await materials.create(stored)

        page = await materials.list_for_tutor(tutor_id, None, FIRST_PAGE)

        assert page == Page(items=[material], total=1)

    # GIVEN a material in a category and a material without one
    # WHEN the list is narrowed to this category
    # THEN only the material in the category is returned
    async def test_narrows_the_list_to_the_category(
        self, materials, make_material, stored_category, tutor_id
    ):
        categorised = make_material(category_id=stored_category.id)
        await materials.create(categorised)
        await materials.create(make_material())

        page = await materials.list_for_tutor(tutor_id, stored_category.id, FIRST_PAGE)

        assert page == Page(items=[categorised], total=1)

    # GIVEN a stored material
    # WHEN the list is narrowed to a category that does not exist
    # THEN the page is empty
    async def test_returns_nothing_for_an_unknown_category(self, materials, material, tutor_id):
        await materials.create(material)

        page = await materials.list_for_tutor(tutor_id, MaterialCategoryId(uuid4()), FIRST_PAGE)

        assert page == Page(items=[], total=0)

    # GIVEN five materials created at the same moment
    # WHEN they are read in pages of two
    # THEN every material comes exactly once, and each page has the total of five
    async def test_pages_through_materials_created_at_the_same_moment(
        self, materials, make_material, tutor_id
    ):
        now = utcnow()
        stored = [make_material(created_at=now) for _ in range(5)]
        for material in stored[::2] + stored[1::2]:
            await materials.create(material)

        pages = [
            await materials.list_for_tutor(tutor_id, None, PageRequest(page=number, size=2))
            for number in range(3)
        ]

        assert [item.id for page in pages for item in page.items] == sorted(
            (material.id for material in stored), reverse=True
        )
        assert [page.total for page in pages] == [5, 5, 5]


class TestGetByIds:
    # GIVEN two stored materials
    # WHEN both are read by their ids
    # THEN both are returned
    async def test_returns_the_requested_materials(self, materials, make_material, tutor_id):
        first = make_material(title="First")
        second = make_material(title="Second")
        await materials.create(first)
        await materials.create(second)

        loaded = await materials.get_by_ids(tutor_id, [first.id, second.id])

        assert {item.id for item in loaded} == {first.id, second.id}

    # GIVEN a stored material of the tutor
    # WHEN another tutor and the owner read it by id
    # THEN the other tutor gets nothing, and the owner gets the material
    async def test_hides_materials_of_another_tutor(
        self, materials, material, tutor_id, other_tutor_id
    ):
        await materials.create(material)

        assert await materials.get_by_ids(other_tutor_id, [material.id]) == []
        assert await materials.get_by_ids(tutor_id, [material.id]) == [material]

    # GIVEN the id of a stored material and an id that does not exist
    # WHEN materials are read by both ids
    # THEN only the stored material is returned
    async def test_skips_unknown_ids(self, materials, material, tutor_id):
        await materials.create(material)

        loaded = await materials.get_by_ids(tutor_id, [material.id, MaterialId(uuid4())])

        assert loaded == [material]

    # GIVEN an empty list of ids
    # WHEN materials are read by it
    # THEN the result is empty
    async def test_returns_nothing_without_ids(self, materials, tutor_id):
        assert await materials.get_by_ids(tutor_id, []) == []


class TestSaveCategory:
    # GIVEN a category with a name and a colour
    # WHEN it is stored and read back
    # THEN the stored category has the same values
    async def test_round_trips_every_field(self, categories, make_category, tutor_id):
        category = make_category(name="Vocabulary", color=MaterialCategoryColor.PINK)

        await categories.create(category)

        stored = await categories.get_for_tutor(tutor_id, category.id)
        assert stored.model_dump() == category.model_dump()

    # GIVEN a stored category
    # WHEN its name and colour are changed and updated
    # THEN the list holds one category with the new values
    async def test_updates_an_existing_category_instead_of_inserting(
        self, categories, tutor_id, stored_category
    ):
        stored_category.update(name="Vocabulary", color=MaterialCategoryColor.TEAL)
        await categories.update(stored_category)

        listed = await categories.list_for_tutor(tutor_id)
        assert [(item.name, item.color) for item in listed] == [
            ("Vocabulary", MaterialCategoryColor.TEAL)
        ]

    # GIVEN a stored category
    # WHEN a category with the same name in upper case is stored
    # THEN the database refuses it
    async def test_rejects_a_duplicate_name_of_another_casing(
        self, categories, make_category, stored_category
    ):
        with pytest.raises(IntegrityError):
            await categories.create(make_category(name=stored_category.name.upper()))


class TestGetCategoryForTutor:
    # GIVEN two stored categories of the tutor
    # WHEN one of them is read by id
    # THEN this category is returned
    async def test_finds_the_requested_category(
        self, categories, make_category, stored_category, tutor_id
    ):
        await categories.create(make_category(name="Vocabulary"))

        assert await categories.get_for_tutor(tutor_id, stored_category.id) == stored_category

    # GIVEN a category of the tutor, first not stored and then stored
    # WHEN another tutor reads it by id
    # THEN both answers are the same "not found" error
    async def test_answers_the_same_for_a_missing_and_a_foreign_category(
        self, categories, make_category, other_tutor_id
    ):
        category = make_category()
        with pytest.raises(ResourceNotFoundError) as missing:
            await categories.get_for_tutor(other_tutor_id, category.id)
        await categories.create(category)
        with pytest.raises(ResourceNotFoundError) as foreign:
            await categories.get_for_tutor(other_tutor_id, category.id)

        assert (
            str(missing.value)
            == str(foreign.value)
            == f"Material category not found: {category.id}"
        )


class TestDeleteCategory:
    # GIVEN a stored category
    # WHEN it is deleted
    # THEN it no longer exists
    async def test_removes_the_category(self, categories, stored_category, tutor_id):
        await categories.delete(stored_category.id)

        assert await categories.exists(tutor_id, stored_category.id) is False

    # GIVEN a stored category with a material in it
    # WHEN the category is deleted
    # THEN the material stays without a category
    async def test_detaches_the_materials_of_the_removed_category(
        self, categories, materials, make_material, stored_category, tutor_id
    ):
        material = make_material(category_id=stored_category.id)
        await materials.create(material)

        await categories.delete(stored_category.id)

        assert (await materials.get_for_tutor(tutor_id, material.id)).category_id is None


class TestListCategoriesForTutor:
    # GIVEN two categories whose names start with a lower and an upper case letter
    # WHEN the categories are listed
    # THEN they are ordered by name, and the case does not matter
    async def test_orders_the_categories_by_name_ignoring_case(
        self, categories, make_category, tutor_id
    ):
        await categories.create(make_category(name="vocabulary"))
        await categories.create(make_category(name="Grammar"))

        listed = await categories.list_for_tutor(tutor_id)

        assert [item.name for item in listed] == ["Grammar", "vocabulary"]

    # GIVEN a stored category of the tutor
    # WHEN another tutor lists the categories
    # THEN the list is empty
    async def test_hides_categories_of_another_tutor(
        self, categories, other_tutor_id, stored_category
    ):
        assert await categories.list_for_tutor(other_tutor_id) == []


class TestExists:
    # GIVEN a stored category of the tutor
    # WHEN the tutor checks that it exists
    # THEN the answer is yes
    async def test_finds_a_category_of_the_tutor(self, categories, tutor_id, stored_category):
        assert await categories.exists(tutor_id, stored_category.id) is True

    # GIVEN a stored category of the tutor
    # WHEN another tutor checks that it exists
    # THEN the answer is no
    async def test_hides_a_category_of_another_tutor(
        self, categories, other_tutor_id, stored_category
    ):
        assert await categories.exists(other_tutor_id, stored_category.id) is False

    # GIVEN the id of a category that does not exist
    # WHEN the tutor checks that it exists
    # THEN the answer is no
    async def test_rejects_an_unknown_category(self, categories, tutor_id):
        assert await categories.exists(tutor_id, MaterialCategoryId(uuid4())) is False


class TestExistsWithName:
    # GIVEN a stored category named Grammar
    # WHEN the tutor checks this name in different letter cases
    # THEN the name is found in each of them
    @pytest.mark.parametrize("name", ["Grammar", "grammar", "GRAMMAR"])
    async def test_matches_the_name_ignoring_case(
        self, categories, tutor_id, stored_category, name
    ):
        assert await categories.exists_with_name(tutor_id, name) is True

    # GIVEN a tutor with one category
    # WHEN the tutor checks a name that no category has
    # THEN the name is not found
    async def test_rejects_a_name_nobody_uses(self, categories, tutor_id, stored_category):
        assert await categories.exists_with_name(tutor_id, "Vocabulary") is False

    # GIVEN a stored category of the tutor
    # WHEN another tutor checks its name
    # THEN the name is not found
    async def test_hides_a_name_of_another_tutor(self, categories, other_tutor_id, stored_category):
        assert await categories.exists_with_name(other_tutor_id, "Grammar") is False
