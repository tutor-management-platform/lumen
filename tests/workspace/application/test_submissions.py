from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import pytest
from uuid6 import uuid7

from lumen.core.errors import (
    InvalidInputError,
    InvalidStateError,
    ResourceNotFoundError,
    StorageUnavailableError,
)
from lumen.core.storage import ObjectInfo
from lumen.workspace.application.attachments import ReserveUploadCommand
from lumen.workspace.application.submissions import (
    AddSubmissionAttachmentUseCase,
    AddSubmissionFileCommand,
    AddSubmissionLinkCommand,
    GetHomeworkSubmissionUseCase,
    GetSubmissionAttachmentDownloadUrlUseCase,
    OpenSubmissionUseCase,
    RemoveSubmissionAttachmentUseCase,
    ReserveSubmissionUploadUseCase,
    SubmitHomeworkCommand,
    SubmitHomeworkUseCase,
)
from lumen.workspace.domain.attachment import AttachmentKind
from lumen.workspace.domain.submission import SubmissionAttachment, SubmissionStatus

COMMAND = ReserveUploadCommand(
    file_name="answer.pdf", mime_type="application/pdf", file_size_bytes=2_048
)


class TestOpenSubmission:
    @pytest.fixture
    def use_case(self, submission_repo) -> OpenSubmissionUseCase:
        return OpenSubmissionUseCase(submission_repo)

    async def test_reuses_the_students_submission(
        self, use_case, submission_repo, submission, student_homework
    ):
        assert await use_case(student_homework) == submission
        submission_repo.create_or_get.assert_not_awaited()

    async def test_creates_a_draft_on_the_first_action(
        self, use_case, submission_repo, submission, student_homework
    ):
        submission_repo.get.return_value = None
        submission_repo.create_or_get.return_value = submission

        assert await use_case(student_homework) == submission

        (draft,) = submission_repo.create_or_get.await_args.args
        assert draft.status is SubmissionStatus.DRAFT
        assert draft.tutor_student_id == student_homework.tutor_student_id

    async def test_refuses_to_change_a_reviewed_submission(
        self, use_case, submission, student_homework
    ):
        submission.status = SubmissionStatus.REVIEWED

        with pytest.raises(InvalidStateError):
            await use_case(student_homework)

    async def test_refuses_an_archived_workspace_before_creating_anything(
        self, use_case, submission_repo, student_homework
    ):
        archived = student_homework.model_copy(update={"workspace_active": False})

        with pytest.raises(InvalidStateError, match="archived"):
            await use_case(archived)
        submission_repo.get.assert_not_awaited()
        submission_repo.create_or_get.assert_not_awaited()


class TestReserveSubmissionUpload:
    @pytest.fixture
    def open_submission(self, submission) -> AsyncMock:
        return AsyncMock(return_value=submission)

    @pytest.fixture
    def use_case(self, uow, storage, get_student_homework, open_submission):
        return ReserveSubmissionUploadUseCase(uow, storage, get_student_homework, open_submission)

    async def test_reserves_a_key_under_the_students_submission(
        self, use_case, uow, storage, submission, homework, student_id
    ):
        upload = await use_case(student_id, homework.id, COMMAND)

        storage.generate_presigned_upload_url.assert_awaited_once_with(
            f"homeworks/{homework.id}/submissions/{submission.id}",
            "answer.pdf",
            "application/pdf",
            2_048,
        )
        assert upload.key.startswith(f"homeworks/{homework.id}/submissions/{submission.id}/")
        uow.commit.assert_awaited_once()

    async def test_reserves_nothing_for_a_submission_that_cannot_change(
        self, use_case, storage, open_submission, homework, student_id
    ):
        open_submission.side_effect = InvalidStateError(
            "A reviewed submission can no longer change"
        )

        with pytest.raises(InvalidStateError):
            await use_case(student_id, homework.id, COMMAND)
        storage.generate_presigned_upload_url.assert_not_awaited()

    @pytest.mark.usefixtures("outsider")
    async def test_refuses_a_homework_outside_the_students_workspaces(
        self, use_case, storage, homework, other_student_id
    ):
        with pytest.raises(ResourceNotFoundError):
            await use_case(other_student_id, homework.id, COMMAND)
        storage.generate_presigned_upload_url.assert_not_awaited()


