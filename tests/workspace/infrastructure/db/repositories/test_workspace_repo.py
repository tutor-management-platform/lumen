from decimal import Decimal
from uuid import uuid4

import pytest
import sqlalchemy as sa

from lumen.shared.domain.ids import UserId, WorkspaceId
from lumen.shared.domain.value_objects import Money
from lumen.workspace.domain.entities import WorkspaceMembership
from lumen.workspace.domain.enums import WorkspaceStatus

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


class TestSave:
    async def test_round_trips_a_new_workspace(self, workspaces, workspace):
        await workspaces.create(workspace)

        assert await workspaces.get_by_id(workspace.id) == workspace

    async def test_round_trips_every_field(self, workspaces, workspace):
        workspace.update(name="Physics", description="Evening group", lesson_price=PRICE)
        workspace.archive()

        await workspaces.create(workspace)
        loaded = await workspaces.get_by_id(workspace.id)

        assert loaded.name == "Physics"
        assert loaded.description == "Evening group"
        assert loaded.lesson_price == PRICE
        assert loaded.status is WorkspaceStatus.ARCHIVED

    async def test_keeps_a_missing_price_empty(self, workspaces, workspace):
        await workspaces.create(workspace)

        assert (await workspaces.get_by_id(workspace.id)).lesson_price is None

    async def test_updates_an_existing_workspace_instead_of_inserting(
        self, workspaces, workspace, tutor_id
    ):
        await workspaces.create(workspace)

        workspace.update(name="Physics", description=None, lesson_price=None)
        await workspaces.update(workspace)

        assert (await workspaces.get_by_id(workspace.id)).name == "Physics"
        assert await workspaces.count_by_ids([workspace.id], None) == 1

    async def test_answers_none_for_an_unknown_id(self, workspaces):
        assert await workspaces.get_by_id(WorkspaceId(uuid4())) is None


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


class TestCascade:
    async def test_drops_the_workspace_with_its_tutor(
        self, workspaces, workspace, session, tutor_id
    ):
        await workspaces.create(workspace)

        await session.execute(
            sa.text('DELETE FROM "user" WHERE id = :id'), {"id": UserId(tutor_id)}
        )

        assert await workspaces.get_by_id(workspace.id) is None


class TestGetWorkspaceIdsByMembers:
    @pytest.fixture
    async def stored_workspace(self, workspaces, workspace):
        await workspaces.create(workspace)
        return workspace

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
