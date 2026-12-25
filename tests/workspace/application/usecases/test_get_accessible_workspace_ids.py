from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from lumen.identity.domain.enums import Role
from lumen.identity.domain.interfaces.security import AccessClaims
from lumen.shared.domain.ids import TutorStudentId
from lumen.workspace.application.workspaces import GetAccessibleWorkspaceIdsUseCase


@pytest.fixture
def get_tutor_student_ids() -> AsyncMock:
    return AsyncMock(return_value=[])


@pytest.fixture
def use_case(workspace_repo, get_tutor_student_ids) -> GetAccessibleWorkspaceIdsUseCase:
    return GetAccessibleWorkspaceIdsUseCase(workspace_repo, get_tutor_student_ids)


@pytest.fixture
def student_claims(student_id) -> AccessClaims:
    return AccessClaims(user_id=student_id, role=Role.STUDENT)


async def test_gives_a_tutor_their_own_workspaces(
    use_case, workspace_repo, get_tutor_student_ids, tutor_claims, workspace, tutor_id
):
    workspace_repo.get_workspace_ids_by_tutor.return_value = [workspace.id]

    assert await use_case(tutor_claims) == [workspace.id]
    workspace_repo.get_workspace_ids_by_tutor.assert_awaited_once_with(tutor_id)
    get_tutor_student_ids.assert_not_awaited()


async def test_gives_a_member_student_the_workspaces_of_their_roster_entries(
    use_case, workspace_repo, get_tutor_student_ids, student_claims, workspace, student_id
):
    entry_id = TutorStudentId(uuid4())
    get_tutor_student_ids.return_value = [entry_id]
    workspace_repo.get_workspace_ids_by_members.return_value = [workspace.id]

    assert await use_case(student_claims) == [workspace.id]
    get_tutor_student_ids.assert_awaited_once_with(student_id)
    workspace_repo.get_workspace_ids_by_members.assert_awaited_once_with([entry_id])
    workspace_repo.get_workspace_ids_by_tutor.assert_not_awaited()


async def test_gives_a_student_outside_every_workspace_nothing(
    use_case, workspace_repo, get_tutor_student_ids, student_claims
):
    get_tutor_student_ids.return_value = [TutorStudentId(uuid4())]
    workspace_repo.get_workspace_ids_by_members.return_value = []

    assert await use_case(student_claims) == []


async def test_gives_a_student_without_active_roster_entries_nothing(
    use_case, workspace_repo, get_tutor_student_ids, student_claims
):
    workspace_repo.get_workspace_ids_by_members.return_value = []

    assert await use_case(student_claims) == []
    workspace_repo.get_workspace_ids_by_members.assert_awaited_once_with([])
