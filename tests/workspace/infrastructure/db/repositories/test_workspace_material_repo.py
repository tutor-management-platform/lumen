from uuid import uuid4

import pytest
import sqlalchemy as sa

from lumen.shared.domain.ids import MaterialId
from lumen.workspace.domain.workspace import WorkspaceMaterial


@pytest.fixture
async def stored_workspace(workspaces, workspace):
    await workspaces.create(workspace)
    return workspace


@pytest.fixture
async def stored_material(materials, material):
    await materials.create(material)
    return material


@pytest.fixture
async def other_stored_material(materials, make_material):
    other = make_material(title="Past simple", file_name="past-simple.pdf")
    await materials.create(other)
    return other


@pytest.fixture
def make_attachment(stored_workspace, stored_material):
    def build(**overrides) -> WorkspaceMaterial:
        defaults = {"workspace_id": stored_workspace.id, "material_id": stored_material.id}
        return WorkspaceMaterial(**(defaults | overrides))

    return build


class TestCreate:
    async def test_round_trips_an_attachment(self, attachments, make_attachment, stored_workspace):
        attachment = make_attachment()

        await attachments.create(attachment)

        assert await attachments.list_by_workspace(stored_workspace.id, 10, 0) == [attachment]

    async def test_preserves_the_attach_time(self, attachments, make_attachment, stored_workspace):
        attachment = make_attachment()

        await attachments.create(attachment)

        stored = (await attachments.list_by_workspace(stored_workspace.id, 10, 0))[0]
        assert stored.attached_at == attachment.attached_at


class TestExists:
    async def test_finds_a_stored_attachment(
        self, attachments, make_attachment, stored_workspace, stored_material
    ):
        await attachments.create(make_attachment())

        assert await attachments.exists(stored_workspace.id, stored_material.id) is True

    async def test_rejects_an_unknown_attachment(
        self, attachments, stored_workspace, stored_material
    ):
        assert await attachments.exists(stored_workspace.id, stored_material.id) is False

    async def test_does_not_leak_across_materials(
        self, attachments, make_attachment, stored_workspace, other_stored_material
    ):
        await attachments.create(make_attachment())

        assert await attachments.exists(stored_workspace.id, other_stored_material.id) is False


class TestListByWorkspace:
    async def test_returns_the_newest_attachment_first(
        self, attachments, make_attachment, stored_workspace, other_stored_material
    ):
        older = make_attachment()
        newer = make_attachment(material_id=other_stored_material.id)
        await attachments.create(older)
        await attachments.create(newer)

        listed = await attachments.list_by_workspace(stored_workspace.id, 10, 0)

        assert [item.attached_at for item in listed] == sorted(
            (item.attached_at for item in listed), reverse=True
        )

    @pytest.mark.parametrize(("limit", "offset", "expected"), [(1, 0, 1), (1, 1, 1), (10, 2, 0)])
    async def test_pages_through_the_attachments(
        self,
        attachments,
        make_attachment,
        stored_workspace,
        other_stored_material,
        limit,
        offset,
        expected,
    ):
        await attachments.create(make_attachment())
        await attachments.create(make_attachment(material_id=other_stored_material.id))

        listed = await attachments.list_by_workspace(stored_workspace.id, limit, offset)

        assert len(listed) == expected
        assert await attachments.count_by_workspace(stored_workspace.id) == 2

    async def test_returns_nothing_for_a_workspace_without_materials(
        self, attachments, stored_workspace
    ):
        assert await attachments.list_by_workspace(stored_workspace.id, 10, 0) == []
        assert await attachments.count_by_workspace(stored_workspace.id) == 0


class TestDelete:
    async def test_removes_the_attachment(
        self, attachments, make_attachment, stored_workspace, stored_material
    ):
        await attachments.create(make_attachment())

        await attachments.delete(stored_workspace.id, stored_material.id)

        assert await attachments.list_by_workspace(stored_workspace.id, 10, 0) == []

    async def test_stays_quiet_for_an_unknown_attachment(self, attachments, stored_workspace):
        await attachments.delete(stored_workspace.id, MaterialId(uuid4()))

    async def test_leaves_the_other_materials_alone(
        self,
        attachments,
        make_attachment,
        stored_workspace,
        stored_material,
        other_stored_material,
    ):
        await attachments.create(make_attachment())
        await attachments.create(make_attachment(material_id=other_stored_material.id))

        await attachments.delete(stored_workspace.id, stored_material.id)

        listed = await attachments.list_by_workspace(stored_workspace.id, 10, 0)
        assert [item.material_id for item in listed] == [other_stored_material.id]


class TestCascade:
    async def test_drops_the_row_with_the_material(
        self, attachments, make_attachment, materials, stored_workspace, stored_material
    ):
        await attachments.create(make_attachment())

        await materials.delete(stored_material.id)

        assert await attachments.list_by_workspace(stored_workspace.id, 10, 0) == []

    async def test_drops_the_row_with_the_workspace(
        self, attachments, make_attachment, session, stored_workspace
    ):
        await attachments.create(make_attachment())

        await session.execute(
            sa.text("DELETE FROM workspace WHERE id = :id"), {"id": stored_workspace.id}
        )

        assert await attachments.list_by_workspace(stored_workspace.id, 10, 0) == []
