from decimal import Decimal
from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError

from lumen.core.errors import ResourceNotFoundError
from lumen.shared.domain.ids import MaterialId, UserId, WorkspaceId
from lumen.shared.domain.value_objects import Money
from lumen.workspace.domain.workspace import WorkspaceMaterial, WorkspaceMembership, WorkspaceStatus

PRICE = Money(amount=Decimal("150.00"), currency="PLN")


@pytest.fixture
async def stored_workspaces(workspaces, make_workspace):
    built = []
    for index in range(3):
        workspace = make_workspace(name=f"Class {index}")
        if index == 0:
            workspace.archive()
        await workspaces.create(workspace)
        built.append(workspace)
    return built


@pytest.fixture
async def stored_workspace(workspaces, workspace):
    await workspaces.create(workspace)
    return workspace


@pytest.fixture
def make_membership(stored_workspace, roster_entry):
    def build(**overrides) -> WorkspaceMembership:
        defaults = {"workspace_id": stored_workspace.id, "tutor_student_id": roster_entry.id}
        return WorkspaceMembership(**(defaults | overrides))

    return build


@pytest.fixture
async def removed_membership(memberships, make_membership) -> WorkspaceMembership:
    membership = make_membership()
    await memberships.create(membership)
    membership.remove()
    await memberships.update(membership)
    return membership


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


async def count_rows(session, workspace_id) -> int:
    return (
        await session.execute(
            sa.text("SELECT count(*) FROM workspace_student WHERE workspace_id = :id"),
            {"id": workspace_id},
        )
    ).scalar_one()


class TestSaveWorkspace:
    @pytest.mark.parametrize(
        "fields",
        [{"description": "Evening group", "lesson_price": PRICE}, {}],
        ids=["filled", "empty"],
    )
    async def test_round_trips_every_field(self, workspaces, make_workspace, tutor_id, fields):
        workspace = make_workspace(name="Physics", status=WorkspaceStatus.ARCHIVED, **fields)

        await workspaces.create(workspace)

        stored = await workspaces.get_for_tutor(tutor_id, workspace.id)
        assert stored.model_dump() == workspace.model_dump()

    async def test_updates_an_existing_workspace_instead_of_inserting(
        self, workspaces, workspace, tutor_id
    ):
        await workspaces.create(workspace)

        workspace.update(name="Physics", description=None, lesson_price=None)
        await workspaces.update(workspace)

        assert (await workspaces.get_for_tutor(tutor_id, workspace.id)).name == "Physics"
        assert await workspaces.count_by_ids([workspace.id], None) == 1


class TestGetForTutor:
    async def test_answers_a_foreign_id_like_a_missing_one(
        self, workspaces, stored_workspace, tutor_id, other_tutor_id
    ):
        unknown = WorkspaceId(uuid4())

        with pytest.raises(ResourceNotFoundError) as foreign:
            await workspaces.get_for_tutor(other_tutor_id, stored_workspace.id)
        with pytest.raises(ResourceNotFoundError) as missing:
            await workspaces.get_for_tutor(tutor_id, unknown)

        assert str(foreign.value) == f"Workspace not found: {stored_workspace.id}"
        assert str(missing.value) == f"Workspace not found: {unknown}"


class TestGetForStudent:
    async def test_finds_the_workspace_of_a_member(
        self, workspaces, memberships, make_membership, stored_workspace, roster_entry
    ):
        await memberships.create(make_membership())

        found = await workspaces.get_for_student([roster_entry.id], stored_workspace.id)

        assert found.model_dump() == stored_workspace.model_dump()

    async def test_finds_an_archived_workspace(
        self, workspaces, memberships, make_membership, stored_workspace, roster_entry
    ):
        await memberships.create(make_membership())
        stored_workspace.archive()
        await workspaces.update(stored_workspace)

        found = await workspaces.get_for_student([roster_entry.id], stored_workspace.id)

        assert found.status is WorkspaceStatus.ARCHIVED

    async def test_finds_the_workspace_of_a_student_added_again(
        self,
        workspaces,
        memberships,
        make_membership,
        removed_membership,
        stored_workspace,
        roster_entry,
    ):
        await memberships.create(make_membership())

        found = await workspaces.get_for_student([roster_entry.id], stored_workspace.id)

        assert found == stored_workspace

    async def test_answers_a_workspace_out_of_reach_like_a_missing_one(
        self,
        workspaces,
        memberships,
        make_membership,
        make_workspace,
        stored_workspace,
        roster_entry,
        other_roster_entry,
    ):
        elsewhere = make_workspace(name="Physics")
        await workspaces.create(elsewhere)
        await memberships.create(make_membership())
        unknown = WorkspaceId(uuid4())

        for tutor_student_ids, workspace_id in (
            ([other_roster_entry.id], stored_workspace.id),
            ([roster_entry.id], elsewhere.id),
            ([], stored_workspace.id),
            ([roster_entry.id], unknown),
        ):
            with pytest.raises(ResourceNotFoundError) as hidden:
                await workspaces.get_for_student(tutor_student_ids, workspace_id)
            assert str(hidden.value) == f"Workspace not found: {workspace_id}"

    async def test_hides_the_workspace_the_student_left(
        self, workspaces, removed_membership, stored_workspace, roster_entry
    ):
        with pytest.raises(ResourceNotFoundError) as hidden:
            await workspaces.get_for_student([roster_entry.id], stored_workspace.id)

        assert str(hidden.value) == f"Workspace not found: {stored_workspace.id}"