class TestAddSubmissionAttachment:
    @pytest.fixture
    def open_submission(self, submission) -> AsyncMock:
        return AsyncMock(return_value=submission)

    @pytest.fixture
    def use_case(self, uow, submission_repo, storage, get_student_homework, open_submission):
        return AddSubmissionAttachmentUseCase(
            uow, submission_repo, storage, get_student_homework, open_submission
        )

    @pytest.fixture
    def key(self, submission, homework) -> str:
        return f"homeworks/{homework.id}/submissions/{submission.id}/{uuid7()}.pdf"

    @pytest.fixture
    def uploaded(self, storage, key) -> None:
        storage.get_object_info.return_value = ObjectInfo(
            key=key, size_bytes=2_048, content_type="application/pdf"
        )

    @pytest.mark.usefixtures("uploaded")
    async def test_attaches_an_uploaded_file_with_its_stored_size_and_type(
        self, use_case, uow, submission_repo, storage, key, submission, homework, student_id
    ):
        attachment = await use_case(
            student_id, homework.id, AddSubmissionFileCommand(key=key, file_name="answer.pdf")
        )

        storage.get_object_info.assert_awaited_once_with(key)
        assert attachment.kind is AttachmentKind.FILE
        assert (attachment.s3_object_key, attachment.name) == (key, "answer.pdf")
        assert (attachment.mime_type, attachment.file_size_bytes) == ("application/pdf", 2_048)
        assert attachment.submission_id == submission.id
        submission_repo.add_attachment.assert_awaited_once_with(attachment)
        uow.commit.assert_awaited_once()

    async def test_refuses_a_file_that_is_not_uploaded_yet(
        self, use_case, uow, submission_repo, storage, key, homework, student_id
    ):
        storage.get_object_info.side_effect = ResourceNotFoundError("Stored file", key)

        with pytest.raises(InvalidStateError):
            await use_case(
                student_id, homework.id, AddSubmissionFileCommand(key=key, file_name="answer.pdf")
            )
        submission_repo.add_attachment.assert_not_awaited()
        uow.commit.assert_not_awaited()

    async def test_refuses_a_key_reserved_for_another_submission(
        self, use_case, submission_repo, storage, homework, student_id
    ):
        foreign = f"homeworks/{homework.id}/submissions/{uuid7()}/{uuid7()}.pdf"

        with pytest.raises(InvalidInputError):
            await use_case(
                student_id, homework.id, AddSubmissionFileCommand(key=foreign, file_name="a.pdf")
            )
        storage.get_object_info.assert_not_awaited()
        submission_repo.add_attachment.assert_not_awaited()

    async def test_attaches_a_link_without_touching_storage(
        self, use_case, submission_repo, storage, homework, student_id
    ):
        attachment = await use_case(
            student_id, homework.id, AddSubmissionLinkCommand(url="https://a.io", name="Draft")
        )

        assert (attachment.url, attachment.name) == ("https://a.io", "Draft")
        storage.get_object_info.assert_not_awaited()

    async def test_a_change_after_submitting_reopens_the_submission(
        self, use_case, submission_repo, submission, homework, student_id
    ):
        submission.submit("x = 4", None, datetime.now(UTC))

        await use_case(student_id, homework.id, AddSubmissionLinkCommand(url="https://a.io"))

        assert submission.status is SubmissionStatus.DRAFT
        assert submission.submitted_at is None
        submission_repo.update.assert_awaited_once_with(submission)

    @pytest.mark.usefixtures("outsider")
    async def test_refuses_a_homework_outside_the_students_workspaces(
        self, use_case, submission_repo, open_submission, homework, other_student_id
    ):
        with pytest.raises(ResourceNotFoundError):
            await use_case(
                other_student_id, homework.id, AddSubmissionLinkCommand(url="https://a.io")
            )
        open_submission.assert_not_awaited()
        submission_repo.add_attachment.assert_not_awaited()


