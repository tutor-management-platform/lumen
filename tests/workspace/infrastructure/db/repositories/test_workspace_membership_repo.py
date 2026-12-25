import pytest
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError

from lumen.shared.domain.ids import UserId
from lumen.workspace.domain.workspace import WorkspaceMembership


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


async def count_rows(session, workspace_id) -> int:
    return (
        await session.execute(
            sa.text("SELECT count(*) FROM workspace_student WHERE workspace_id = :id"),
            {"id": workspace_id},
        )
    ).scalar_one()


class TestSave:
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


class TestFindActiveAmong:
    async def test_finds_the_membership_of_one_of_the_entries(
        self, memberships, make_membership, stored_workspace, roster_entry, other_roster_entry
    ):
        membership = make_membership()
        await memberships.create(membership)

        found = await memberships.find_active_among(
            stored_workspace.id, [other_roster_entry.id, roster_entry.id]
        )

        assert found == membership

    async def test_does_not_leak_across_entries(
        self, memberships, make_membership, stored_workspace, other_roster_entry
    ):
        await memberships.create(make_membership())

        assert (
            await memberships.find_active_among(stored_workspace.id, [other_roster_entry.id])
            is None
        )

    async def test_does_not_leak_across_workspaces(
        self, memberships, make_membership, workspaces, make_workspace, roster_entry
    ):
        await memberships.create(make_membership())
        other = make_workspace(name="Physics")
        await workspaces.create(other)

        assert await memberships.find_active_among(other.id, [roster_entry.id]) is None

    async def test_ignores_a_removed_membership(
        self, memberships, removed_membership, stored_workspace, roster_entry
    ):
        assert await memberships.find_active_among(stored_workspace.id, [roster_entry.id]) is None

    async def test_finds_the_membership_of_a_student_added_again(
        self, memberships, make_membership, removed_membership, stored_workspace, roster_entry
    ):
        again = make_membership()
        await memberships.create(again)

        assert await memberships.find_active_among(stored_workspace.id, [roster_entry.id]) == again

    async def test_finds_nothing_without_entries(self, memberships, stored_workspace):
        assert await memberships.find_active_among(stored_workspace.id, []) is None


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


class TestCascade:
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