class TestListByIds:
    async def test_returns_only_the_given_workspaces(self, workspaces, stored_workspaces):
        wanted = [stored_workspaces[1].id, stored_workspaces[2].id]

        listed = await workspaces.list_by_ids(wanted, None, 20, 0)

        assert {item.id for item in listed} == set(wanted)

    async def test_filters_by_status(self, workspaces, stored_workspaces):
        ids = [item.id for item in stored_workspaces]

        active = await workspaces.list_by_ids(ids, WorkspaceStatus.ACTIVE, 20, 0)
        archived = await workspaces.list_by_ids(ids, WorkspaceStatus.ARCHIVED, 20, 0)

        assert len(active) == 2
        assert [item.id for item in archived] == [stored_workspaces[0].id]

    async def test_orders_by_newest_first(self, workspaces, stored_workspaces):
        listed = await workspaces.list_by_ids([item.id for item in stored_workspaces], None, 20, 0)

        assert [item.created_at for item in listed] == sorted(
            (item.created_at for item in listed), reverse=True
        )

    async def test_applies_the_limit_and_offset(self, workspaces, stored_workspaces):
        ids = [item.id for item in stored_workspaces]

        page = await workspaces.list_by_ids(ids, None, 2, 0)
        rest = await workspaces.list_by_ids(ids, None, 2, 2)

        assert len(page) == 2
        assert len(rest) == 1
        assert {item.id for item in page + rest} == set(ids)

    async def test_returns_nothing_for_no_ids(self, workspaces, stored_workspaces):
        assert await workspaces.list_by_ids([], None, 20, 0) == []


class TestCountByIds:
    async def test_counts_only_the_given_workspaces(self, workspaces, stored_workspaces):
        ids = [item.id for item in stored_workspaces]

        assert await workspaces.count_by_ids(ids[1:], None) == 2
        assert await workspaces.count_by_ids(ids, WorkspaceStatus.ARCHIVED) == 1

    async def test_counts_zero_for_no_ids(self, workspaces, stored_workspaces):
        assert await workspaces.count_by_ids([], None) == 0


class TestWorkspaceCascade:
    async def test_drops_the_workspace_with_its_tutor(
        self, workspaces, workspace, session, tutor_id
    ):
        await workspaces.create(workspace)

        await session.execute(
            sa.text('DELETE FROM "user" WHERE id = :id'), {"id": UserId(tutor_id)}
        )

        with pytest.raises(ResourceNotFoundError):
            await workspaces.get_for_tutor(tutor_id, workspace.id)


class TestGetWorkspaceIdsByMembers:
    @pytest.fixture
    async def membership(self, memberships, stored_workspace, roster_entry):
        membership = WorkspaceMembership(
            workspace_id=stored_workspace.id, tutor_student_id=roster_entry.id
        )
        await memberships.create(membership)
        return membership

    async def test_finds_the_workspace_of_a_member(
        self, workspaces, membership, stored_workspace, roster_entry
    ):
        assert await workspaces.get_workspace_ids_by_members([roster_entry.id]) == [
            stored_workspace.id
        ]

    async def test_lists_a_workspace_once_for_several_members(
        self,
        workspaces,
        memberships,
        membership,
        stored_workspace,
        roster_entry,
        other_roster_entry,
    ):
        await memberships.create(
            WorkspaceMembership(
                workspace_id=stored_workspace.id, tutor_student_id=other_roster_entry.id
            )
        )

        assert await workspaces.get_workspace_ids_by_members(
            [roster_entry.id, other_roster_entry.id]
        ) == [stored_workspace.id]

    async def test_forgets_a_removed_member(
        self, workspaces, memberships, membership, roster_entry
    ):
        membership.remove()
        await memberships.update(membership)

        assert await workspaces.get_workspace_ids_by_members([roster_entry.id]) == []

    async def test_ignores_another_member(self, workspaces, membership, other_roster_entry):
        assert await workspaces.get_workspace_ids_by_members([other_roster_entry.id]) == []

    async def test_returns_nothing_for_no_members(self, workspaces, membership):
        assert await workspaces.get_workspace_ids_by_members([]) == []


