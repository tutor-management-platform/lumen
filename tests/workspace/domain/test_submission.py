from datetime import UTC, datetime, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest

from lumen.shared.domain.ids import HomeworkId, TutorStudentId
from lumen.shared.errors import InvalidStateError
from lumen.workspace.domain.submission import HomeworkSubmission, SubmissionStatus

DUE = datetime(2026, 10, 20, 18, 0, tzinfo=UTC)


@pytest.fixture
def submission() -> HomeworkSubmission:
    return HomeworkSubmission(
        homework_id=HomeworkId(uuid4()), tutor_student_id=TutorStudentId(uuid4())
    )


# GIVEN a new submission
# WHEN nothing is done with it
# THEN it is a draft that is neither handed in nor reviewed
def test_starts_as_an_unsubmitted_draft(submission):
    assert submission.status is SubmissionStatus.DRAFT
    assert submission.submitted_at is None
    assert not submission.is_reviewed


# GIVEN a homework with a due date
# WHEN it is handed in exactly at this time
# THEN the submission is on time and keeps the answer
def test_is_on_time_up_to_the_due_date(submission):
    submission.submit("x = 4", DUE, DUE)

    assert submission.status is SubmissionStatus.SUBMITTED_ON_TIME
    assert submission.submitted_at == DUE
    assert submission.answer == "x = 4"


# GIVEN a homework due at 23:59 in Warsaw
# WHEN it is handed in on that day in the morning and in the evening before the deadline
# THEN both submissions are on time
@pytest.mark.parametrize("hour", [9, 23], ids=["morning", "evening"])
def test_is_on_time_on_the_due_day_before_the_deadline(submission, hour):
    warsaw = ZoneInfo("Europe/Warsaw")
    due = datetime(2026, 10, 20, 23, 59, tzinfo=warsaw)

    submission.submit("x = 4", due, datetime(2026, 10, 20, hour, 0, tzinfo=warsaw))

    assert submission.status is SubmissionStatus.SUBMITTED_ON_TIME


# GIVEN a homework with a due date
# WHEN it is handed in one second later
# THEN the submission is late
def test_is_late_after_the_due_date(submission):
    submission.submit(None, DUE, DUE + timedelta(seconds=1))

    assert submission.status is SubmissionStatus.SUBMITTED_LATE


# GIVEN a homework without a due date
# WHEN it is handed in a year later
# THEN the submission is on time
def test_is_never_late_without_a_due_date(submission):
    submission.submit("done", None, DUE + timedelta(days=365))

    assert submission.status is SubmissionStatus.SUBMITTED_ON_TIME


# GIVEN a submission handed in on time
# WHEN it is handed in again after the due date
# THEN the answer, the time and the status are the new ones
def test_a_new_submit_replaces_the_answer_and_the_time(submission):
    submission.submit("first", DUE, DUE - timedelta(days=1))
    submission.submit("second", DUE, DUE + timedelta(hours=1))

    assert (submission.answer, submission.status) == ("second", SubmissionStatus.SUBMITTED_LATE)
    assert submission.submitted_at == DUE + timedelta(hours=1)
    assert submission.updated_at == DUE + timedelta(hours=1)


# GIVEN a submission that is handed in
# WHEN it is revised
# THEN it is a draft again and keeps the answer
def test_a_revision_takes_a_submit_back_to_draft(submission):
    submission.submit("x = 4", DUE, DUE)

    submission.revise()

    assert (submission.status, submission.submitted_at) == (SubmissionStatus.DRAFT, None)
    assert submission.answer == "x = 4"


# GIVEN a submission that is already reviewed
# WHEN it is revised
# THEN the change is refused
def test_a_reviewed_submission_cannot_be_revised(submission):
    submission.status = SubmissionStatus.REVIEWED

    with pytest.raises(InvalidStateError):
        submission.revise()


# GIVEN a submission that is handed in
# WHEN it is reviewed
# THEN it has the grade, the comment and the time of the review
def test_a_review_records_the_grade_and_feedback(submission):
    submission.submit("x = 4", None, DUE)

    submission.review(9, "Neat work", DUE + timedelta(days=1))

    assert submission.status is SubmissionStatus.REVIEWED
    assert (submission.grade, submission.feedback) == (9, "Neat work")
    assert submission.feedback_at == DUE + timedelta(days=1)


# GIVEN a submission that is already reviewed
# WHEN it is reviewed again without a comment
# THEN the grade is the new one, and the old comment is gone
def test_a_new_review_replaces_the_grade(submission):
    submission.submit("x = 4", None, DUE)
    submission.review(6, "Check line 2", DUE)

    submission.review(8, None, DUE + timedelta(hours=1))

    assert (submission.grade, submission.feedback) == (8, None)


# GIVEN a draft
# WHEN it is reviewed
# THEN the change is refused
def test_a_draft_cannot_be_graded(submission):
    with pytest.raises(InvalidStateError):
        submission.review(7, None, DUE)
