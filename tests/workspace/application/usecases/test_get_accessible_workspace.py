from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from lumen.core.errors import ResourceNotFoundError
from lumen.identity.domain.enums import Role
from lumen.identity.domain.interfaces.security import AccessClaims
from lumen.shared.domain.ids import WorkspaceId
from lumen.workspace.application.workspaces import GetAccessibleWorkspaceUseCase


@pytest.fixture
def get_accessible_workspace_ids(workspace) -> AsyncMock:
    return AsyncMock(return_value=[workspace.id])


@pytest.fixture
def use_case(workspace_repo, get_accessible_workspace_ids) -> GetAccessibleWorkspaceUseCase:
    return GetAccessibleWorkspaceUseCase(workspace_repo, get_accessible_workspace_ids)


@pytest.fixture
def student_claims(student_id) -> AccessClaims:
    return AccessClaims(user_id=student_id, role=Role.STUDENT)


async def test_returns_the_workspace_to_its_tutor(use_case, tutor_claims, workspace):
    assert await use_case(tutor_claims, workspace.id) == workspace


async def test_returns_the_workspace_to_a_member(use_case, student_claims, workspace):
    assert await use_case(student_claims, workspace.id) == workspace


async def test_hides_a_workspace_of_another_tutor(
    use_case, workspace_repo, get_accessible_workspace_ids, other_tutor_id, workspace
):
    get_accessible_workspace_ids.return_value = []

    with pytest.raises(ResourceNotFoundError):
        await use_case(AccessClaims(user_id=other_tutor_id, role=Role.TUTOR), workspace.id)
    workspace_repo.get_by_id.assert_not_awaited()


async def test_hides_a_workspace_from_a_non_member(
    use_case, get_accessible_workspace_ids, student_claims, workspace
):
    get_accessible_workspace_ids.return_value = []

    with pytest.raises(ResourceNotFoundError):
        await use_case(student_claims, workspace.id)


async def test_answers_an_unknown_id_the_same_way(use_case, tutor_claims):
    with pytest.raises(ResourceNotFoundError):
        await use_case(tutor_claims, WorkspaceId(uuid4()))
