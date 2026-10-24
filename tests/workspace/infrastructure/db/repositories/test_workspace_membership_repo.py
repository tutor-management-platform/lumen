import pytest
import sqlalchemy as sa

from lumen.shared.domain.ids import UserId
from lumen.workspace.domain.entities import WorkspaceMembership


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


class TestSave:
    async def test_round_trips_a_membership(self, memberships, make_membership, stored_workspace):
        membership = make_membership()

        await memberships.create(membership)

        assert await memberships.list_by_workspace(stored_workspace.id) == [membership]

    async def test_preserves_the_join_time(self, memberships, make_membership, stored_workspace):
        membership = make_membership()

        await memberships.create(membership)

        stored = (await memberships.list_by_workspace(stored_workspace.id))[0]
        assert stored.added_at == membership.added_at


class TestExists:
    async def test_finds_a_stored_membership(
        self, memberships, make_membership, stored_workspace, roster_entry
    ):
        await memberships.create(make_membership())

        assert await memberships.exists(stored_workspace.id, roster_entry.id) is True

    async def test_rejects_an_unknown_membership(self, memberships, stored_workspace, roster_entry):
        assert await memberships.exists(stored_workspace.id, roster_entry.id) is False

    async def test_does_not_leak_across_students(
        self, memberships, make_membership, stored_workspace, other_roster_entry
    ):
        await memberships.create(make_membership())

        assert await memberships.exists(stored_workspace.id, other_roster_entry.id) is False


class TestFindForStudent:
    async def test_finds_the_membership_through_the_roster(
        self, memberships, make_membership, stored_workspace, student_id
    ):
        membership = make_membership()
        await memberships.create(membership)

        assert await memberships.find_for_student(stored_workspace.id, student_id) == membership

    async def test_does_not_leak_across_students(
        self, memberships, make_membership, stored_workspace, other_student_id
    ):
        await memberships.create(make_membership())

        assert await memberships.find_for_student(stored_workspace.id, other_student_id) is None

    async def test_does_not_leak_across_workspaces(
        self, memberships, make_membership, workspaces, make_workspace, student_id
    ):
        await memberships.create(make_membership())
        other = make_workspace(name="Physics")
        await workspaces.create(other)

        assert await memberships.find_for_student(other.id, student_id) is None


class TestListByWorkspace:
    async def test_orders_by_the_join_time(
        self, memberships, make_membership, stored_workspace, other_roster_entry
    ):
        first = make_membership()
        second = make_membership(tutor_student_id=other_roster_entry.id)
        await memberships.create(second)
        await memberships.create(first)

        listed = await memberships.list_by_workspace(stored_workspace.id)

        assert [item.added_at for item in listed] == sorted(item.added_at for item in listed)

    async def test_returns_nothing_for_an_empty_workspace(self, memberships, stored_workspace):
        assert await memberships.list_by_workspace(stored_workspace.id) == []


class TestDelete:
    async def test_removes_the_membership(
        self, memberships, make_membership, stored_workspace, roster_entry
    ):
        await memberships.create(make_membership())

        await memberships.delete(stored_workspace.id, roster_entry.id)

        assert await memberships.list_by_workspace(stored_workspace.id) == []

    async def test_stays_quiet_for_an_unknown_membership(
        self, memberships, stored_workspace, roster_entry
    ):
        await memberships.delete(stored_workspace.id, roster_entry.id)

    async def test_leaves_the_other_students_alone(
        self, memberships, make_membership, stored_workspace, roster_entry, other_roster_entry
    ):
        await memberships.create(make_membership())
        await memberships.create(make_membership(tutor_student_id=other_roster_entry.id))

        await memberships.delete(stored_workspace.id, roster_entry.id)

        assert len(await memberships.list_by_workspace(stored_workspace.id)) == 1


class TestCascade:
    async def test_drops_the_row_with_the_workspace(
        self, memberships, make_membership, session, stored_workspace
    ):
        await memberships.create(make_membership())

        await session.execute(
            sa.text("DELETE FROM workspace WHERE id = :id"), {"id": stored_workspace.id}
        )

        assert await memberships.list_by_workspace(stored_workspace.id) == []

    async def test_drops_the_row_with_the_roster_entry(
        self, memberships, make_membership, session, stored_workspace, roster_entry
    ):
        await memberships.create(make_membership())

        await session.execute(
            sa.text("DELETE FROM tutor_student WHERE id = :id"), {"id": roster_entry.id}
        )

        assert await memberships.list_by_workspace(stored_workspace.id) == []

    async def test_drops_the_row_with_the_student(
        self, memberships, make_membership, session, stored_workspace, student_id
    ):
        await memberships.create(make_membership())

        await session.execute(
            sa.text('DELETE FROM "user" WHERE id = :id'), {"id": UserId(student_id)}
        )

        assert await memberships.list_by_workspace(stored_workspace.id) == []
