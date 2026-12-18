from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from lumen.core.errors import InvalidStateError
from lumen.shared.domain.ids import HomeworkId, TutorStudentId
from lumen.workspace.domain.entities import HomeworkSubmission
from lumen.workspace.domain.enums import SubmissionStatus

DUE = datetime(2026, 10, 20, 18, 0, tzinfo=UTC)


@pytest.fixture
def submission() -> HomeworkSubmission:
    return HomeworkSubmission(
        homework_id=HomeworkId(uuid4()), tutor_student_id=TutorStudentId(uuid4())
    )


def test_starts_as_an_unsubmitted_draft(submission):
    assert submission.status is SubmissionStatus.DRAFT
    assert submission.submitted_at is None
    assert not submission.is_reviewed


def test_is_on_time_up_to_the_due_date(submission):
    submission.submit("x = 4", DUE, DUE)

    assert submission.status is SubmissionStatus.SUBMITTED_ON_TIME
    assert submission.submitted_at == DUE
    assert submission.answer == "x = 4"


def test_is_late_after_the_due_date(submission):
    submission.submit(None, DUE, DUE + timedelta(seconds=1))

    assert submission.status is SubmissionStatus.SUBMITTED_LATE


def test_is_never_late_without_a_due_date(submission):
    submission.submit("done", None, DUE + timedelta(days=365))

    assert submission.status is SubmissionStatus.SUBMITTED_ON_TIME


def test_a_new_submit_replaces_the_answer_and_the_time(submission):
    submission.submit("first", DUE, DUE - timedelta(days=1))
    submission.submit("second", DUE, DUE + timedelta(hours=1))

    assert (submission.answer, submission.status) == ("second", SubmissionStatus.SUBMITTED_LATE)
    assert submission.submitted_at == DUE + timedelta(hours=1)
    assert submission.updated_at == DUE + timedelta(hours=1)


def test_a_revision_takes_a_submit_back_to_draft(submission):
    submission.submit("x = 4", DUE, DUE)

    submission.revise()

    assert (submission.status, submission.submitted_at) == (SubmissionStatus.DRAFT, None)
    assert submission.answer == "x = 4"


def test_a_reviewed_submission_cannot_be_revised(submission):
    submission.status = SubmissionStatus.REVIEWED

    with pytest.raises(InvalidStateError):
        submission.revise()


def test_a_review_records_the_grade_and_feedback(submission):
    submission.submit("x = 4", None, DUE)

    submission.review(9, "Neat work", DUE + timedelta(days=1))

    assert submission.status is SubmissionStatus.REVIEWED
    assert (submission.grade, submission.feedback) == (9, "Neat work")
    assert submission.feedback_at == DUE + timedelta(days=1)


def test_a_new_review_replaces_the_grade(submission):
    submission.submit("x = 4", None, DUE)
    submission.review(6, "Check line 2", DUE)

    submission.review(8, None, DUE + timedelta(hours=1))

    assert (submission.grade, submission.feedback) == (8, None)


def test_a_draft_cannot_be_graded(submission):
    with pytest.raises(InvalidStateError):
        submission.review(7, None, DUE)
