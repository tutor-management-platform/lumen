from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from lumen.shared.domain.ids import HomeworkId, WorkspaceMembershipId
from lumen.workspace.domain.entities import HomeworkSubmission
from lumen.workspace.domain.enums import SubmissionStatus

DUE = datetime(2026, 10, 20, 18, 0, tzinfo=UTC)


@pytest.fixture
def submission() -> HomeworkSubmission:
    return HomeworkSubmission(
        homework_id=HomeworkId(uuid4()), workspace_student_id=WorkspaceMembershipId(uuid4())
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
