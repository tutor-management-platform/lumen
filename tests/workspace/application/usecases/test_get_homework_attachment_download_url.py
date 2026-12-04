from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from lumen.core.errors import InvalidInputError, ResourceNotFoundError
from lumen.workspace.application.usecases.get_homework_attachment_download_url import (
    GetHomeworkAttachmentDownloadUrlUseCase,
)
from lumen.workspace.domain.entities import HomeworkAttachment
from lumen.workspace.domain.enums import AttachmentKind


@pytest.fixture
def get_materials_by_ids(material) -> AsyncMock:
    return AsyncMock(return_value=[material])


@pytest.fixture
def use_case(
    homework_attachment_repo,
    homework_material_repo,
    storage,
    get_readable_homework,
    get_materials_by_ids,
):
    return GetHomeworkAttachmentDownloadUrlUseCase(
        homework_attachment_repo,
        homework_material_repo,
        storage,
        get_readable_homework,
        get_materials_by_ids,
    )


def upload(homework, **overrides) -> HomeworkAttachment:
    defaults = {
        "homework_id": homework.id,
        "kind": AttachmentKind.FILE,
        "name": "worksheet.pdf",
        "s3_object_key": "homeworks/h/1.pdf",
        "mime_type": "application/pdf",
        "file_size_bytes": 2_048,
    }
    return HomeworkAttachment(**(defaults | overrides))


async def test_signs_a_one_off_file_under_its_name(
    use_case, homework_attachment_repo, storage, homework, tutor_claims
):
    attachment = upload(homework)
    homework_attachment_repo.get.return_value = attachment

    assert (
        await use_case(tutor_claims, homework.id, attachment.id) == "https://storage.test/download"
    )
    storage.generate_presigned_download_url.assert_awaited_once_with(
        "homeworks/h/1.pdf", "worksheet.pdf"
    )


async def test_signs_a_library_material_under_its_file_name(
    use_case,
    homework_material_repo,
    get_materials_by_ids,
    storage,
    homework,
    material,
    tutor_id,
    tutor_claims,
):
    homework_material_repo.exists.return_value = True

    assert await use_case(tutor_claims, homework.id, material.id) == "https://storage.test/download"
    get_materials_by_ids.assert_awaited_once_with(tutor_id, [material.id])
    storage.generate_presigned_download_url.assert_awaited_once_with(
        material.s3_object_key, material.file_name
    )


async def test_skips_a_material_that_is_not_attached(
    use_case, get_materials_by_ids, storage, homework, material, tutor_claims
):
    with pytest.raises(ResourceNotFoundError):
        await use_case(tutor_claims, homework.id, material.id)
    get_materials_by_ids.assert_not_awaited()
    storage.generate_presigned_download_url.assert_not_awaited()


async def test_reports_an_attached_material_that_is_gone(
    use_case, homework_material_repo, get_materials_by_ids, homework, material, tutor_claims
):
    homework_material_repo.exists.return_value = True
    get_materials_by_ids.return_value = []

    with pytest.raises(ResourceNotFoundError):
        await use_case(tutor_claims, homework.id, material.id)


async def test_has_nothing_to_download_for_a_link(
    use_case, homework_attachment_repo, homework, tutor_claims
):
    link = HomeworkAttachment(homework_id=homework.id, kind=AttachmentKind.LINK, url="https://a.io")
    homework_attachment_repo.get.return_value = link

    with pytest.raises(InvalidInputError):
        await use_case(tutor_claims, homework.id, link.id)


async def test_reports_an_unknown_attachment(use_case, homework, tutor_claims):
    with pytest.raises(ResourceNotFoundError):
        await use_case(tutor_claims, homework.id, uuid4())


@pytest.mark.usefixtures("foreign_homework")
async def test_refuses_a_foreign_homework(
    use_case, homework_attachment_repo, homework, tutor_claims
):
    with pytest.raises(ResourceNotFoundError):
        await use_case(tutor_claims, homework.id, uuid4())
    homework_attachment_repo.get.assert_not_awaited()
