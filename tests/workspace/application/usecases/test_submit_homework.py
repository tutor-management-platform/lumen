from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from lumen.core.errors import InvalidInputError, ResourceNotFoundError, StorageUnavailableError
from lumen.core.storage import FileStorage, PresignedUpload
from lumen.shared.domain.ids import SubmissionAttachmentId
from lumen.workspace.application.dto.homework_submission import (
    NewAttachment,
    SubmitHomeworkCommand,
)
from lumen.workspace.application.usecases.submit_homework import SubmitHomeworkUseCase
from lumen.workspace.domain.entities import HomeworkSubmission, SubmissionAttachment
from lumen.workspace.domain.interfaces.repositories import HomeworkSubmissionRepository

NEW_FILE = NewAttachment(file_name="answer.pdf", mime_type="application/pdf", file_size_bytes=2_048)


def presigned(prefix: str, filename: str, *_args) -> PresignedUpload:
    return PresignedUpload(
        key=f"{prefix}/{filename}",
        url=f"https://storage.test/{prefix}/{filename}",
        required_headers={"Content-Type": "application/pdf"},
        expires_at=datetime.now(UTC) + timedelta(minutes=15),
    )


def stored_attachment(name: str) -> SubmissionAttachment:
    return SubmissionAttachment(
        file_name=name,
        mime_type="application/pdf",
        file_size_bytes=1_024,
        s3_object_key=f"homework-submissions/old/{name}",
    )


@pytest.fixture
def submission_repo() -> AsyncMock:
    repo = AsyncMock(spec=HomeworkSubmissionRepository)
    repo.get.return_value = None
    return repo


@pytest.fixture
def storage() -> AsyncMock:
    storage = AsyncMock(spec=FileStorage)
    storage.generate_presigned_upload_url.side_effect = presigned
    return storage


@pytest.fixture
def get_assigned_homework(make_homework) -> AsyncMock:
    return AsyncMock(return_value=make_homework(due_date=datetime.now(UTC) + timedelta(days=1)))


@pytest.fixture
def homework(get_assigned_homework):
    return get_assigned_homework.return_value


@pytest.fixture
def use_case(uow, submission_repo, storage, get_assigned_homework) -> SubmitHomeworkUseCase:
    return SubmitHomeworkUseCase(uow, submission_repo, storage, get_assigned_homework)


class TestFirstSubmission:
    async def test_stores_the_answer_and_commits(
        self, use_case, submission_repo, uow, homework, student_id
    ):
        receipt = await use_case(student_id, homework.id, SubmitHomeworkCommand(answer="42"))

        submission_repo.create.assert_awaited_once_with(receipt.submission)
        uow.commit.assert_awaited_once()
        assert receipt.submission.answer == "42"
        assert receipt.submission.student_id == student_id
        assert not receipt.submission.late
        assert receipt.uploads == []

    async def test_hands_out_an_upload_url_per_new_file(
        self, use_case, storage, homework, student_id
    ):
        receipt = await use_case(
            student_id, homework.id, SubmitHomeworkCommand(new_attachments=[NEW_FILE])
        )

        [attachment] = receipt.submission.attachments
        [upload] = receipt.uploads
        assert upload.attachment_id == attachment.id
        assert attachment.s3_object_key == upload.upload.key
        storage.generate_presigned_upload_url.assert_awaited_once_with(
            f"homework-submissions/{homework.id}/{student_id}",
            "answer.pdf",
            "application/pdf",
            2_048,
        )

    async def test_records_a_submission_after_the_due_date_as_late(
        self, use_case, get_assigned_homework, make_homework, student_id
    ):
        overdue = make_homework(due_date=datetime.now(UTC) - timedelta(days=1))
        get_assigned_homework.return_value = overdue

        receipt = await use_case(student_id, overdue.id, SubmitHomeworkCommand(answer="42"))

        assert receipt.submission.late

    async def test_refuses_homework_that_is_not_assigned(
        self, use_case, get_assigned_homework, submission_repo, uow, homework, student_id
    ):
        get_assigned_homework.side_effect = ResourceNotFoundError("Homework", homework.id)

        with pytest.raises(ResourceNotFoundError):
            await use_case(student_id, homework.id, SubmitHomeworkCommand(answer="42"))
        submission_repo.create.assert_not_awaited()
        uow.commit.assert_not_awaited()

    async def test_refuses_to_keep_attachments_it_never_had(
        self, use_case, submission_repo, homework, student_id
    ):
        command = SubmitHomeworkCommand(
            answer="42", kept_attachment_ids=[SubmissionAttachmentId(uuid4())]
        )

        with pytest.raises(InvalidInputError):
            await use_case(student_id, homework.id, command)
        submission_repo.create.assert_not_awaited()


class TestResubmission:
    @pytest.fixture
    def kept(self) -> SubmissionAttachment:
        return stored_attachment("draft.pdf")

    @pytest.fixture
    def dropped(self) -> SubmissionAttachment:
        return stored_attachment("old.pdf")

    @pytest.fixture
    def previous(self, submission_repo, homework, student_id, kept, dropped) -> HomeworkSubmission:
        submission = HomeworkSubmission.submit(
            homework.id, student_id, homework.due_date, "draft", [kept, dropped]
        )
        submission_repo.get.return_value = submission
        return submission

    async def test_replaces_the_previous_submission(
        self, use_case, submission_repo, previous, kept, homework, student_id
    ):
        command = SubmitHomeworkCommand(
            answer="final", kept_attachment_ids=[kept.id], new_attachments=[NEW_FILE]
        )

        receipt = await use_case(student_id, homework.id, command)

        submission_repo.update.assert_awaited_once_with(receipt.submission)
        submission_repo.create.assert_not_awaited()
        assert receipt.submission.id == previous.id
        assert receipt.submission.answer == "final"
        assert [a.file_name for a in receipt.submission.attachments] == ["draft.pdf", "answer.pdf"]

    async def test_deletes_the_files_it_no_longer_keeps(
        self, use_case, storage, uow, previous, kept, dropped, homework, student_id
    ):
        command = SubmitHomeworkCommand(answer="final", kept_attachment_ids=[kept.id])

        await use_case(student_id, homework.id, command)

        uow.commit.assert_awaited_once()
        storage.delete_object.assert_awaited_once_with(dropped.s3_object_key)

    async def test_keeps_the_submission_when_storage_cleanup_fails(
        self, use_case, storage, uow, previous, homework, student_id
    ):
        storage.delete_object.side_effect = StorageUnavailableError("down")

        receipt = await use_case(student_id, homework.id, SubmitHomeworkCommand(answer="final"))

        uow.commit.assert_awaited_once()
        assert receipt.submission.attachments == []

    async def test_ignores_a_kept_attachment_listed_twice(
        self, use_case, previous, kept, homework, student_id
    ):
        command = SubmitHomeworkCommand(kept_attachment_ids=[kept.id, kept.id])

        receipt = await use_case(student_id, homework.id, command)

        assert receipt.submission.attachments == [kept]
