from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError

from lumen.core.errors import ResourceNotFoundError
from lumen.material.infrastructure.models import MaterialModel
from lumen.shared.domain.ids import HomeworkId
from lumen.shared.pagination import PageRequest
from lumen.workspace.domain.attachment import AttachmentKind, HomeworkAttachment, HomeworkMaterial
from lumen.workspace.domain.homework import Homework, HomeworkStatus
from lumen.workspace.domain.workspace import Workspace, WorkspaceMembership
from lumen.workspace.infrastructure.models import HomeworkAttachmentModel, HomeworkModel
from lumen.workspace.infrastructure.repositories.homework import (
    SqlAlchemyHomeworkAttachmentRepository,
    SqlAlchemyHomeworkMaterialRepository,
    SQLAlchemyHomeworkRepository,
)

START = datetime(2026, 10, 1, 9, 0, tzinfo=UTC)


class TestHomeworkRepository:
    @pytest.fixture
    def homework_repo(self, session):
        return SQLAlchemyHomeworkRepository(session)

    @pytest.fixture
    async def stored_workspace(self, workspaces, make_workspace) -> Workspace:
        workspace = make_workspace()
        await workspaces.create(workspace)
        return workspace

    async def test_round_trips_every_field(
        self, homework_repo, make_homework, stored_workspace, tutor_id
    ):
        homework = make_homework(workspace_id=stored_workspace.id)

        await homework_repo.save(homework)

        stored = await homework_repo.get_for_tutor(tutor_id, homework.id)
        assert stored.model_dump() == homework.model_dump()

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

    async def test_removes_the_homework(
        self, homework_repo, make_homework, stored_workspace, tutor_id
    ):
        homework = make_homework(workspace_id=stored_workspace.id)
        await homework_repo.save(homework)

        await homework_repo.delete(homework.id)

        with pytest.raises(ResourceNotFoundError):
            await homework_repo.get_for_tutor(tutor_id, homework.id)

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

    async def test_pages_the_homework_of_the_given_workspaces_by_due_date(
        self, homework_repo, make_homework, make_workspace, workspaces, stored_workspace
    ):
        other_workspace = make_workspace(name="Physics")
        await workspaces.create(other_workspace)
        undated = make_homework(workspace_id=stored_workspace.id, due_date=None)
        later = make_homework(
            workspace_id=stored_workspace.id, due_date=datetime(2026, 3, 1, tzinfo=UTC)
        )
        sooner = make_homework(
            workspace_id=stored_workspace.id,
            due_date=datetime(2026, 2, 1, tzinfo=UTC),
            status=HomeworkStatus.COMPLETED,
        )
        elsewhere = make_homework(workspace_id=other_workspace.id)
        for homework in (undated, later, sooner, elsewhere):
            await homework_repo.save(homework)

        everything = await homework_repo.get_all(
            [stored_workspace.id], None, PageRequest(page=0, size=2)
        )
        completed = await homework_repo.get_all(
            [stored_workspace.id], HomeworkStatus.COMPLETED, PageRequest(page=0, size=10)
        )

        assert ([h.id for h in everything.content], everything.total_elements) == (
            [sooner.id, later.id],
            3,
        )
        assert [h.id for h in completed.content] == [sooner.id]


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

    async def test_tells_when_the_workspace_is_archived(
        self, homework_repo, workspaces, join, stored_homework, tutor_id, roster_entry
    ):
        await join(roster_entry)
        workspace = await workspaces.get_for_tutor(tutor_id, stored_homework.workspace_id)
        workspace.archive()
        await workspaces.update(workspace)

        found = await homework_repo.get_for_student([roster_entry.id], stored_homework.id)

        assert not found.workspace_active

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
    async def test_round_trips_a_file_and_a_link(self, uploads, stored_homework):
        file, link = file_on(stored_homework), link_on(stored_homework, name="Reading")
        await uploads.create(file)
        await uploads.create(link)

        assert await uploads.get(stored_homework.id, file.id) == file
        assert await uploads.get(stored_homework.id, link.id) == link

    async def test_lists_in_attach_order(self, uploads, stored_homework):
        later = link_on(stored_homework, created_at=START + timedelta(hours=1))
        earlier = file_on(stored_homework, created_at=START)
        await uploads.create(later)
        await uploads.create(earlier)

        assert [a.id for a in await uploads.list_by_homework(stored_homework.id)] == [
            earlier.id,
            later.id,
        ]

    async def test_finds_nothing_under_another_homework(
        self, uploads, stored_homework, make_homework, session
    ):
        other = make_homework(workspace_id=stored_homework.workspace_id)
        await SQLAlchemyHomeworkRepository(session).save(other)
        file = file_on(stored_homework)
        await uploads.create(file)

        assert await uploads.get(other.id, file.id) is None

    async def test_deletes_one_attachment(self, uploads, stored_homework):
        file = file_on(stored_homework)
        await uploads.create(file)

        await uploads.delete(file.id)

        assert await uploads.list_by_homework(stored_homework.id) == []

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
    async def test_links_a_material_once(self, library_links, stored_homework, stored_material):
        link = HomeworkMaterial(homework_id=stored_homework.id, material_id=stored_material.id)
        await library_links.create(link)

        assert await library_links.exists(stored_homework.id, stored_material.id)
        assert await library_links.list_by_homework(stored_homework.id) == [link]
        with pytest.raises(IntegrityError):
            await library_links.create(link)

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
