from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError

from lumen.shared.domain.ids import MaterialId, UserId, WorkspaceId
from lumen.shared.domain.value_objects import Money
from lumen.shared.errors import ResourceNotFoundError
from lumen.shared.pagination import Page, PageRequest
from lumen.workspace.domain.workspace import WorkspaceMaterial, WorkspaceMembership, WorkspaceStatus

PRICE = Money(amount=Decimal("150.00"), currency="PLN")
START = datetime(2026, 10, 1, 9, 0, tzinfo=UTC)
FIRST_PAGE = PageRequest(page=0, size=10)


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
async def simultaneous_workspaces(workspaces, make_workspace):
    built = sorted((make_workspace(created_at=START) for _ in range(5)), key=lambda item: item.id)
    for workspace in built:
        await workspaces.create(workspace)
    return built[::-1]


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
    # GIVEN a class with every field filled or with the optional ones empty
    # WHEN it is stored and read back
    # THEN the stored class has the same values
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

    # GIVEN a stored class
    # WHEN its name is changed and it is updated
    # THEN the new name is read back, and there is still one class
    async def test_updates_an_existing_workspace_instead_of_inserting(
        self, workspaces, workspace, tutor_id
    ):
        await workspaces.create(workspace)

        workspace.update(name="Physics", description=None, lesson_price=None)
        await workspaces.update(workspace)

        assert (await workspaces.get_for_tutor(tutor_id, workspace.id)).name == "Physics"
        assert (await workspaces.list_for_tutor(tutor_id, None, FIRST_PAGE)).total == 1


class TestGetForTutor:
    # GIVEN a class of one tutor
    # WHEN another tutor reads it, and an unknown id is read
    # THEN both errors are the same "not found" error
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
    # GIVEN a student who is in a class
    # WHEN the class is read for this student
    # THEN it is returned
    async def test_finds_the_workspace_of_a_member(
        self, workspaces, memberships, make_membership, stored_workspace, roster_entry
    ):
        await memberships.create(make_membership())

        found = await workspaces.get_for_student([roster_entry.id], stored_workspace.id)

        assert found.model_dump() == stored_workspace.model_dump()

    # GIVEN a student who is in an archived class
    # WHEN the class is read for this student
    # THEN it is returned as archived
    async def test_finds_an_archived_workspace(
        self, workspaces, memberships, make_membership, stored_workspace, roster_entry
    ):
        await memberships.create(make_membership())
        stored_workspace.archive()
        await workspaces.update(stored_workspace)

        found = await workspaces.get_for_student([roster_entry.id], stored_workspace.id)

        assert found.status is WorkspaceStatus.ARCHIVED

    # GIVEN a student who was removed from a class and added again
    # WHEN the class is read for this student
    # THEN it is returned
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

    # GIVEN a class without the student, a student without links to tutors and an unknown id
    # WHEN each class is read for the student
    # THEN all errors are the same "not found" error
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

    # GIVEN a student who was removed from a class
    # WHEN the class is read for this student
    # THEN it is not found
    async def test_hides_the_workspace_the_student_left(
        self, workspaces, removed_membership, stored_workspace, roster_entry
    ):
        with pytest.raises(ResourceNotFoundError) as hidden:
            await workspaces.get_for_student([roster_entry.id], stored_workspace.id)

        assert str(hidden.value) == f"Workspace not found: {stored_workspace.id}"


