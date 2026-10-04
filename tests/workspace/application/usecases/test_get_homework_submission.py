from unittest.mock import AsyncMock

import pytest

from lumen.core.errors import ResourceNotFoundError
from lumen.workspace.application.usecases.get_homework_submission import (
    GetHomeworkSubmissionUseCase,
)
from lumen.workspace.domain.entities import HomeworkSubmission
from lumen.workspace.domain.interfaces.repositories import HomeworkSubmissionRepository


@pytest.fixture
def submission(homework, student_id) -> HomeworkSubmission:
    return HomeworkSubmission.submit(homework.id, student_id, None, "42", [])


@pytest.fixture
def submission_repo(submission) -> AsyncMock:
    repo = AsyncMock(spec=HomeworkSubmissionRepository)
    repo.get.return_value = submission
    return repo


@pytest.fixture
def get_assigned_homework(homework) -> AsyncMock:
    return AsyncMock(return_value=homework)


@pytest.fixture
def use_case(submission_repo, get_assigned_homework) -> GetHomeworkSubmissionUseCase:
    return GetHomeworkSubmissionUseCase(submission_repo, get_assigned_homework)


async def test_returns_the_students_own_submission(
    use_case, submission_repo, submission, homework, student_id
):
    assert await use_case(student_id, homework.id) == submission
    submission_repo.get.assert_awaited_once_with(homework.id, student_id)


async def test_reports_a_homework_not_submitted_yet(
    use_case, submission_repo, homework, student_id
):
    submission_repo.get.return_value = None

    with pytest.raises(ResourceNotFoundError):
        await use_case(student_id, homework.id)


async def test_checks_the_homework_is_assigned_first(
    use_case, get_assigned_homework, submission_repo, homework, student_id
):
    get_assigned_homework.side_effect = ResourceNotFoundError("Homework", homework.id)

    with pytest.raises(ResourceNotFoundError):
        await use_case(student_id, homework.id)
    submission_repo.get.assert_not_awaited()
