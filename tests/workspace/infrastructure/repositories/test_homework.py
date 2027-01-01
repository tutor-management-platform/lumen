from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError

from lumen.material.infrastructure.models import MaterialModel
from lumen.shared.domain.ids import HomeworkId
from lumen.shared.errors import ResourceNotFoundError
from lumen.shared.pagination import Page, PageRequest
from lumen.workspace.domain.attachment import AttachmentKind, HomeworkAttachment, HomeworkMaterial
from lumen.workspace.domain.homework import Homework, HomeworkStatus, HomeworkToReview
from lumen.workspace.domain.submission import HomeworkSubmission, SubmissionStatus
from lumen.workspace.domain.workspace import Workspace, WorkspaceMembership, WorkspaceStatus
from lumen.workspace.infrastructure.models import HomeworkAttachmentModel, HomeworkModel
from lumen.workspace.infrastructure.repositories.homework import (
    SqlAlchemyHomeworkAttachmentRepository,
    SqlAlchemyHomeworkMaterialRepository,
    SQLAlchemyHomeworkRepository,
)
from lumen.workspace.infrastructure.repositories.submission import (
    SqlAlchemyHomeworkSubmissionRepository,
)

START = datetime(2026, 10, 1, 9, 0, tzinfo=UTC)
FIRST_PAGE = PageRequest(page=0, size=10)


class TestHomeworkRepository:
    @pytest.fixture
    def homework_repo(self, session):
        return SQLAlchemyHomeworkRepository(session)

    @pytest.fixture
    async def stored_workspace(self, workspaces, make_workspace) -> Workspace:
        workspace = make_workspace()
        await workspaces.create(workspace)
        return workspace

    # GIVEN a homework
    # WHEN it is stored and read back
    # THEN the stored homework has the same values
    async def test_round_trips_every_field(
        self, homework_repo, make_homework, stored_workspace, tutor_id
    ):
        homework = make_homework(workspace_id=stored_workspace.id)

        await homework_repo.save(homework)

        stored = await homework_repo.get_for_tutor(tutor_id, homework.id)
        assert stored.model_dump() == homework.model_dump()

    # GIVEN a stored homework
    # WHEN all its fields are changed and it is updated
    # THEN the new values are read back
    async def test_overwrites_the_stored_homework(
        self, homework_repo, make_homework, stored_workspace, tutor_id
    ):
        homework = make_homework(workspace_id=stored_workspace.id)
        await homework_repo.save(homework)

        homework.update(
            title="Updated HW",
            description="Updated desc",
            due_date=None,
            status=HomeworkStatus.COMPLETED,
        )
        await homework_repo.update(homework)

        stored = await homework_repo.get_for_tutor(tutor_id, homework.id)
        assert stored.model_dump() == homework.model_dump()

    # GIVEN a stored homework
    # WHEN it is deleted
    # THEN it can no longer be read
    async def test_removes_the_homework(
        self, homework_repo, make_homework, stored_workspace, tutor_id
    ):
        homework = make_homework(workspace_id=stored_workspace.id)
        await homework_repo.save(homework)

        await homework_repo.delete(homework.id)

        with pytest.raises(ResourceNotFoundError):
            await homework_repo.get_for_tutor(tutor_id, homework.id)

    # GIVEN a class with two homeworks and another class with one
    # WHEN the homework of the first class is counted and deleted
    # THEN the ids of the two are returned, and the third one stays
    async def test_removes_the_homework_of_one_workspace(
        self, homework_repo, workspaces, make_workspace, make_homework, stored_workspace, tutor_id
    ):
        other_workspace = make_workspace()
        await workspaces.create(other_workspace)
        homeworks = [make_homework(workspace_id=stored_workspace.id) for _ in range(2)]
        other = make_homework(workspace_id=other_workspace.id)
        for homework in (*homeworks, other):
            await homework_repo.save(homework)

        counted = await homework_repo.count(stored_workspace.id)
        deleted_ids = await homework_repo.delete_all(stored_workspace.id)

        assert counted == 2
        assert sorted(deleted_ids) == sorted(homework.id for homework in homeworks)
        left = await homework_repo.list_for_tutor(tutor_id, None, None, FIRST_PAGE)
        assert [homework.id for homework in left.items] == [other.id]

    # GIVEN a homework of one tutor
    # WHEN another tutor reads it, and an unknown id is read
    # THEN both errors are the same "not found" error
    async def test_answers_the_homework_of_another_tutor_like_a_missing_one(
        self, homework_repo, make_homework, stored_workspace, tutor_id, other_tutor_id
    ):
        homework = make_homework(workspace_id=stored_workspace.id)
        await homework_repo.save(homework)
        unknown = HomeworkId(uuid4())

        with pytest.raises(ResourceNotFoundError) as foreign:
            await homework_repo.get_for_tutor(other_tutor_id, homework.id)
        with pytest.raises(ResourceNotFoundError) as missing:
            await homework_repo.get_for_tutor(tutor_id, unknown)

        assert str(foreign.value) == f"Homework not found: {homework.id}"
        assert str(missing.value) == f"Homework not found: {unknown}"