class TestListForTutor:
    # GIVEN three classes of one tutor and one of another
    # WHEN the classes of each tutor are listed
    # THEN each tutor gets only the own classes
    async def test_leaves_out_the_workspaces_of_another_tutor(
        self, workspaces, make_workspace, stored_workspaces, tutor_id, other_tutor_id
    ):
        foreign = make_workspace(tutor_id=other_tutor_id, name="Physics")
        await workspaces.create(foreign)

        own = await workspaces.list_for_tutor(tutor_id, None, FIRST_PAGE)
        others = await workspaces.list_for_tutor(other_tutor_id, None, FIRST_PAGE)

        assert (set(own.items), own.total) == (set(stored_workspaces), 3)
        assert others == Page(items=[foreign], total=1)

    # GIVEN two active classes and an archived one
    # WHEN the classes are listed by status
    # THEN only the classes with this status are returned
    async def test_filters_by_status(self, workspaces, stored_workspaces, tutor_id):
        archived, *active = stored_workspaces

        found = [
            await workspaces.list_for_tutor(tutor_id, status, FIRST_PAGE)
            for status in (WorkspaceStatus.ACTIVE, WorkspaceStatus.ARCHIVED)
        ]

        assert (set(found[0].items), found[0].total) == (set(active), 2)
        assert found[1] == Page(items=[archived], total=1)

    # GIVEN three classes created on different days
    # WHEN the classes of the tutor are listed
    # THEN the newest one comes first
    async def test_orders_by_newest_first(self, workspaces, make_workspace, tutor_id):
        middle, oldest, newest = (
            make_workspace(created_at=START + timedelta(days=day)) for day in (1, 0, 2)
        )
        for workspace in (middle, oldest, newest):
            await workspaces.create(workspace)

        page = await workspaces.list_for_tutor(tutor_id, None, FIRST_PAGE)

        assert page.items == [newest, middle, oldest]

    # GIVEN five classes created at the same moment
    # WHEN the pages are read one by one
    # THEN each class is on exactly one page, and the order is always the same
    async def test_pages_through_workspaces_created_at_the_same_moment(
        self, workspaces, simultaneous_workspaces, tutor_id
    ):
        pages = [
            await workspaces.list_for_tutor(tutor_id, None, PageRequest(page=number, size=2))
            for number in range(3)
        ]

        assert [item for page in pages for item in page.items] == simultaneous_workspaces
        assert [page.total for page in pages] == [5, 5, 5]


class TestListForStudent:
    @pytest.fixture
    def join(self, memberships, roster_entry):
        async def run(workspace, entry=roster_entry) -> WorkspaceMembership:
            membership = WorkspaceMembership(workspace_id=workspace.id, tutor_student_id=entry.id)
            await memberships.create(membership)
            return membership

        return run

    # GIVEN a student who attends one class, has left another and never joined a third
    # WHEN the classes of the student are listed
    # THEN only the first class is returned
    async def test_lists_only_the_workspaces_the_student_is_in_now(
        self,
        workspaces,
        memberships,
        join,
        stored_workspaces,
        roster_entry,
        other_roster_entry,
    ):
        attended, left, never_joined = stored_workspaces
        await join(attended)
        membership = await join(left)
        membership.remove()
        await memberships.update(membership)
        await join(never_joined, other_roster_entry)

        assert await workspaces.list_for_student([roster_entry.id], None, FIRST_PAGE) == Page(
            items=[attended], total=1
        )

    # GIVEN a class with two students
    # WHEN the classes of both are listed at once
    # THEN the class is returned only once
    async def test_lists_a_workspace_once_for_several_links(
        self, workspaces, join, stored_workspace, roster_entry, other_roster_entry
    ):
        await join(stored_workspace)
        await join(stored_workspace, other_roster_entry)

        page = await workspaces.list_for_student(
            [roster_entry.id, other_roster_entry.id], None, FIRST_PAGE
        )

        assert page == Page(items=[stored_workspace], total=1)

    # GIVEN a student who is in two active classes and an archived one
    # WHEN the classes of the student are listed by status
    # THEN only the classes with this status are returned
    async def test_filters_by_status(self, workspaces, join, stored_workspaces, roster_entry):
        for workspace in stored_workspaces:
            await join(workspace)
        archived, *active = stored_workspaces

        found = [
            await workspaces.list_for_student([roster_entry.id], status, FIRST_PAGE)
            for status in (WorkspaceStatus.ACTIVE, WorkspaceStatus.ARCHIVED)
        ]

        assert (set(found[0].items), found[0].total) == (set(active), 2)
        assert found[1] == Page(items=[archived], total=1)

    # GIVEN a student without links to tutors
    # WHEN the classes of the student are listed
    # THEN the page is empty
    async def test_gives_a_student_without_links_an_empty_page(
        self, workspaces, join, stored_workspace
    ):
        await join(stored_workspace)

        assert await workspaces.list_for_student([], None, FIRST_PAGE) == Page(items=[], total=0)

    # GIVEN a student who is in five classes created at the same moment
    # WHEN the pages are read one by one
    # THEN each class is on exactly one page, and the order is always the same
    async def test_pages_through_workspaces_created_at_the_same_moment(
        self, workspaces, join, simultaneous_workspaces, roster_entry
    ):
        for workspace in simultaneous_workspaces:
            await join(workspace)

        pages = [
            await workspaces.list_for_student(
                [roster_entry.id], None, PageRequest(page=number, size=2)
            )
            for number in range(3)
        ]

        assert [item for page in pages for item in page.items] == simultaneous_workspaces


