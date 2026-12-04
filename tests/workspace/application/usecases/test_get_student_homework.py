from unittest.mock import AsyncMock

import pytest

from lumen.core.errors import ResourceNotFoundError
from lumen.workspace.application.usecases.get_student_homework import GetStudentHomeworkUseCase
from lumen.workspace.domain.interfaces.repositories.homework_repo import HomeworkRepository


@pytest.fixture
def homework_repo(homework) -> AsyncMock:
    repo = AsyncMock(spec=HomeworkRepository)
    repo.get_by_id.return_value = homework
    return repo


@pytest.fixture
def homework(make_homework, workspace):
    return make_homework(workspace_id=workspace.id)


@pytest.fixture
def use_case(homework_repo, workspace_repo, membership_repo) -> GetStudentHomeworkUseCase:
    return GetStudentHomeworkUseCase(homework_repo, workspace_repo, membership_repo)


async def test_returns_the_homework_of_a_workspace_the_student_is_in(
    use_case, membership_repo, membership, homework, workspace, student_id
):
    membership_repo.find_for_student.return_value = membership

    found = await use_case(student_id, homework.id)

    assert found.homework == homework
    assert found.tutor_student_id == membership.tutor_student_id
    assert found.tutor_id == workspace.tutor_id
    assert found.workspace_active
    membership_repo.find_for_student.assert_awaited_once_with(workspace.id, student_id)


async def test_hides_the_homework_of_a_workspace_the_student_is_not_in(
    use_case, membership_repo, homework, other_student_id
):
    membership_repo.find_for_student.return_value = None

    with pytest.raises(ResourceNotFoundError):
        await use_case(other_student_id, homework.id)


async def test_reports_a_missing_homework_the_same_way(
    use_case, homework_repo, membership_repo, homework, student_id
):
    homework_repo.get_by_id.return_value = None

    with pytest.raises(ResourceNotFoundError):
        await use_case(student_id, homework.id)
    membership_repo.find_for_student.assert_not_awaited()


async def test_tells_when_the_workspace_is_archived(
    use_case, membership_repo, membership, workspace, homework, student_id
):
    membership_repo.find_for_student.return_value = membership
    workspace.archive()

    assert not (await use_case(student_id, homework.id)).workspace_active