class TestGetForStudent:
    @pytest.fixture
    def homework_repo(self, session):
        return SQLAlchemyHomeworkRepository(session)

    @pytest.fixture
    def join(self, memberships, stored_homework):
        async def run(entry) -> WorkspaceMembership:
            membership = WorkspaceMembership(
                workspace_id=stored_homework.workspace_id, tutor_student_id=entry.id
            )
            await memberships.create(membership)
            return membership

        return run

    # GIVEN a class with two students and a homework
    # WHEN the homework is read for one of them
    # THEN it is returned with the tutor, the link of this student and the state of the class
    async def test_finds_the_homework_through_the_students_own_membership(
        self, homework_repo, join, stored_homework, tutor_id, roster_entry, other_roster_entry
    ):
        await join(other_roster_entry)
        await join(roster_entry)

        found = await homework_repo.get_for_student([roster_entry.id], stored_homework.id)

        assert found.homework.model_dump() == stored_homework.model_dump()
        assert (found.tutor_id, found.tutor_student_id, found.workspace_active) == (
            tutor_id,
            roster_entry.id,
            True,
        )

    # GIVEN a student of two tutors who attends the class of one of them
    # WHEN the homework is read with both links of the student
    # THEN the link to the tutor of this class is returned
    async def test_picks_the_link_to_this_tutor_among_the_links_of_the_student(
        self,
        homework_repo,
        join,
        stored_homework,
        stored_roster_entries,
        roster_entry,
        other_tutor_id,
        student_id,
    ):
        elsewhere = await stored_roster_entries(other_tutor_id, student_id)
        await join(roster_entry)

        found = await homework_repo.get_for_student(
            [elsewhere.id, roster_entry.id], stored_homework.id
        )

        assert found.tutor_student_id == roster_entry.id

    # GIVEN an archived class with a homework
    # WHEN the homework is read for a student of the class
    # THEN the class is reported as not active
    async def test_tells_when_the_workspace_is_archived(
        self, homework_repo, workspaces, join, stored_homework, tutor_id, roster_entry
    ):
        await join(roster_entry)
        workspace = await workspaces.get_for_tutor(tutor_id, stored_homework.workspace_id)
        workspace.archive()
        await workspaces.update(workspace)

        found = await homework_repo.get_for_student([roster_entry.id], stored_homework.id)

        assert not found.workspace_active

    # GIVEN a homework outside the classes of the student, a student without links and an unknown id
    # WHEN each homework is read
    # THEN all errors are the same "not found" error
    async def test_answers_a_homework_out_of_reach_like_a_missing_one(
        self,
        homework_repo,
        workspaces,
        join,
        make_workspace,
        make_homework,
        stored_homework,
        roster_entry,
        other_roster_entry,
    ):
        await join(roster_entry)
        workspace = make_workspace(name="Physics")
        await workspaces.create(workspace)
        elsewhere = make_homework(workspace_id=workspace.id)
        await homework_repo.save(elsewhere)
        unknown = HomeworkId(uuid4())

        for tutor_student_ids, homework_id in (
            ([other_roster_entry.id], stored_homework.id),
            ([roster_entry.id], elsewhere.id),
            ([], stored_homework.id),
            ([roster_entry.id], unknown),
        ):
            with pytest.raises(ResourceNotFoundError) as hidden:
                await homework_repo.get_for_student(tutor_student_ids, homework_id)
            assert str(hidden.value) == f"Homework not found: {homework_id}"

    # GIVEN a student who left the class
    # WHEN the homework is read before and after the student comes back
    # THEN it is not found before and is returned after
    async def test_follows_a_student_who_left_and_came_back(
        self, homework_repo, memberships, join, stored_homework, roster_entry
    ):
        membership = await join(roster_entry)
        membership.remove()
        await memberships.update(membership)

        with pytest.raises(ResourceNotFoundError) as hidden:
            await homework_repo.get_for_student([roster_entry.id], stored_homework.id)
        await join(roster_entry)
        found = await homework_repo.get_for_student([roster_entry.id], stored_homework.id)

        assert str(hidden.value) == f"Homework not found: {stored_homework.id}"
        assert found.tutor_student_id == roster_entry.id