class TestListIdsForStudent:
    # GIVEN a student in an active and an archived class, who left a third and never joined a fourth
    # WHEN the ids of the classes the student may see are listed
    # THEN the active and the archived class they are in now are returned
    async def test_lists_the_workspaces_the_student_is_in_now(
        self,
        workspaces,
        memberships,
        make_workspace,
        stored_workspaces,
        roster_entry,
        other_roster_entry,
    ):
        archived, left, attended = stored_workspaces
        never_joined = make_workspace(name="Never joined")
        await workspaces.create(never_joined)
        for workspace in (archived, left, attended):
            await memberships.create(
                WorkspaceMembership(workspace_id=workspace.id, tutor_student_id=roster_entry.id)
            )
        [*_, membership] = await memberships.list_by_workspace(left.id)
        membership.remove()
        await memberships.update(membership)
        await memberships.create(
            WorkspaceMembership(
                workspace_id=never_joined.id, tutor_student_id=other_roster_entry.id
            )
        )

        assert set(await workspaces.list_ids_for_student([roster_entry.id])) == {
            archived.id,
            attended.id,
        }

    # GIVEN a student without roster entries
    # WHEN the ids of the classes the student may see are listed
    # THEN the list is empty
    async def test_answers_an_empty_list_without_roster_entries(self, workspaces):
        assert await workspaces.list_ids_for_student([]) == []


class TestWorkspaceCascade:
    # GIVEN a stored class
    # WHEN its tutor is deleted
    # THEN the class is gone
    async def test_drops_the_workspace_with_its_tutor(
        self, workspaces, workspace, session, tutor_id
    ):
        await workspaces.create(workspace)

        await session.execute(
            sa.text('DELETE FROM "user" WHERE id = :id'), {"id": UserId(tutor_id)}
        )

        with pytest.raises(ResourceNotFoundError):
            await workspaces.get_for_tutor(tutor_id, workspace.id)


class TestSaveMembership:
    # GIVEN a membership
    # WHEN it is stored and the active ones are listed
    # THEN the stored membership is in the list
    async def test_round_trips_a_membership(self, memberships, make_membership, stored_workspace):
        membership = make_membership()

        await memberships.create(membership)

        assert await memberships.list_active(stored_workspace.id) == [membership]

    # GIVEN a membership
    # WHEN it is stored and read back
    # THEN the time of joining is the same
    async def test_preserves_the_join_time(self, memberships, make_membership, stored_workspace):
        membership = make_membership()

        await memberships.create(membership)

        stored = (await memberships.list_active(stored_workspace.id))[0]
        assert stored.added_at == membership.added_at


class TestUpdate:
    # GIVEN a stored membership
    # WHEN it is removed and updated
    # THEN its row stays in the table with the time of the removal
    async def test_keeps_the_removed_row(self, removed_membership, session):
        stored = (
            await session.execute(
                sa.text("SELECT removed_at FROM workspace_student WHERE id = :id"),
                {"id": removed_membership.id},
            )
        ).scalar_one()

        assert stored == removed_membership.removed_at