class TestRemoveSubmissionAttachment:
    @pytest.fixture
    def use_case(self, uow, submission_repo, storage, get_student_homework):
        return RemoveSubmissionAttachmentUseCase(
            uow, submission_repo, storage, get_student_homework
        )

    @pytest.fixture
    def file(self, submission, submission_repo) -> SubmissionAttachment:
        attachment = SubmissionAttachment(
            submission_id=submission.id,
            kind=AttachmentKind.FILE,
            name="answer.pdf",
            s3_object_key="homeworks/h/submissions/s/1.pdf",
            mime_type="application/pdf",
            file_size_bytes=2_048,
        )
        submission_repo.get_attachment.return_value = attachment
        return attachment

    async def test_removes_the_row_and_then_the_object(
        self, use_case, uow, submission_repo, storage, submission, file, homework, student_id
    ):
        await use_case(student_id, homework.id, file.id)

        submission_repo.delete_attachment.assert_awaited_once_with(file.id)
        submission_repo.update.assert_awaited_once_with(submission)
        uow.commit.assert_awaited_once()
        storage.delete_object.assert_awaited_once_with(file.s3_object_key)

    async def test_keeps_the_removal_when_storage_is_down(
        self, use_case, uow, storage, file, homework, student_id
    ):
        storage.delete_object.side_effect = StorageUnavailableError("down")

        await use_case(student_id, homework.id, file.id)

        uow.commit.assert_awaited_once()

    async def test_removes_a_link_without_touching_storage(
        self, use_case, submission_repo, storage, submission, homework, student_id
    ):
        link = SubmissionAttachment(
            submission_id=submission.id, kind=AttachmentKind.LINK, url="https://a.io"
        )
        submission_repo.get_attachment.return_value = link

        await use_case(student_id, homework.id, link.id)

        storage.delete_object.assert_not_awaited()

    async def test_reports_an_attachment_of_another_submission(
        self, use_case, submission_repo, file, homework, student_id
    ):
        submission_repo.get_attachment.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(student_id, homework.id, file.id)
        submission_repo.delete_attachment.assert_not_awaited()

    async def test_reports_a_student_without_a_submission(
        self, use_case, submission_repo, file, homework, student_id
    ):
        submission_repo.get.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(student_id, homework.id, file.id)

    async def test_refuses_to_change_a_reviewed_submission(
        self, use_case, uow, submission_repo, storage, submission, file, homework, student_id
    ):
        submission.status = SubmissionStatus.REVIEWED

        with pytest.raises(InvalidStateError):
            await use_case(student_id, homework.id, file.id)

        storage.delete_object.assert_not_awaited()
        submission_repo.delete_attachment.assert_not_awaited()
        uow.commit.assert_not_awaited()

    async def test_a_removal_after_submitting_reopens_the_submission(
        self, use_case, submission, file, homework, student_id
    ):
        submission.submit("x = 4", None, datetime.now(UTC))

        await use_case(student_id, homework.id, file.id)

        assert submission.status is SubmissionStatus.DRAFT

    async def test_refuses_an_archived_workspace(
        self,
        use_case,
        submission_repo,
        storage,
        get_student_homework,
        student_homework,
        file,
        homework,
        student_id,
    ):
        get_student_homework.return_value = student_homework.model_copy(
            update={"workspace_active": False}
        )

        with pytest.raises(InvalidStateError, match="archived"):
            await use_case(student_id, homework.id, file.id)
        submission_repo.delete_attachment.assert_not_awaited()
        storage.delete_object.assert_not_awaited()


def due_in(homework, delta: timedelta) -> None:
    homework.due_date = datetime.now(UTC) + delta