class TestLists:
    @pytest.fixture
    def homework_repo(self, session):
        return SQLAlchemyHomeworkRepository(session)

    @pytest.fixture
    async def math(self, workspaces, make_workspace) -> Workspace:
        workspace = make_workspace()
        await workspaces.create(workspace)
        return workspace

    @pytest.fixture
    async def physics(self, workspaces, make_workspace) -> Workspace:
        workspace = make_workspace(name="Physics")
        await workspaces.create(workspace)
        return workspace

    @pytest.fixture
    async def foreign(self, workspaces, make_workspace, other_tutor_id) -> Workspace:
        workspace = make_workspace(name="Chemistry", tutor_id=other_tutor_id)
        await workspaces.create(workspace)
        return workspace

    @pytest.fixture
    def submissions(self, session) -> SqlAlchemyHomeworkSubmissionRepository:
        return SqlAlchemyHomeworkSubmissionRepository(session)

    @pytest.fixture
    def save(self, homework_repo, make_homework):
        async def run(workspace: Workspace, **overrides) -> Homework:
            homework = make_homework(workspace_id=workspace.id, **overrides)
            await homework_repo.save(homework)
            return homework

        return run

    @pytest.fixture
    def join(self, memberships):
        async def run(workspace: Workspace, entry) -> WorkspaceMembership:
            membership = WorkspaceMembership(workspace_id=workspace.id, tutor_student_id=entry.id)
            await memberships.create(membership)
            return membership

        return run

    # GIVEN homework of two classes of the tutor and of another tutor
    # WHEN the homework of the tutor is listed
    # THEN it is sorted by the due date with the undated one last, and the foreign one is absent
    async def test_gives_a_tutor_the_homework_of_their_workspaces_by_due_date(
        self, homework_repo, save, math, physics, foreign, tutor_id
    ):
        undated = await save(math, due_date=None)
        later = await save(math, due_date=START + timedelta(days=1))
        sooner = await save(physics, due_date=START)
        await save(foreign, due_date=START)

        listed = await homework_repo.list_for_tutor(tutor_id, None, None, FIRST_PAGE)

        assert listed == Page(items=[sooner, later, undated], total=3)

    # GIVEN homework with different statuses in two classes and a class of another tutor
    # WHEN the homework of the tutor is listed by class and by status
    # THEN only the matching homework is returned, and nothing for the foreign class
    async def test_filters_the_homework_of_a_tutor(
        self, homework_repo, save, math, physics, foreign, tutor_id
    ):
        done = await save(math, due_date=START, status=HomeworkStatus.COMPLETED)
        to_do = await save(math, due_date=START + timedelta(days=1))
        await save(physics, status=HomeworkStatus.COMPLETED)
        await save(foreign)

        in_math = await homework_repo.list_for_tutor(tutor_id, math.id, None, FIRST_PAGE)
        done_in_math = await homework_repo.list_for_tutor(
            tutor_id, math.id, HomeworkStatus.COMPLETED, FIRST_PAGE
        )
        in_foreign = await homework_repo.list_for_tutor(tutor_id, foreign.id, None, FIRST_PAGE)

        assert in_math == Page(items=[done, to_do], total=2)
        assert done_in_math == Page(items=[done], total=1)
        assert in_foreign == Page(items=[], total=0)

    @pytest.fixture
    def hand_in(self, submissions):
        async def run(
            homework: Homework, entry, status: SubmissionStatus, at: datetime = START
        ) -> None:
            submission = await submissions.create_or_get(
                HomeworkSubmission(homework_id=homework.id, tutor_student_id=entry.id)
            )
            await submissions.update(
                submission.model_copy(update={"status": status, "submitted_at": at})
            )

        return run

    # GIVEN homework with handed in work: overdue, distant, undated and of an archived class
    # WHEN the homework to review is listed
    # THEN all of it is there by due date, the undated last, with the students by time of handing in
    async def test_lists_the_homework_that_waits_for_a_review(
        self,
        homework_repo,
        workspaces,
        make_workspace,
        save,
        hand_in,
        math,
        physics,
        tutor_id,
        roster_entry,
        other_roster_entry,
    ):
        archived = make_workspace(name="Art", status=WorkspaceStatus.ARCHIVED)
        await workspaces.create(archived)
        undated = await save(math, due_date=None)
        distant = await save(math, due_date=START + timedelta(days=90))
        overdue = await save(physics, due_date=START - timedelta(days=90))
        old = await save(archived, due_date=START)
        await hand_in(undated, roster_entry, SubmissionStatus.SUBMITTED_ON_TIME)
        await hand_in(overdue, roster_entry, SubmissionStatus.SUBMITTED_LATE)
        await hand_in(old, roster_entry, SubmissionStatus.SUBMITTED_ON_TIME)
        await hand_in(distant, roster_entry, SubmissionStatus.SUBMITTED_ON_TIME)
        await hand_in(
            distant,
            other_roster_entry,
            SubmissionStatus.SUBMITTED_ON_TIME,
            START - timedelta(hours=1),
        )

        found = await homework_repo.list_to_review(tutor_id)

        assert found == [
            HomeworkToReview(homework=overdue, tutor_student_ids=[roster_entry.id]),
            HomeworkToReview(homework=old, tutor_student_ids=[roster_entry.id]),
            HomeworkToReview(
                homework=distant, tutor_student_ids=[other_roster_entry.id, roster_entry.id]
            ),
            HomeworkToReview(homework=undated, tutor_student_ids=[roster_entry.id]),
        ]

    # GIVEN homework with one work to review and one reviewed, and homework with nothing to review
    # WHEN the homework to review is listed
    # THEN only the first is there, without the reviewed student and the homework of another tutor
    async def test_leaves_out_everything_that_needs_no_review(
        self,
        homework_repo,
        save,
        hand_in,
        math,
        foreign,
        tutor_id,
        roster_entry,
        other_roster_entry,
    ):
        waiting, graded, draft = [await save(math) for _ in range(3)]
        await save(math)
        await hand_in(waiting, roster_entry, SubmissionStatus.SUBMITTED_ON_TIME)
        await hand_in(waiting, other_roster_entry, SubmissionStatus.REVIEWED)
        await hand_in(graded, roster_entry, SubmissionStatus.REVIEWED)
        await hand_in(draft, roster_entry, SubmissionStatus.DRAFT)
        await hand_in(await save(foreign), roster_entry, SubmissionStatus.SUBMITTED_ON_TIME)

        assert await homework_repo.list_to_review(tutor_id) == [
            HomeworkToReview(homework=waiting, tutor_student_ids=[roster_entry.id])
        ]

    # GIVEN a student who attends one class, has left another and never joined a third
    # WHEN the homework of the student is listed
    # THEN only the homework of the first class is returned, and nothing without links to tutors
    async def test_gives_a_student_the_homework_of_the_workspaces_they_are_in_now(
        self,
        homework_repo,
        memberships,
        workspaces,
        make_workspace,
        save,
        join,
        math,
        physics,
        roster_entry,
        other_roster_entry,
    ):
        never_joined = make_workspace(name="Biology")
        await workspaces.create(never_joined)
        attended = await save(math)
        await save(physics)
        await save(never_joined)
        await join(math, roster_entry)
        left = await join(physics, roster_entry)
        left.remove()
        await memberships.update(left)
        await join(never_joined, other_roster_entry)
        ids = [roster_entry.id]

        everything = await homework_repo.list_for_student(ids, None, None, FIRST_PAGE)
        in_left = await homework_repo.list_for_student(ids, physics.id, None, FIRST_PAGE)
        without_links = await homework_repo.list_for_student([], None, None, FIRST_PAGE)

        assert everything == Page(items=[attended], total=1)
        assert in_left == Page(items=[], total=0)
        assert without_links == Page(items=[], total=0)

    # GIVEN a student of two classes that have homework with different statuses
    # WHEN the homework is listed by class and by status
    # THEN only the matching homework is returned
    async def test_filters_the_homework_of_a_student(
        self, homework_repo, save, join, math, physics, roster_entry
    ):
        done = await save(math, due_date=START, status=HomeworkStatus.COMPLETED)
        to_do = await save(math, due_date=START + timedelta(days=1))
        await save(physics, status=HomeworkStatus.COMPLETED)
        await join(math, roster_entry)
        await join(physics, roster_entry)
        ids = [roster_entry.id]

        in_math = await homework_repo.list_for_student(ids, math.id, None, FIRST_PAGE)
        done_in_math = await homework_repo.list_for_student(
            ids, math.id, HomeworkStatus.COMPLETED, FIRST_PAGE
        )

        assert in_math == Page(items=[done, to_do], total=2)
        assert done_in_math == Page(items=[done], total=1)

    # GIVEN six homeworks, three due at the same moment and three without a due date
    # WHEN the pages are read one by one for the tutor and for the student
    # THEN each homework is on exactly one page, and the order is always the same
    async def test_pages_through_homework_due_at_the_same_moment_or_never(
        self, homework_repo, save, join, math, tutor_id, roster_entry
    ):
        await join(math, roster_entry)
        ids = sorted((HomeworkId(uuid4()) for _ in range(6)), reverse=True)
        undated = [await save(math, id=id, due_date=None) for id in ids[:3]]
        dated = [await save(math, id=id, due_date=START) for id in ids[3:]]
        expected = dated[::-1] + undated[::-1]

        for number in range(3):
            page = PageRequest(page=number, size=2)
            window = expected[page.offset : page.offset + page.limit]
            for_tutor = await homework_repo.list_for_tutor(tutor_id, None, None, page)
            for_student = await homework_repo.list_for_student([roster_entry.id], None, None, page)
            assert for_tutor == Page(items=window, total=6)
            assert for_student == Page(items=window, total=6)