class TestGetActive:
    # GIVEN a student who is in a class
    # WHEN the active membership is read
    # THEN it is returned
    async def test_finds_an_active_membership(
        self, memberships, make_membership, stored_workspace, roster_entry
    ):
        membership = make_membership()
        await memberships.create(membership)

        assert await memberships.get_active(stored_workspace.id, roster_entry.id) == membership

    # GIVEN a student who has never been in the class
    # WHEN the active membership is read
    # THEN nothing is returned
    async def test_answers_none_for_an_unknown_membership(
        self, memberships, stored_workspace, roster_entry
    ):
        assert await memberships.get_active(stored_workspace.id, roster_entry.id) is None

    # GIVEN a student who was removed from the class
    # WHEN the active membership is read
    # THEN nothing is returned
    async def test_ignores_a_removed_membership(
        self, memberships, removed_membership, stored_workspace, roster_entry
    ):
        assert await memberships.get_active(stored_workspace.id, roster_entry.id) is None

    # GIVEN a class with one student
    # WHEN the active membership of another student is read
    # THEN nothing is returned
    async def test_does_not_leak_across_students(
        self, memberships, make_membership, stored_workspace, other_roster_entry
    ):
        await memberships.create(make_membership())

        assert await memberships.get_active(stored_workspace.id, other_roster_entry.id) is None


class TestListActive:
    # GIVEN two memberships stored in the reverse order
    # WHEN the active ones are listed
    # THEN they are sorted by the time of joining
    async def test_orders_by_the_join_time(
        self, memberships, make_membership, stored_workspace, other_roster_entry
    ):
        first = make_membership()
        second = make_membership(tutor_student_id=other_roster_entry.id)
        await memberships.create(second)
        await memberships.create(first)

        listed = await memberships.list_active(stored_workspace.id)

        assert [item.added_at for item in listed] == sorted(item.added_at for item in listed)

    # GIVEN a class without students
    # WHEN the active memberships are listed
    # THEN the list is empty
    async def test_returns_nothing_for_an_empty_workspace(self, memberships, stored_workspace):
        assert await memberships.list_active(stored_workspace.id) == []

    # GIVEN a class with one removed student and one active
    # WHEN the active memberships are listed
    # THEN only the active one is returned
    async def test_leaves_out_removed_members(
        self, memberships, make_membership, removed_membership, stored_workspace, other_roster_entry
    ):
        remaining = make_membership(tutor_student_id=other_roster_entry.id)
        await memberships.create(remaining)

        assert await memberships.list_active(stored_workspace.id) == [remaining]


class TestListMembershipsByWorkspace:
    # GIVEN a class with a removed student and an active one, and another class with a student
    # WHEN the memberships of the first class are listed
    # THEN both its students are returned with the times of joining and removal
    async def test_keeps_the_removed_members_of_the_class(
        self,
        memberships,
        workspaces,
        make_workspace,
        make_membership,
        removed_membership,
        stored_workspace,
        other_roster_entry,
    ):
        active = make_membership(tutor_student_id=other_roster_entry.id)
        await memberships.create(active)
        elsewhere = make_workspace(name="Physics")
        await workspaces.create(elsewhere)
        await memberships.create(make_membership(workspace_id=elsewhere.id))

        listed = await memberships.list_by_workspace(stored_workspace.id)

        assert [item.model_dump() for item in listed] == [
            removed_membership.model_dump(),
            active.model_dump(),
        ]


class TestHistory:
    # GIVEN a student who was removed from the class
    # WHEN the student is added again
    # THEN the new membership is active, and the old one stays in the table
    async def test_adds_again_a_removed_student_as_a_new_row(
        self, memberships, make_membership, removed_membership, session, stored_workspace
    ):
        again = make_membership()

        await memberships.create(again)

        assert await memberships.list_active(stored_workspace.id) == [again]
        assert await count_rows(session, stored_workspace.id) == 2

    # GIVEN a student who is in a class
    # WHEN a second active membership is stored for the same class
    # THEN the database refuses it
    async def test_rejects_a_second_active_membership(
        self, memberships, make_membership, stored_workspace
    ):
        await memberships.create(make_membership())

        with pytest.raises(IntegrityError):
            await memberships.create(make_membership())


