from uuid import uuid4

import pytest

from lumen.core.errors import ResourceNotFoundError, StorageUnavailableError
from lumen.workspace.application.usecases.detach_from_homework import DetachFromHomeworkUseCase
from lumen.workspace.domain.entities import HomeworkAttachment
from lumen.workspace.domain.enums import AttachmentKind


@pytest.fixture
def use_case(uow, homework_attachment_repo, homework_material_repo, storage, get_owned_homework):
    return DetachFromHomeworkUseCase(
        uow, homework_attachment_repo, homework_material_repo, storage, get_owned_homework
    )


@pytest.fixture
def stored_file(homework_attachment_repo, homework) -> HomeworkAttachment:
    attachment = HomeworkAttachment(
        homework_id=homework.id,
        kind=AttachmentKind.FILE,
        name="worksheet.pdf",
        s3_object_key="homeworks/h/1.pdf",
        mime_type="application/pdf",
        file_size_bytes=2_048,
    )
    homework_attachment_repo.get.return_value = attachment
    return attachment


async def test_removes_a_one_off_file_and_its_object(
    use_case,
    homework_attachment_repo,
    homework_material_repo,
    storage,
    uow,
    stored_file,
    homework,
    tutor_id,
):
    await use_case(tutor_id, homework.id, stored_file.id)

    homework_attachment_repo.delete.assert_awaited_once_with(stored_file.id)
    uow.commit.assert_awaited_once()
    storage.delete_object.assert_awaited_once_with("homeworks/h/1.pdf")
    homework_material_repo.delete.assert_not_awaited()


async def test_keeps_the_detach_when_storage_is_down(
    use_case, homework_attachment_repo, storage, uow, stored_file, homework, tutor_id
):
    storage.delete_object.side_effect = StorageUnavailableError("down")

    await use_case(tutor_id, homework.id, stored_file.id)

    uow.commit.assert_awaited_once()


async def test_removes_a_link_without_touching_storage(
    use_case, homework_attachment_repo, storage, homework, tutor_id
):
    link = HomeworkAttachment(homework_id=homework.id, kind=AttachmentKind.LINK, url="https://a.io")
    homework_attachment_repo.get.return_value = link

    await use_case(tutor_id, homework.id, link.id)

    homework_attachment_repo.delete.assert_awaited_once_with(link.id)
    storage.delete_object.assert_not_awaited()


async def test_unlinks_a_library_material_and_keeps_it(
    use_case, homework_material_repo, storage, uow, homework, material, tutor_id
):
    await use_case(tutor_id, homework.id, material.id)

    homework_material_repo.delete.assert_awaited_once_with(homework.id, material.id)
    uow.commit.assert_awaited_once()
    storage.delete_object.assert_not_awaited()


async def test_is_idempotent_for_an_unknown_id(use_case, storage, homework, tutor_id):
    await use_case(tutor_id, homework.id, uuid4())

    storage.delete_object.assert_not_awaited()


@pytest.mark.usefixtures("foreign_homework")
async def test_refuses_a_foreign_homework(
    use_case, homework_attachment_repo, homework_material_repo, homework, tutor_id
):
    with pytest.raises(ResourceNotFoundError):
        await use_case(tutor_id, homework.id, uuid4())
    homework_attachment_repo.delete.assert_not_awaited()
    homework_material_repo.delete.assert_not_awaited()
