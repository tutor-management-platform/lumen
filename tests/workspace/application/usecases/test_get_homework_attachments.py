from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from lumen.core.errors import ResourceNotFoundError
from lumen.identity.domain.enums import Role
from lumen.identity.domain.interfaces.security import AccessClaims
from lumen.shared.domain.ids import UserId
from lumen.workspace.application.dto import HomeworkAccess
from lumen.workspace.application.usecases.get_homework_attachments import (
    GetHomeworkAttachmentsUseCase,
)
from lumen.workspace.domain.entities import HomeworkAttachment, HomeworkMaterial
from lumen.workspace.domain.enums import AttachmentKind, AttachmentSource

START = datetime(2026, 10, 1, 9, 0, tzinfo=UTC)


@pytest.fixture
def get_materials_by_ids(material) -> AsyncMock:
    return AsyncMock(return_value=[material])


@pytest.fixture
def use_case(
    homework_attachment_repo, homework_material_repo, get_readable_homework, get_materials_by_ids
):
    return GetHomeworkAttachmentsUseCase(
        homework_attachment_repo,
        homework_material_repo,
        get_readable_homework,
        get_materials_by_ids,
    )


async def test_merges_uploads_and_library_items_by_attach_time(
    use_case,
    homework_attachment_repo,
    homework_material_repo,
    get_materials_by_ids,
    homework,
    material,
    tutor_id,
    tutor_claims,
):
    first = HomeworkAttachment(
        homework_id=homework.id, kind=AttachmentKind.LINK, url="https://a.io", created_at=START
    )
    last = HomeworkAttachment(
        homework_id=homework.id,
        kind=AttachmentKind.FILE,
        name="notes.pdf",
        s3_object_key="homeworks/h/notes.pdf",
        mime_type="application/pdf",
        file_size_bytes=10,
        created_at=START + timedelta(hours=2),
    )
    homework_attachment_repo.list_by_homework.return_value = [first, last]
    homework_material_repo.list_by_homework.return_value = [
        HomeworkMaterial(
            homework_id=homework.id, material_id=material.id, attached_at=START + timedelta(hours=1)
        )
    ]

    entries = await use_case(tutor_claims, homework.id)

    assert [entry.id for entry in entries] == [first.id, material.id, last.id]
    assert [entry.source for entry in entries] == [
        AttachmentSource.UPLOAD,
        AttachmentSource.LIBRARY,
        AttachmentSource.UPLOAD,
    ]
    assert entries[1].name == material.title
    assert entries[1].mime_type == material.mime_type
    get_materials_by_ids.assert_awaited_once_with(tutor_id, [material.id])


async def test_skips_a_material_that_is_gone(
    use_case, homework_material_repo, get_materials_by_ids, homework, material, tutor_claims
):
    homework_material_repo.list_by_homework.return_value = [
        HomeworkMaterial(homework_id=homework.id, material_id=material.id)
    ]
    get_materials_by_ids.return_value = []

    assert await use_case(tutor_claims, homework.id) == []


async def test_reads_library_items_as_the_workspace_tutor_for_a_student(
    use_case,
    homework_material_repo,
    get_readable_homework,
    get_materials_by_ids,
    homework,
    material,
):
    owner = UserId(uuid4())
    get_readable_homework.return_value = HomeworkAccess(homework=homework, tutor_id=owner)
    homework_material_repo.list_by_homework.return_value = [
        HomeworkMaterial(homework_id=homework.id, material_id=material.id)
    ]
    claims = AccessClaims(user_id=UserId(uuid4()), role=Role.STUDENT)

    entries = await use_case(claims, homework.id)

    assert [entry.id for entry in entries] == [material.id]
    get_materials_by_ids.assert_awaited_once_with(owner, [material.id])


@pytest.mark.usefixtures("foreign_homework")
async def test_refuses_a_foreign_homework(
    use_case, homework_attachment_repo, homework, tutor_claims
):
    with pytest.raises(ResourceNotFoundError):
        await use_case(tutor_claims, homework.id)
    homework_attachment_repo.list_by_homework.assert_not_awaited()
