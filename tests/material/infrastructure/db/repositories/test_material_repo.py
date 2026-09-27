from uuid import uuid4

import pytest

from lumen.shared.domain.ids import MaterialCategoryId, MaterialId


class TestSave:
    async def test_round_trips_a_material(self, materials, material):
        await materials.create(material)

        assert await materials.get_by_id(material.id) == material

    async def test_round_trips_every_field(self, materials, make_material, stored_category):
        material = make_material(description="Bring the workbook", category_id=stored_category.id)

        await materials.create(material)
        loaded = await materials.get_by_id(material.id)

        assert loaded.description == "Bring the workbook"
        assert loaded.category_id == stored_category.id
        assert loaded.file_size_bytes == 24_576
        assert loaded.s3_object_key == "materials/ada/present-perfect.pdf"

    async def test_updates_an_existing_material_instead_of_inserting(
        self, materials, material, tutor_id
    ):
        await materials.create(material)

        material.title = "Past simple"
        await materials.update(material)

        assert (await materials.get_by_id(material.id)).title == "Past simple"
        assert await materials.count_by_tutor(tutor_id, None) == 1

    async def test_returns_nothing_for_an_unknown_material(self, materials):
        assert await materials.get_by_id(MaterialId(uuid4())) is None


class TestDelete:
    async def test_removes_the_material(self, materials, material):
        await materials.create(material)

        await materials.delete(material.id)

        assert await materials.get_by_id(material.id) is None

    async def test_ignores_an_unknown_material(self, materials):
        await materials.delete(MaterialId(uuid4()))


class TestListByTutor:
    async def test_returns_the_newest_materials_first(self, materials, make_material, tutor_id):
        older = make_material(title="Older")
        newer = make_material(title="Newer")
        await materials.create(older)
        await materials.create(newer)

        listed = await materials.list_by_tutor(tutor_id, None, 10, 0)

        assert [item.title for item in listed] == ["Newer", "Older"]

    async def test_hides_materials_of_another_tutor(self, materials, make_material, other_tutor_id):
        await materials.create(make_material())

        assert await materials.list_by_tutor(other_tutor_id, None, 10, 0) == []
        assert await materials.count_by_tutor(other_tutor_id, None) == 0

    async def test_narrows_the_list_to_the_category(
        self, materials, make_material, stored_category, tutor_id
    ):
        categorised = make_material(category_id=stored_category.id)
        await materials.create(categorised)
        await materials.create(make_material())

        listed = await materials.list_by_tutor(tutor_id, stored_category.id, 10, 0)

        assert [item.id for item in listed] == [categorised.id]
        assert await materials.count_by_tutor(tutor_id, stored_category.id) == 1

    async def test_returns_nothing_for_an_unknown_category(self, materials, material, tutor_id):
        await materials.create(material)

        assert await materials.list_by_tutor(tutor_id, MaterialCategoryId(uuid4()), 10, 0) == []

    @pytest.mark.parametrize(
        ("limit", "offset", "expected"), [(1, 0, ["Newer"]), (1, 1, ["Older"]), (10, 2, [])]
    )
    async def test_pages_through_the_materials(
        self, materials, make_material, tutor_id, limit, offset, expected
    ):
        await materials.create(make_material(title="Older"))
        await materials.create(make_material(title="Newer"))

        listed = await materials.list_by_tutor(tutor_id, None, limit, offset)

        assert [item.title for item in listed] == expected
        assert await materials.count_by_tutor(tutor_id, None) == 2


class TestGetByIds:
    async def test_returns_the_requested_materials(self, materials, make_material, tutor_id):
        first = make_material(title="First")
        second = make_material(title="Second")
        await materials.create(first)
        await materials.create(second)

        loaded = await materials.get_by_ids(tutor_id, [first.id, second.id])

        assert {item.id for item in loaded} == {first.id, second.id}

    async def test_hides_materials_of_another_tutor(
        self, materials, material, tutor_id, other_tutor_id
    ):
        await materials.create(material)

        assert await materials.get_by_ids(other_tutor_id, [material.id]) == []
        assert await materials.get_by_ids(tutor_id, [material.id]) == [material]

    async def test_skips_unknown_ids(self, materials, material, tutor_id):
        await materials.create(material)

        loaded = await materials.get_by_ids(tutor_id, [material.id, MaterialId(uuid4())])

        assert loaded == [material]

    async def test_returns_nothing_without_ids(self, materials, tutor_id):
        assert await materials.get_by_ids(tutor_id, []) == []