@pytest.fixture
def uploads(session) -> SqlAlchemyHomeworkAttachmentRepository:
    return SqlAlchemyHomeworkAttachmentRepository(session)


@pytest.fixture
def library_links(session) -> SqlAlchemyHomeworkMaterialRepository:
    return SqlAlchemyHomeworkMaterialRepository(session)


@pytest.fixture
async def stored_homework(session, workspaces, make_workspace, make_homework) -> Homework:
    workspace = make_workspace()
    await workspaces.create(workspace)
    homework = make_homework(workspace_id=workspace.id)
    await SQLAlchemyHomeworkRepository(session).save(homework)
    return homework


@pytest.fixture
async def stored_material(materials, make_material):
    material = make_material()
    await materials.create(material)
    return material


def file_on(homework: Homework, **overrides) -> HomeworkAttachment:
    defaults = {
        "homework_id": homework.id,
        "kind": AttachmentKind.FILE,
        "name": "worksheet.pdf",
        "s3_object_key": f"homeworks/{homework.id}/1.pdf",
        "mime_type": "application/pdf",
        "file_size_bytes": 2_048,
    }
    return HomeworkAttachment(**(defaults | overrides))


def link_on(homework: Homework, **overrides) -> HomeworkAttachment:
    return HomeworkAttachment(
        **(
            {"homework_id": homework.id, "kind": AttachmentKind.LINK, "url": "https://a.io"}
            | overrides
        )
    )


