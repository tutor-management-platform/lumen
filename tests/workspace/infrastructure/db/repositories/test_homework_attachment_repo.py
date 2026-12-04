from datetime import UTC, datetime, timedelta

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError

from lumen.material.infrastructure.db.models import MaterialModel
from lumen.workspace.domain.entities import HomeworkAttachment, HomeworkMaterial
from lumen.workspace.domain.entities.homework import Homework
from lumen.workspace.domain.enums import AttachmentKind
from lumen.workspace.infrastructure.db.models import HomeworkAttachmentModel, HomeworkModel
from lumen.workspace.infrastructure.db.repositories import (
    SqlAlchemyHomeworkAttachmentRepository,
    SqlAlchemyHomeworkMaterialRepository,
)
from lumen.workspace.infrastructure.db.repositories.homework_repo import (
    SQLAlchemyHomeworkRepository,
)

START = datetime(2026, 10, 1, 9, 0, tzinfo=UTC)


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
