import pytest

from lumen.core.errors import ResourceNotFoundError
from lumen.workspace.application.dto import ReserveUploadCommand
from lumen.workspace.application.usecases.reserve_homework_upload import (
    ReserveHomeworkUploadUseCase,
)

FILE = ReserveUploadCommand(
    file_name="worksheet.pdf", mime_type="application/pdf", file_size_bytes=2_048
)


@pytest.fixture
def use_case(storage, get_owned_homework) -> ReserveHomeworkUploadUseCase:
    return ReserveHomeworkUploadUseCase(storage, get_owned_homework)


async def test_signs_an_upload_under_the_homework(use_case, storage, homework, tutor_id):
    upload = await use_case(tutor_id, homework.id, FILE)

    storage.generate_presigned_upload_url.assert_awaited_once_with(
        f"homeworks/{homework.id}", "worksheet.pdf", "application/pdf", 2_048
    )
    assert upload.key.startswith(f"homeworks/{homework.id}/")


async def test_stores_nothing(use_case, uow, homework_attachment_repo, homework, tutor_id):
    await use_case(tutor_id, homework.id, FILE)

    homework_attachment_repo.create.assert_not_awaited()
    uow.commit.assert_not_awaited()


@pytest.mark.usefixtures("foreign_homework")
async def test_refuses_a_foreign_homework(use_case, storage, homework, tutor_id):
    with pytest.raises(ResourceNotFoundError):
        await use_case(tutor_id, homework.id, FILE)
    storage.generate_presigned_upload_url.assert_not_awaited()
