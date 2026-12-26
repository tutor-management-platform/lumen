from datetime import UTC, datetime
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from lumen.shared.domain.ids import SubmissionAttachmentId
from lumen.shared.errors import InvalidInputError, ResourceNotFoundError
from lumen.workspace.application.grading import (
    GetHomeworkSubmissionsUseCase,
    GetReviewableAttachmentDownloadUrlUseCase,
    GetReviewableSubmissionUseCase,
    GradeSubmissionUseCase,
)
from lumen.workspace.application.submissions import GradeSubmissionCommand, SubmissionView
from lumen.workspace.domain.attachment import AttachmentKind
from lumen.workspace.domain.submission import (
    HomeworkSubmission,
    SubmissionAttachment,
    SubmissionStatus,
)

SUBMITTED_AT = datetime(2026, 11, 1, tzinfo=UTC)


class TestGetHomeworkSubmissions:
    @pytest.fixture
    def use_case(
        self, submission_repo, membership_repo, tutor_student_repo, user_repo, homework_repo
    ) -> GetHomeworkSubmissionsUseCase:
        return GetHomeworkSubmissionsUseCase(
            submission_repo, membership_repo, tutor_student_repo, user_repo, homework_repo
        )

    @pytest.fixture(autouse=True)
    def nothing_submitted(self, submission_repo):
        submission_repo.list_submitted.return_value = []

    @pytest.fixture
    def handed_in(self, homework, roster_entry) -> HomeworkSubmission:
        submission = HomeworkSubmission(homework_id=homework.id, tutor_student_id=roster_entry.id)
        submission.submit("x = 4", None, SUBMITTED_AT)
        return submission

    # GIVEN a student of the class who has not handed in the homework
    # WHEN the tutor opens the submissions
    # THEN the student is listed without a submission
    async def test_lists_a_member_who_has_not_submitted(
        self, use_case, membership_repo, membership, roster_entry, homework, tutor_id
    ):
        membership_repo.list_active.return_value = [membership]

        [entry] = await use_case(tutor_id, homework.id)

        assert entry.tutor_student_id == roster_entry.id
        assert entry.full_name == "John Doe"
        assert entry.submission is None

    # GIVEN a student of the class who has handed in the homework
    # WHEN the tutor opens the submissions
    # THEN the student is listed with this submission
    async def test_pairs_a_member_with_their_submission(
        self, use_case, membership_repo, submission_repo, membership, handed_in, homework, tutor_id
    ):
        membership_repo.list_active.return_value = [membership]
        submission_repo.list_submitted.return_value = [handed_in]

        [entry] = await use_case(tutor_id, homework.id)

        assert entry.submission == handed_in

    # GIVEN a student who handed in the homework and then left the class
    # WHEN the tutor opens the submissions
    # THEN the submission is still listed
    async def test_keeps_the_work_of_a_student_who_left_the_workspace(
        self, use_case, submission_repo, handed_in, homework, tutor_id
    ):
        submission_repo.list_submitted.return_value = [handed_in]

        [entry] = await use_case(tutor_id, homework.id)

        assert entry.submission == handed_in

    # GIVEN a student who is in the class and has handed in the homework
    # WHEN the tutor opens the submissions
    # THEN the student is looked up once, and not once for each source
    async def test_looks_the_students_up_in_one_call(
        self,
        use_case,
        membership_repo,
        submission_repo,
        tutor_student_repo,
        user_repo,
        membership,
        handed_in,
        roster_entry,
        homework,
        tutor_id,
    ):
        membership_repo.list_active.return_value = [membership]
        submission_repo.list_submitted.return_value = [handed_in]

        await use_case(tutor_id, homework.id)

        tutor_student_repo.get_by_ids.assert_awaited_once_with([roster_entry.id])
        user_repo.get_by_ids.assert_awaited_once_with([roster_entry.student_id])

    # GIVEN a class without students and submissions
    # WHEN the tutor opens the submissions
    # THEN the list is empty, and no student is looked up
    async def test_skips_the_lookups_for_an_empty_workspace(
        self, use_case, tutor_student_repo, user_repo, homework, tutor_id
    ):
        assert await use_case(tutor_id, homework.id) == []

        tutor_student_repo.get_by_ids.assert_not_awaited()
        user_repo.get_by_ids.assert_not_awaited()

    # GIVEN a homework of another tutor
    # WHEN the submissions are opened
    # THEN the homework is not found, and the students of the class are not read
    @pytest.mark.usefixtures("foreign_homework")
    async def test_hides_another_tutors_homework(
        self, use_case, homework_repo, membership_repo, homework, other_tutor_id
    ):
        with pytest.raises(ResourceNotFoundError):
            await use_case(other_tutor_id, homework.id)

        homework_repo.get_for_tutor.assert_awaited_once_with(other_tutor_id, homework.id)
        membership_repo.list_active.assert_not_awaited()


