from unittest.mock import AsyncMock

import pytest

from lumen.core.errors import ResourceNotFoundError
from lumen.workspace.application.usecases.get_owned_homework import GetOwnedHomeworkUseCase
from lumen.workspace.domain.interfaces.repositories.homework_repo import HomeworkRepository


@pytest.fixture
def homework_repo(homework) -> AsyncMock:
    repo = AsyncMock(spec=HomeworkRepository)
    repo.get_by_id.return_value = homework
    return repo


@pytest.fixture
def use_case(homework_repo, workspace_repo) -> GetOwnedHomeworkUseCase:
    return GetOwnedHomeworkUseCase(homework_repo, workspace_repo)


async def test_returns_homework_of_the_tutors_workspace(use_case, homework, tutor_id):
    assert await use_case(tutor_id, homework.id) == homework


async def test_hides_homework_of_another_tutor(use_case, homework, other_tutor_id):
    with pytest.raises(ResourceNotFoundError):
        await use_case(other_tutor_id, homework.id)


async def test_reports_a_missing_homework_the_same_way(use_case, homework_repo, homework, tutor_id):
    homework_repo.get_by_id.return_value = None

    with pytest.raises(ResourceNotFoundError):
        await use_case(tutor_id, homework.id)


async def test_reports_a_homework_without_its_workspace_the_same_way(
    use_case, workspace_repo, homework, tutor_id
):
    workspace_repo.get_by_id.return_value = None

    with pytest.raises(ResourceNotFoundError):
        await use_case(tutor_id, homework.id)
