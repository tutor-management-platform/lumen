from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from lumen.core.errors import ResourceNotFoundError
from lumen.core.schemas.pagination import PageRequest, PageResponse
from lumen.identity.domain.enums import Role
from lumen.identity.domain.interfaces.security import AccessClaims
from lumen.shared.domain.ids import UserId, WorkspaceId
from lumen.workspace.application.usecases.get_homeworks import GetHomeworksUseCase

PAGE = PageRequest(limit=10, offset=0)
WORKSPACE_ID = WorkspaceId(uuid4())
OTHER_WORKSPACE_ID = WorkspaceId(uuid4())


@pytest.fixture
def homework_repo() -> AsyncMock:
    repo = AsyncMock()
    repo.get_all.return_value = PageResponse.of([], PAGE, 0)
    return repo


@pytest.fixture
def get_accessible_workspace_ids() -> AsyncMock:
    return AsyncMock(return_value=[WORKSPACE_ID, OTHER_WORKSPACE_ID])


@pytest.fixture
def use_case(homework_repo, get_accessible_workspace_ids) -> GetHomeworksUseCase:
    return GetHomeworksUseCase(homework_repo, get_accessible_workspace_ids)


@pytest.fixture(params=[Role.TUTOR, Role.STUDENT])
def claims(request) -> AccessClaims:
    return AccessClaims(user_id=UserId(uuid4()), role=request.param)


async def test_lists_the_homework_of_every_accessible_workspace(
    use_case, homework_repo, get_accessible_workspace_ids, claims
):
    await use_case(claims, None, None, PAGE)

    get_accessible_workspace_ids.assert_awaited_once_with(claims)
    homework_repo.get_all.assert_awaited_once_with([WORKSPACE_ID, OTHER_WORKSPACE_ID], None, PAGE)


async def test_narrows_to_one_accessible_workspace(use_case, homework_repo, claims):
    await use_case(claims, WORKSPACE_ID, None, PAGE)

    homework_repo.get_all.assert_awaited_once_with([WORKSPACE_ID], None, PAGE)


async def test_answers_404_for_a_workspace_out_of_reach(use_case, homework_repo, claims):
    with pytest.raises(ResourceNotFoundError):
        await use_case(claims, WorkspaceId(uuid4()), None, PAGE)
    homework_repo.get_all.assert_not_awaited()


async def test_answers_an_empty_page_without_any_workspace(
    use_case, homework_repo, get_accessible_workspace_ids, claims
):
    get_accessible_workspace_ids.return_value = []

    assert await use_case(claims, None, None, PAGE) == PageResponse.of([], PAGE, 0)
    homework_repo.get_all.assert_not_awaited()