class TestGetReviewableSubmission:
    @pytest.fixture
    def use_case(self, submission_repo, homework_repo) -> GetReviewableSubmissionUseCase:
        return GetReviewableSubmissionUseCase(submission_repo, homework_repo)

    @pytest.fixture(autouse=True)
    def submitted(self, submission_repo, submission):
        submission.submit("x = 4", None, datetime(2026, 11, 1, tzinfo=UTC))
        submission_repo.get_submitted.return_value = submission

    # GIVEN a submission handed in with a link
    # WHEN the tutor opens it
    # THEN they get it with the link and it is read without a lock
    async def test_returns_the_submission_with_its_attachments(
        self, use_case, submission_repo, submission, homework, tutor_id
    ):
        link = SubmissionAttachment(
            submission_id=submission.id, kind=AttachmentKind.LINK, url="https://a.io"
        )
        submission_repo.list_attachments.return_value = [link]

        view = await use_case(tutor_id, homework.id, submission.id)

        assert (view.submission, view.attachments) == (submission, [link])
        submission_repo.get_submitted.assert_awaited_once_with(
            homework.id, submission.id, for_update=False
        )

    # GIVEN a submission that is not handed in
    # WHEN the tutor opens it
    # THEN it is not found
    async def test_hides_a_submission_that_is_not_handed_in(
        self, use_case, submission_repo, submission, homework, tutor_id
    ):
        submission_repo.get_submitted.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, homework.id, submission.id)

    # GIVEN a homework of another tutor
    # WHEN a submission to it is opened
    # THEN the homework is not found, and the submission is not read
    @pytest.mark.usefixtures("foreign_homework")
    async def test_hides_a_submission_to_another_tutors_homework(
        self, use_case, homework_repo, submission_repo, submission, homework, other_tutor_id
    ):
        with pytest.raises(ResourceNotFoundError):
            await use_case(other_tutor_id, homework.id, submission.id)

        homework_repo.get_for_tutor.assert_awaited_once_with(other_tutor_id, homework.id)
        submission_repo.get_submitted.assert_not_awaited()


