import pytest
import sqlalchemy as sa

from lumen.shared.domain.ids import UserId
from lumen.workspace.domain.entities import WorkspaceMembership


@pytest.fixture
async def stored_workspace(workspaces, workspace):
    await workspaces.save(workspace)
    return workspace


@pytest.fixture
def make_membership(stored_workspace, student_id):
    def build(**overrides) -> WorkspaceMembership:
        defaults = {"workspace_id": stored_workspace.id, "student_id": student_id}
        return WorkspaceMembership(**(defaults | overrides))

    return build


class TestSave:
    async def test_round_trips_a_membership(self, memberships, make_membership, stored_workspace):
        membership = make_membership()

        await memberships.save(membership)

        assert await memberships.list_by_workspace(stored_workspace.id) == [membership]

    async def test_preserves_the_join_time(self, memberships, make_membership, stored_workspace):
        membership = make_membership()

        await memberships.save(membership)

        stored = (await memberships.list_by_workspace(stored_workspace.id))[0]
        assert stored.joined_at == membership.joined_at

    async def test_ignores_a_repeated_save(self, memberships, make_membership, stored_workspace):
        membership = make_membership()
        await memberships.save(membership)

        await memberships.save(membership)

        assert len(await memberships.list_by_workspace(stored_workspace.id)) == 1


class TestExists:
    async def test_finds_a_stored_membership(
        self, memberships, make_membership, stored_workspace, student_id
    ):
        await memberships.save(make_membership())

        assert await memberships.exists(stored_workspace.id, student_id) is True

    async def test_rejects_an_unknown_membership(self, memberships, stored_workspace, student_id):
        assert await memberships.exists(stored_workspace.id, student_id) is False

    async def test_does_not_leak_across_students(
        self, memberships, make_membership, stored_workspace, other_student_id
    ):
        await memberships.save(make_membership())

        assert await memberships.exists(stored_workspace.id, other_student_id) is False


class TestListByWorkspace:
    async def test_orders_by_the_join_time(
        self, memberships, make_membership, stored_workspace, other_student_id
    ):
        first = make_membership()
        second = make_membership(student_id=other_student_id)
        await memberships.save(second)
        await memberships.save(first)

        listed = await memberships.list_by_workspace(stored_workspace.id)

        assert [item.joined_at for item in listed] == sorted(item.joined_at for item in listed)

    async def test_returns_nothing_for_an_empty_workspace(self, memberships, stored_workspace):
        assert await memberships.list_by_workspace(stored_workspace.id) == []


class TestDelete:
    async def test_removes_the_membership(
        self, memberships, make_membership, stored_workspace, student_id
    ):
        await memberships.save(make_membership())

        await memberships.delete(stored_workspace.id, student_id)

        assert await memberships.list_by_workspace(stored_workspace.id) == []

    async def test_stays_quiet_for_an_unknown_membership(
        self, memberships, stored_workspace, student_id
    ):
        await memberships.delete(stored_workspace.id, student_id)

    async def test_leaves_the_other_students_alone(
        self, memberships, make_membership, stored_workspace, student_id, other_student_id
    ):
        await memberships.save(make_membership())
        await memberships.save(make_membership(student_id=other_student_id))

        await memberships.delete(stored_workspace.id, student_id)

        assert len(await memberships.list_by_workspace(stored_workspace.id)) == 1


class TestCascade:
    async def test_drops_the_row_with_the_workspace(
        self, memberships, make_membership, session, stored_workspace
    ):
        await memberships.save(make_membership())

        await session.execute(
            sa.text("DELETE FROM workspace WHERE id = :id"), {"id": stored_workspace.id}
        )

        assert await memberships.list_by_workspace(stored_workspace.id) == []

    async def test_drops_the_row_with_the_student(
        self, memberships, make_membership, session, stored_workspace, student_id
    ):
        await memberships.save(make_membership())

        await session.execute(
            sa.text('DELETE FROM "user" WHERE id = :id'), {"id": UserId(student_id)}
        )

        assert await memberships.list_by_workspace(stored_workspace.id) == []
