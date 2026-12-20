from datetime import UTC, datetime

import pytest

from lumen.core.errors import ResourceNotFoundError
from lumen.workspace.application.usecases.get_homework_submissions import (
    GetHomeworkSubmissionsUseCase,
)
from lumen.workspace.domain.entities import HomeworkSubmission

SUBMITTED_AT = datetime(2026, 11, 1, tzinfo=UTC)


@pytest.fixture
def use_case(
    submission_repo, membership_repo, tutor_student_repo, user_repo, get_owned_homework
) -> GetHomeworkSubmissionsUseCase:
    return GetHomeworkSubmissionsUseCase(
        submission_repo, membership_repo, tutor_student_repo, user_repo, get_owned_homework
    )


@pytest.fixture(autouse=True)
def nothing_submitted(submission_repo):
    submission_repo.list_submitted.return_value = []


@pytest.fixture
def handed_in(homework, roster_entry) -> HomeworkSubmission:
    submission = HomeworkSubmission(homework_id=homework.id, tutor_student_id=roster_entry.id)
    submission.submit("x = 4", None, SUBMITTED_AT)
    return submission


async def test_lists_a_member_who_has_not_submitted(
    use_case, membership_repo, membership, roster_entry, homework, tutor_id
):
    membership_repo.list_active.return_value = [membership]

    [entry] = await use_case(tutor_id, homework.id)

    assert entry.tutor_student_id == roster_entry.id
    assert entry.full_name == "John Doe"
    assert entry.submission is None


async def test_pairs_a_member_with_their_submission(
    use_case, membership_repo, submission_repo, membership, handed_in, homework, tutor_id
):
    membership_repo.list_active.return_value = [membership]
    submission_repo.list_submitted.return_value = [handed_in]

    [entry] = await use_case(tutor_id, homework.id)

    assert entry.submission == handed_in


async def test_keeps_the_work_of_a_student_who_left_the_workspace(
    use_case, submission_repo, handed_in, homework, tutor_id
):
    submission_repo.list_submitted.return_value = [handed_in]

    [entry] = await use_case(tutor_id, homework.id)

    assert entry.submission == handed_in


async def test_looks_the_students_up_in_one_call(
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


async def test_skips_the_lookups_for_an_empty_workspace(
    use_case, tutor_student_repo, user_repo, homework, tutor_id
):
    assert await use_case(tutor_id, homework.id) == []

    tutor_student_repo.get_by_ids.assert_not_awaited()
    user_repo.get_by_ids.assert_not_awaited()


@pytest.mark.usefixtures("foreign_homework")
async def test_hides_another_tutors_homework(use_case, homework, other_tutor_id):
    with pytest.raises(ResourceNotFoundError):
        await use_case(other_tutor_id, homework.id)
