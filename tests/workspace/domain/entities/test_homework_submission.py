from datetime import timedelta
from uuid import uuid4

import pytest
from pydantic import ValidationError

from lumen.shared.domain.ids import HomeworkId
from lumen.shared.domain.mixins import utcnow
from lumen.workspace.domain.entities import HomeworkSubmission, SubmissionAttachment
from lumen.workspace.domain.entities.homework_submission import MAX_ATTACHMENTS


@pytest.fixture
def homework_id() -> HomeworkId:
    return HomeworkId(uuid4())


def attachment(name: str = "answer.pdf") -> SubmissionAttachment:
    return SubmissionAttachment(
        file_name=name,
        mime_type="application/pdf",
        file_size_bytes=2_048,
        s3_object_key=f"homework-submissions/x/y/{name}",
    )


class TestSubmit:
    def test_records_when_it_was_submitted(self, homework_id, student_id):
        before = utcnow()

        submission = HomeworkSubmission.submit(homework_id, student_id, None, "42", [])

        assert before <= submission.submitted_at <= utcnow()
        assert submission.answer == "42"
        assert not submission.late

    def test_is_on_time_before_the_due_date(self, homework_id, student_id):
        due = utcnow() + timedelta(days=1)

        assert not HomeworkSubmission.submit(homework_id, student_id, due, "42", []).late

    def test_is_late_after_the_due_date(self, homework_id, student_id):
        due = utcnow() - timedelta(minutes=1)

        assert HomeworkSubmission.submit(homework_id, student_id, due, "42", []).late

    def test_accepts_attachments_without_an_answer(self, homework_id, student_id):
        submission = HomeworkSubmission.submit(homework_id, student_id, None, None, [attachment()])

        assert submission.answer is None
        assert len(submission.attachments) == 1

    @pytest.mark.parametrize("answer", [None, "", "   "])
    def test_rejects_a_submission_with_nothing_in_it(self, homework_id, student_id, answer):
        with pytest.raises(ValidationError, match="answer, an attachment or both"):
            HomeworkSubmission.submit(homework_id, student_id, None, answer, [])

    def test_rejects_too_many_attachments(self, homework_id, student_id):
        files = [attachment(f"{n}.pdf") for n in range(MAX_ATTACHMENTS + 1)]

        with pytest.raises(ValidationError):
            HomeworkSubmission.submit(homework_id, student_id, None, None, files)


class TestReplace:
    def test_replaces_the_answer_and_the_attachments(self, homework_id, student_id):
        first = HomeworkSubmission.submit(homework_id, student_id, None, "draft", [attachment()])
        kept = attachment("final.pdf")

        second = first.replace(None, "final", [kept])

        assert second.id == first.id
        assert second.answer == "final"
        assert second.attachments == [kept]
        assert second.created_at == first.created_at
        assert second.submitted_at >= first.submitted_at

    def test_becomes_late_when_resubmitted_after_the_due_date(self, homework_id, student_id):
        due = utcnow() + timedelta(days=1)
        first = HomeworkSubmission.submit(homework_id, student_id, due, "draft", [])

        second = first.replace(utcnow() - timedelta(minutes=1), "final", [])

        assert not first.late
        assert second.late

    def test_cannot_replace_with_an_empty_submission(self, homework_id, student_id):
        first = HomeworkSubmission.submit(homework_id, student_id, None, "draft", [])

        with pytest.raises(ValidationError):
            first.replace(None, None, [])