class TestUploads:
    # GIVEN a homework
    # WHEN a file and a link are attached and read back
    # THEN both have the same values
    async def test_round_trips_a_file_and_a_link(self, uploads, stored_homework):
        file, link = file_on(stored_homework), link_on(stored_homework, name="Reading")
        await uploads.create(file)
        await uploads.create(link)

        assert await uploads.get(stored_homework.id, file.id) == file
        assert await uploads.get(stored_homework.id, link.id) == link

    # GIVEN a link attached later than a file
    # WHEN the attachments of the homework are listed
    # THEN the file comes first
    async def test_lists_in_attach_order(self, uploads, stored_homework):
        later = link_on(stored_homework, created_at=START + timedelta(hours=1))
        earlier = file_on(stored_homework, created_at=START)
        await uploads.create(later)
        await uploads.create(earlier)

        assert [a.id for a in await uploads.list_by_homework(stored_homework.id)] == [
            earlier.id,
            later.id,
        ]

    # GIVEN two homeworks and a file attached to the first one
    # WHEN the file is read through the second one
    # THEN nothing is returned
    async def test_finds_nothing_under_another_homework(
        self, uploads, stored_homework, make_homework, session
    ):
        other = make_homework(workspace_id=stored_homework.workspace_id)
        await SQLAlchemyHomeworkRepository(session).save(other)
        file = file_on(stored_homework)
        await uploads.create(file)

        assert await uploads.get(other.id, file.id) is None

    # GIVEN a homework with a file
    # WHEN the attachment is deleted
    # THEN the list of attachments is empty
    async def test_deletes_one_attachment(self, uploads, stored_homework):
        file = file_on(stored_homework)
        await uploads.create(file)

        await uploads.delete(file.id)

        assert await uploads.list_by_homework(stored_homework.id) == []

    # GIVEN an attachment whose columns do not fit its kind
    # WHEN it is written to the table directly
    # THEN the database refuses it
    @pytest.mark.parametrize(
        "columns",
        [
            {"kind": "FILE", "name": "a.pdf", "mime_type": "application/pdf", "file_size_bytes": 1},
            {
                "kind": "FILE",
                "name": "a.pdf",
                "s3_object_key": "k",
                "mime_type": "x",
                "file_size_bytes": 0,
            },
            {
                "kind": "FILE",
                "name": "a.pdf",
                "s3_object_key": "k",
                "mime_type": "x",
                "file_size_bytes": 1,
                "url": "https://a.io",
            },
            {"kind": "LINK"},
            {"kind": "LINK", "url": "https://a.io", "s3_object_key": "k"},
            {"kind": "NOTE", "url": "https://a.io"},
        ],
    )
    async def test_the_check_constraint_guards_the_columns_per_kind(
        self, session, stored_homework, columns
    ):
        with pytest.raises(IntegrityError, match="chk_homework_attachment_kind_columns"):
            await session.execute(
                sa.insert(HomeworkAttachmentModel).values(
                    id=file_on(stored_homework).id, homework_id=stored_homework.id, **columns
                )
            )


