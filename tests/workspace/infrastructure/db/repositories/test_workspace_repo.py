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
        assert await workspaces.count_by_tutor(tutor_id, None) == 1

    async def test_answers_none_for_an_unknown_id(self, workspaces):
        assert await workspaces.get_by_id(WorkspaceId(uuid4())) is None


class TestListByTutor:
    async def test_returns_everything_without_a_filter(
        self, workspaces, stored_workspaces, tutor_id
    ):
        assert len(await workspaces.list_by_tutor(tutor_id, None, 20, 0)) == 3

    async def test_filters_by_status(self, workspaces, stored_workspaces, tutor_id):
        active = await workspaces.list_by_tutor(tutor_id, WorkspaceStatus.ACTIVE, 20, 0)
        archived = await workspaces.list_by_tutor(tutor_id, WorkspaceStatus.ARCHIVED, 20, 0)

        assert len(active) == 2
        assert len(archived) == 1

    async def test_orders_by_newest_first(self, workspaces, stored_workspaces, tutor_id):
        listed = await workspaces.list_by_tutor(tutor_id, None, 20, 0)

        assert [item.created_at for item in listed] == sorted(
            (item.created_at for item in listed), reverse=True
        )

    async def test_applies_the_limit_and_offset(self, workspaces, stored_workspaces, tutor_id):
        page = await workspaces.list_by_tutor(tutor_id, None, 2, 0)
        rest = await workspaces.list_by_tutor(tutor_id, None, 2, 2)

        assert len(page) == 2
        assert len(rest) == 1

    async def test_ignores_another_tutor(self, workspaces, stored_workspaces, other_tutor_id):
        assert await workspaces.list_by_tutor(other_tutor_id, None, 20, 0) == []


class TestCountByTutor:
    async def test_counts_the_matching_rows(self, workspaces, stored_workspaces, tutor_id):
        assert await workspaces.count_by_tutor(tutor_id, None) == 3
        assert await workspaces.count_by_tutor(tutor_id, WorkspaceStatus.ARCHIVED) == 1

    async def test_counts_zero_for_a_fresh_tutor(self, workspaces, other_tutor_id):
        assert await workspaces.count_by_tutor(other_tutor_id, None) == 0


class TestCascade:
    async def test_drops_the_workspace_with_its_tutor(
        self, workspaces, workspace, session, tutor_id
    ):
        await workspaces.create(workspace)

        await session.execute(
            sa.text('DELETE FROM "user" WHERE id = :id'), {"id": UserId(tutor_id)}
        )

        assert await workspaces.get_by_id(workspace.id) is None


class TestGetWorkspaceIdsByStudent:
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
        self, workspaces, membership, stored_workspace, student_id
    ):
        assert await workspaces.get_workspace_ids_by_student(student_id) == [stored_workspace.id]

    async def test_forgets_a_removed_member(self, workspaces, memberships, membership, student_id):
        membership.remove()
        await memberships.update(membership)

        assert await workspaces.get_workspace_ids_by_student(student_id) == []

    async def test_ignores_another_student(self, workspaces, membership, other_student_id):
        assert await workspaces.get_workspace_ids_by_student(other_student_id) == []