class TestGetReviewableAttachmentDownloadUrl:
    @pytest.fixture
    def file(self, submission) -> SubmissionAttachment:
        return SubmissionAttachment(
            submission_id=submission.id,
            kind=AttachmentKind.FILE,
            name="answer.pdf",
            s3_object_key="homeworks/h/submissions/s/answer.pdf",
            mime_type="application/pdf",
            file_size_bytes=2_048,
        )

    @pytest.fixture
    def link(self, submission) -> SubmissionAttachment:
        return SubmissionAttachment(
            submission_id=submission.id, kind=AttachmentKind.LINK, url="https://a.io"
        )

    @pytest.fixture
    def get_reviewable_submission(self, submission) -> AsyncMock:
        return AsyncMock(return_value=SubmissionView(submission=submission, attachments=[]))

    @pytest.fixture
    def use_case(
        self, submission_repo, storage, get_reviewable_submission
    ) -> GetReviewableAttachmentDownloadUrlUseCase:
        return GetReviewableAttachmentDownloadUrlUseCase(
            submission_repo, storage, get_reviewable_submission
        )

    # GIVEN a submission with a file
    # WHEN the tutor downloads the file
    # THEN the link is signed with the name of the file
    async def test_signs_a_file_of_the_submission(
        self, use_case, submission_repo, storage, submission, file, homework, tutor_id
    ):
        submission_repo.get_attachment.return_value = file

        url = await use_case(tutor_id, homework.id, submission.id, file.id)

        assert url == "https://storage.test/download"
        storage.generate_presigned_download_url.assert_awaited_once_with(
            file.s3_object_key, "answer.pdf"
        )

    # GIVEN a submission with a link
    # WHEN the tutor downloads it
    # THEN the request is refused, because a link has no file
    async def test_a_link_has_nothing_to_sign(
        self, use_case, submission_repo, submission, link, homework, tutor_id
    ):
        submission_repo.get_attachment.return_value = link

        with pytest.raises(InvalidInputError):
            await use_case(tutor_id, homework.id, submission.id, link.id)

    # GIVEN an attachment that does not belong to the submission
    # WHEN the tutor downloads it through this submission
    # THEN it is not found, and nothing is signed
    async def test_rejects_an_attachment_of_another_submission(
        self, use_case, submission_repo, storage, submission, homework, tutor_id
    ):
        attachment_id = SubmissionAttachmentId(uuid4())

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, homework.id, submission.id, attachment_id)

        submission_repo.get_attachment.assert_awaited_once_with(submission.id, attachment_id)
        storage.generate_presigned_download_url.assert_not_awaited()


class TestGradeSubmission:
    @pytest.fixture
    def get_reviewable_submission(self, submission) -> AsyncMock:
        submission.submit("x = 4", None, datetime(2026, 11, 1, tzinfo=UTC))
        return AsyncMock(return_value=SubmissionView(submission=submission, attachments=[]))

    @pytest.fixture
    def use_case(self, uow, submission_repo, get_reviewable_submission) -> GradeSubmissionUseCase:
        return GradeSubmissionUseCase(uow, submission_repo, get_reviewable_submission)

    # GIVEN a homework that was handed in
    # WHEN the tutor grades it with a comment
    # THEN the submission is reviewed and stored with the grade and the comment
    async def test_records_the_grade_and_feedback(
        self, use_case, uow, submission_repo, submission, homework, tutor_id
    ):
        view = await use_case(
            tutor_id, homework.id, submission.id, GradeSubmissionCommand(grade=9, feedback="Neat")
        )

        assert view.submission.status is SubmissionStatus.REVIEWED
        assert (view.submission.grade, view.submission.feedback) == (9, "Neat")
        submission_repo.update.assert_awaited_once_with(submission)
        uow.commit.assert_awaited_once()

    # GIVEN a submission that the tutor may not review
    # WHEN the tutor grades it
    # THEN it is not found, and nothing is stored
    async def test_does_not_grade_what_the_tutor_cannot_review(
        self,
        use_case,
        uow,
        submission_repo,
        get_reviewable_submission,
        submission,
        homework,
        tutor_id,
    ):
        get_reviewable_submission.side_effect = ResourceNotFoundError("Homework", homework.id)

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, homework.id, submission.id, GradeSubmissionCommand(grade=5))

        submission_repo.update.assert_not_awaited()
        uow.commit.assert_not_awaited()

    # GIVEN a grade below or above the scale
    # WHEN a command to grade is built
    # THEN the grade is refused
    @pytest.mark.parametrize("grade", [0, 11])
    def test_the_grade_stays_on_the_scale(self, grade):
        with pytest.raises(ValueError, match="grade"):
            GradeSubmissionCommand(grade=grade)