class TestMembershipHistory:
    # GIVEN a student who was removed from a class and added again
    # WHEN the history of the tutor is listed
    # THEN both memberships are in it
    async def test_includes_removed_memberships(
        self, memberships, make_membership, removed_membership, tutor_id
    ):
        again = make_membership()
        await memberships.create(again)

        assert await memberships.list_for_tutor(tutor_id) == [removed_membership, again]

    # GIVEN a membership in a class of another tutor
    # WHEN the history of the tutor is listed
    # THEN it is empty
    async def test_skips_the_workspaces_of_another_tutor(
        self, memberships, workspaces, make_workspace, roster_entry, other_tutor_id, tutor_id
    ):
        foreign = make_workspace(tutor_id=other_tutor_id, name="Physics")
        await workspaces.create(foreign)
        await memberships.create(
            WorkspaceMembership(workspace_id=foreign.id, tutor_student_id=roster_entry.id)
        )

        assert await memberships.list_for_tutor(tutor_id) == []


class TestMembershipsOfStudents:
    # GIVEN a student who was removed from a class and added again, and another student in it
    # WHEN the memberships of the roster entry of the first student are listed
    # THEN both of their memberships are returned in the order they were added
    async def test_lists_every_membership_of_the_roster_entries(
        self, memberships, make_membership, removed_membership, roster_entry, other_roster_entry
    ):
        again = make_membership()
        await memberships.create(again)
        await memberships.create(make_membership(tutor_student_id=other_roster_entry.id))

        assert await memberships.list_for_tutor_students([roster_entry.id]) == [
            removed_membership,
            again,
        ]


class TestMembershipCascade:
    # GIVEN a class with one student
    # WHEN the class is deleted
    # THEN the membership is gone
    async def test_drops_the_row_with_the_workspace(
        self, memberships, make_membership, session, stored_workspace
    ):
        await memberships.create(make_membership())

        await session.execute(
            sa.text("DELETE FROM workspace WHERE id = :id"), {"id": stored_workspace.id}
        )

        assert await count_rows(session, stored_workspace.id) == 0

    # GIVEN a class with one student
    # WHEN the student is deleted from the list of the tutor
    # THEN the membership is gone
    async def test_drops_the_row_with_the_roster_entry(
        self, memberships, make_membership, session, stored_workspace, roster_entry
    ):
        await memberships.create(make_membership())

        await session.execute(
            sa.text("DELETE FROM tutor_student WHERE id = :id"), {"id": roster_entry.id}
        )

        assert await count_rows(session, stored_workspace.id) == 0

    # GIVEN a class with one student
    # WHEN the account of the student is deleted
    # THEN the membership is gone
    async def test_drops_the_row_with_the_student(
        self, memberships, make_membership, session, stored_workspace, student_id
    ):
        await memberships.create(make_membership())

        await session.execute(
            sa.text('DELETE FROM "user" WHERE id = :id'), {"id": UserId(student_id)}
        )

        assert await count_rows(session, stored_workspace.id) == 0


class TestCreate:
    # GIVEN a link between a class and a material
    # WHEN it is stored and the materials of the class are listed
    # THEN the stored link is in the list
    async def test_round_trips_an_attachment(self, attachments, make_attachment, stored_workspace):
        attachment = make_attachment()

        await attachments.create(attachment)

        assert (await attachments.list_by_workspace(stored_workspace.id, FIRST_PAGE)).items == [
            attachment
        ]

    # GIVEN a link between a class and a material
    # WHEN it is stored and read back
    # THEN the time it was attached is the same
    async def test_preserves_the_attach_time(self, attachments, make_attachment, stored_workspace):
        attachment = make_attachment()

        await attachments.create(attachment)

        stored = (await attachments.list_by_workspace(stored_workspace.id, FIRST_PAGE)).items[0]
        assert stored.attached_at == attachment.attached_at


class TestExists:
    # GIVEN a class with an attached material
    # WHEN the link is checked
    # THEN it exists
    async def test_finds_a_stored_attachment(
        self, attachments, make_attachment, stored_workspace, stored_material
    ):
        await attachments.create(make_attachment())

        assert await attachments.exists(stored_workspace.id, stored_material.id) is True

    # GIVEN a class without materials
    # WHEN the link to a material is checked
    # THEN it does not exist
    async def test_rejects_an_unknown_attachment(
        self, attachments, stored_workspace, stored_material
    ):
        assert await attachments.exists(stored_workspace.id, stored_material.id) is False

    # GIVEN a class with one attached material
    # WHEN the link to another material is checked
    # THEN it does not exist
    async def test_does_not_leak_across_materials(
        self, attachments, make_attachment, stored_workspace, other_stored_material
    ):
        await attachments.create(make_attachment())

        assert await attachments.exists(stored_workspace.id, other_stored_material.id) is False