class TestSaveMembership:
    async def test_round_trips_a_membership(self, memberships, make_membership, stored_workspace):
        membership = make_membership()

        await memberships.create(membership)

        assert await memberships.list_active(stored_workspace.id) == [membership]

    async def test_preserves_the_join_time(self, memberships, make_membership, stored_workspace):
        membership = make_membership()

        await memberships.create(membership)

        stored = (await memberships.list_active(stored_workspace.id))[0]
        assert stored.added_at == membership.added_at


class TestUpdate:
    async def test_keeps_the_removed_row(self, removed_membership, session):
        stored = (
            await session.execute(
                sa.text("SELECT removed_at FROM workspace_student WHERE id = :id"),
                {"id": removed_membership.id},
            )
        ).scalar_one()

        assert stored == removed_membership.removed_at


class TestGetActive:
    async def test_finds_an_active_membership(
        self, memberships, make_membership, stored_workspace, roster_entry
    ):
        membership = make_membership()
        await memberships.create(membership)

        assert await memberships.get_active(stored_workspace.id, roster_entry.id) == membership

    async def test_answers_none_for_an_unknown_membership(
        self, memberships, stored_workspace, roster_entry
    ):
        assert await memberships.get_active(stored_workspace.id, roster_entry.id) is None

    async def test_ignores_a_removed_membership(
        self, memberships, removed_membership, stored_workspace, roster_entry
    ):
        assert await memberships.get_active(stored_workspace.id, roster_entry.id) is None

    async def test_does_not_leak_across_students(
        self, memberships, make_membership, stored_workspace, other_roster_entry
    ):
        await memberships.create(make_membership())

        assert await memberships.get_active(stored_workspace.id, other_roster_entry.id) is None


class TestListActive:
    async def test_orders_by_the_join_time(
        self, memberships, make_membership, stored_workspace, other_roster_entry
    ):
        first = make_membership()
        second = make_membership(tutor_student_id=other_roster_entry.id)
        await memberships.create(second)
        await memberships.create(first)

        listed = await memberships.list_active(stored_workspace.id)

        assert [item.added_at for item in listed] == sorted(item.added_at for item in listed)

    async def test_returns_nothing_for_an_empty_workspace(self, memberships, stored_workspace):
        assert await memberships.list_active(stored_workspace.id) == []

    async def test_leaves_out_removed_members(
        self, memberships, make_membership, removed_membership, stored_workspace, other_roster_entry
    ):
        remaining = make_membership(tutor_student_id=other_roster_entry.id)
        await memberships.create(remaining)

        assert await memberships.list_active(stored_workspace.id) == [remaining]


class TestHistory:
    async def test_adds_again_a_removed_student_as_a_new_row(
        self, memberships, make_membership, removed_membership, session, stored_workspace
    ):
        again = make_membership()

        await memberships.create(again)

        assert await memberships.list_active(stored_workspace.id) == [again]
        assert await count_rows(session, stored_workspace.id) == 2

    async def test_rejects_a_second_active_membership(
        self, memberships, make_membership, stored_workspace
    ):
        await memberships.create(make_membership())

        with pytest.raises(IntegrityError):
            await memberships.create(make_membership())


class TestListByTutor:
    async def test_includes_removed_memberships(
        self, memberships, make_membership, removed_membership, tutor_id
    ):
        again = make_membership()
        await memberships.create(again)

        assert await memberships.list_by_tutor(tutor_id) == [removed_membership, again]

    async def test_skips_the_workspaces_of_another_tutor(
        self, memberships, workspaces, make_workspace, roster_entry, other_tutor_id, tutor_id
    ):
        foreign = make_workspace(tutor_id=other_tutor_id, name="Physics")
        await workspaces.create(foreign)
        await memberships.create(
            WorkspaceMembership(workspace_id=foreign.id, tutor_student_id=roster_entry.id)
        )

        assert await memberships.list_by_tutor(tutor_id) == []


class TestMembershipCascade:
    async def test_drops_the_row_with_the_workspace(
        self, memberships, make_membership, session, stored_workspace
    ):
        await memberships.create(make_membership())

        await session.execute(
            sa.text("DELETE FROM workspace WHERE id = :id"), {"id": stored_workspace.id}
        )

        assert await count_rows(session, stored_workspace.id) == 0

    async def test_drops_the_row_with_the_roster_entry(
        self, memberships, make_membership, session, stored_workspace, roster_entry
    ):
        await memberships.create(make_membership())

        await session.execute(
            sa.text("DELETE FROM tutor_student WHERE id = :id"), {"id": roster_entry.id}
        )

        assert await count_rows(session, stored_workspace.id) == 0

    async def test_drops_the_row_with_the_student(
        self, memberships, make_membership, session, stored_workspace, student_id
    ):
        await memberships.create(make_membership())

        await session.execute(
            sa.text('DELETE FROM "user" WHERE id = :id'), {"id": UserId(student_id)}
        )

        assert await count_rows(session, stored_workspace.id) == 0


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


class TestMaterialCascade:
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