class TestLibraryLinks:
    # GIVEN a homework and a material
    # WHEN the material is attached twice
    # THEN the first link is stored, and the database refuses the second one
    async def test_links_a_material_once(self, library_links, stored_homework, stored_material):
        link = HomeworkMaterial(homework_id=stored_homework.id, material_id=stored_material.id)
        await library_links.create(link)

        assert await library_links.exists(stored_homework.id, stored_material.id)
        assert await library_links.list_by_homework(stored_homework.id) == [link]
        with pytest.raises(IntegrityError):
            await library_links.create(link)

    # GIVEN a homework with an attached material
    # WHEN the material is detached
    # THEN the link is gone, and the material stays
    async def test_unlinks_without_touching_the_material(
        self, session, library_links, stored_homework, stored_material
    ):
        await library_links.create(
            HomeworkMaterial(homework_id=stored_homework.id, material_id=stored_material.id)
        )

        await library_links.delete(stored_homework.id, stored_material.id)

        assert not await library_links.exists(stored_homework.id, stored_material.id)
        assert await session.get(MaterialModel, stored_material.id) is not None


class TestCascades:
    # GIVEN a homework with a file and a material
    # WHEN the homework is deleted
    # THEN both attachments are gone, and the material stays
    async def test_deleting_a_homework_removes_both_kinds(
        self, session, uploads, library_links, stored_homework, stored_material
    ):
        await uploads.create(file_on(stored_homework))
        await library_links.create(
            HomeworkMaterial(homework_id=stored_homework.id, material_id=stored_material.id)
        )

        await session.execute(
            sa.delete(HomeworkModel).where(HomeworkModel.id == stored_homework.id)
        )

        assert await uploads.list_by_homework(stored_homework.id) == []
        assert await library_links.list_by_homework(stored_homework.id) == []
        assert await session.get(MaterialModel, stored_material.id) is not None

    # GIVEN a homework with an attached material
    # WHEN the material is deleted
    # THEN the link is gone
    async def test_deleting_a_material_unlinks_it(
        self, session, library_links, stored_homework, stored_material
    ):
        await library_links.create(
            HomeworkMaterial(homework_id=stored_homework.id, material_id=stored_material.id)
        )

        await session.execute(
            sa.delete(MaterialModel).where(MaterialModel.id == stored_material.id)
        )

        assert await library_links.list_by_homework(stored_homework.id) == []