class TestListByWorkspace:
    # GIVEN two materials attached on different days
    # WHEN the materials of the class are listed
    # THEN the one attached last comes first
    async def test_returns_the_newest_attachment_first(
        self, attachments, make_attachment, stored_workspace, other_stored_material
    ):
        newer = make_attachment(attached_at=START + timedelta(days=1))
        older = make_attachment(material_id=other_stored_material.id, attached_at=START)
        await attachments.create(newer)
        await attachments.create(older)

        listed = await attachments.list_by_workspace(stored_workspace.id, FIRST_PAGE)

        assert listed == Page(items=[newer, older], total=2)

    # GIVEN a material attached to another class
    # WHEN the materials of this class are listed
    # THEN the page is empty
    async def test_leaves_out_the_materials_of_another_workspace(
        self, attachments, workspaces, make_workspace, make_attachment, stored_workspace
    ):
        other = make_workspace(name="Physics")
        await workspaces.create(other)
        await attachments.create(make_attachment(workspace_id=other.id))

        assert await attachments.list_by_workspace(stored_workspace.id, FIRST_PAGE) == Page(
            items=[], total=0
        )

    # GIVEN five materials attached at the same moment
    # WHEN the pages are read one by one
    # THEN each material is on exactly one page, and the order is always the same
    async def test_pages_through_materials_attached_at_the_same_moment(
        self, attachments, make_attachment, materials, make_material, stored_workspace
    ):
        stored = [make_material(title=f"Unit {index}") for index in range(5)]
        for material in stored:
            await materials.create(material)
        for material_id in sorted(material.id for material in stored):
            await attachments.create(make_attachment(material_id=material_id, attached_at=START))

        pages = [
            await attachments.list_by_workspace(
                stored_workspace.id, PageRequest(page=number, size=2)
            )
            for number in range(3)
        ]

        assert [item.material_id for page in pages for item in page.items] == sorted(
            (material.id for material in stored), reverse=True
        )
        assert [page.total for page in pages] == [5, 5, 5]


class TestDelete:
    # GIVEN a class with an attached material
    # WHEN the link is deleted
    # THEN the class has no materials
    async def test_removes_the_attachment(
        self, attachments, make_attachment, stored_workspace, stored_material
    ):
        await attachments.create(make_attachment())

        await attachments.delete(stored_workspace.id, stored_material.id)

        assert (await attachments.list_by_workspace(stored_workspace.id, FIRST_PAGE)).items == []

    # GIVEN a class without materials
    # WHEN the link to an unknown material is deleted
    # THEN no error is raised
    async def test_stays_quiet_for_an_unknown_attachment(self, attachments, stored_workspace):
        await attachments.delete(stored_workspace.id, MaterialId(uuid4()))

    # GIVEN a class with two materials
    # WHEN the link to one of them is deleted
    # THEN the other one stays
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

        listed = await attachments.list_by_workspace(stored_workspace.id, FIRST_PAGE)
        assert [item.material_id for item in listed.items] == [other_stored_material.id]


class TestMaterialCascade:
    # GIVEN a class with an attached material
    # WHEN the material is deleted
    # THEN the link is gone
    async def test_drops_the_row_with_the_material(
        self, attachments, make_attachment, materials, stored_workspace, stored_material
    ):
        await attachments.create(make_attachment())

        await materials.delete(stored_material.id)

        assert (await attachments.list_by_workspace(stored_workspace.id, FIRST_PAGE)).items == []

    # GIVEN a class with an attached material
    # WHEN the class is deleted
    # THEN the link is gone
    async def test_drops_the_row_with_the_workspace(
        self, attachments, make_attachment, session, stored_workspace
    ):
        await attachments.create(make_attachment())

        await session.execute(
            sa.text("DELETE FROM workspace WHERE id = :id"), {"id": stored_workspace.id}
        )

        assert (await attachments.list_by_workspace(stored_workspace.id, FIRST_PAGE)).items == []