class TestSubmitHomework:
    @pytest.fixture
    def open_submission(self, submission) -> AsyncMock:
        return AsyncMock(return_value=submission)

    @pytest.fixture
    def use_case(self, uow, submission_repo, get_student_homework, open_submission):
        return SubmitHomeworkUseCase(uow, submission_repo, get_student_homework, open_submission)

    @pytest.fixture
    def file(self, submission, submission_repo) -> SubmissionAttachment:
        attachment = SubmissionAttachment(
            submission_id=submission.id,
            kind=AttachmentKind.FILE,
            name="answer.pdf",
            s3_object_key="homeworks/h/submissions/s/1.pdf",
            mime_type="application/pdf",
            file_size_bytes=2_048,
        )
        submission_repo.list_attachments.return_value = [attachment]
        return attachment

    async def test_submits_an_answer_on_time(
        self, use_case, uow, submission_repo, submission, homework, student_id
    ):
        due_in(homework, timedelta(days=1))

        view = await use_case(student_id, homework.id, SubmitHomeworkCommand(answer="x = 4"))

        assert view.submission.status is SubmissionStatus.SUBMITTED_ON_TIME
        assert view.submission.answer == "x = 4"
        assert view.submission.submitted_at is not None
        submission_repo.update.assert_awaited_once_with(submission)
        uow.commit.assert_awaited_once()

    @pytest.mark.usefixtures("file")
    async def test_records_a_late_submission_instead_of_refusing_it(
        self, use_case, homework, student_id
    ):
        due_in(homework, -timedelta(minutes=1))

        view = await use_case(student_id, homework.id, SubmitHomeworkCommand())

        assert view.submission.status is SubmissionStatus.SUBMITTED_LATE

    async def test_accepts_attachments_alone(self, use_case, file, homework, student_id):
        view = await use_case(student_id, homework.id, SubmitHomeworkCommand(answer="  "))

        assert view.submission.answer is None
        assert view.attachments == [file]

    async def test_needs_an_answer_or_an_attachment(self, use_case, uow, homework, student_id):
        with pytest.raises(InvalidInputError):
            await use_case(student_id, homework.id, SubmitHomeworkCommand(answer=""))
        uow.commit.assert_not_awaited()

    @pytest.mark.usefixtures("outsider")
    async def test_refuses_a_homework_outside_the_students_workspaces(
        self, use_case, open_submission, homework, other_student_id
    ):
        with pytest.raises(ResourceNotFoundError):
            await use_case(other_student_id, homework.id, SubmitHomeworkCommand(answer="x"))
        open_submission.assert_not_awaited()


class TestGetHomeworkSubmission:
    @pytest.fixture
    def use_case(self, submission_repo, get_student_homework):
        return GetHomeworkSubmissionUseCase(submission_repo, get_student_homework)

    async def test_returns_the_submission_with_its_attachments(
        self, use_case, submission_repo, submission, homework, student_id, student_homework
    ):
        link = SubmissionAttachment(
            submission_id=submission.id, kind=AttachmentKind.LINK, url="https://a.io"
        )
        submission_repo.list_attachments.return_value = [link]

        view = await use_case(student_id, homework.id)

        assert (view.submission, view.attachments) == (submission, [link])
        submission_repo.get.assert_awaited_once_with(homework.id, student_homework.tutor_student_id)

    async def test_returns_nothing_for_a_homework_not_started_yet(
        self, use_case, submission_repo, homework, student_id
    ):
        submission_repo.get.return_value = None

        assert await use_case(student_id, homework.id) is None

    @pytest.mark.usefixtures("outsider")
    async def test_hides_a_homework_outside_the_students_workspaces(
        self, use_case, homework, other_student_id
    ):
        with pytest.raises(ResourceNotFoundError):
            await use_case(other_student_id, homework.id)


class TestGetSubmissionAttachmentDownloadUrl:
    @pytest.fixture
    def use_case(self, submission_repo, storage, get_student_homework):
        return GetSubmissionAttachmentDownloadUrlUseCase(
            submission_repo, storage, get_student_homework
        )

    async def test_signs_the_students_own_file(
        self, use_case, submission_repo, storage, submission, homework, student_id
    ):
        file = SubmissionAttachment(
            submission_id=submission.id,
            kind=AttachmentKind.FILE,
            name="answer.pdf",
            s3_object_key="homeworks/h/submissions/s/1.pdf",
            mime_type="application/pdf",
            file_size_bytes=2_048,
        )
        submission_repo.get_attachment.return_value = file

        assert await use_case(student_id, homework.id, file.id) == "https://storage.test/download"
        storage.generate_presigned_download_url.assert_awaited_once_with(
            file.s3_object_key, "answer.pdf"
        )

    async def test_has_nothing_to_download_for_a_link(
        self, use_case, submission_repo, submission, homework, student_id
    ):
        link = SubmissionAttachment(
            submission_id=submission.id, kind=AttachmentKind.LINK, url="https://a.io"
        )
        submission_repo.get_attachment.return_value = link

        with pytest.raises(InvalidInputError):
            await use_case(student_id, homework.id, link.id)

    async def test_reports_an_attachment_it_cannot_find(
        self, use_case, submission_repo, storage, submission, homework, student_id
    ):
        with pytest.raises(ResourceNotFoundError):
            await use_case(student_id, homework.id, submission.id)
        storage.generate_presigned_download_url.assert_not_awaited()
