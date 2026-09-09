from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from lumen.core.errors import AccessDeniedError
from lumen.core.schemas.pagination import PageRequest, PageResponse
from lumen.homework.application.use_cases.get_homeworks import GetHomeworksUseCase
from lumen.identity.domain.enums import Role
from lumen.identity.domain.interfaces.security import AccessClaims
from lumen.shared.domain.ids import UserId, WorkspaceId


@pytest.fixture
def homework_repo():
    return AsyncMock()


@pytest.fixture
def workspace_repo():
    return AsyncMock()


@pytest.fixture
def use_case(homework_repo, workspace_repo):
    return GetHomeworksUseCase(homework_repo, workspace_repo)


async def test_get_homeworks_tutor_with_workspace_id(use_case, homework_repo, workspace_repo):
    tutor_id = UserId(uuid4())
    workspace_id = WorkspaceId(uuid4())
    claims = AccessClaims(user_id=tutor_id, role=Role.TUTOR)
    page = PageRequest(limit=10, offset=0)

    workspace_mock = AsyncMock()
    workspace_mock.tutor_id = tutor_id
    workspace_repo.get_by_id.return_value = workspace_mock

    expected_response = PageResponse.of([], page, 0)
    homework_repo.get_all.return_value = expected_response

    response = await use_case(claims, workspace_id, None, page)

    workspace_repo.get_by_id.assert_called_once_with(workspace_id)
    homework_repo.get_all.assert_called_once_with([workspace_id], None, page)
    assert response == expected_response


async def test_get_homeworks_tutor_without_workspace_id(use_case, homework_repo, workspace_repo):
    tutor_id = UserId(uuid4())
    claims = AccessClaims(user_id=tutor_id, role=Role.TUTOR)
    page = PageRequest(limit=10, offset=0)

    workspace_id = WorkspaceId(uuid4())
    workspace_repo.get_workspace_ids_by_tutor.return_value = [workspace_id]

    expected_response = PageResponse.of([], page, 0)
    homework_repo.get_all.return_value = expected_response

    response = await use_case(claims, None, None, page)

    workspace_repo.get_workspace_ids_by_tutor.assert_called_once_with(tutor_id)
    homework_repo.get_all.assert_called_once_with([workspace_id], None, page)
    assert response == expected_response


async def test_get_homeworks_tutor_wrong_owner(use_case, workspace_repo):
    tutor_id = UserId(uuid4())
    workspace_id = WorkspaceId(uuid4())
    claims = AccessClaims(user_id=tutor_id, role=Role.TUTOR)
    page = PageRequest(limit=10, offset=0)

    workspace_mock = AsyncMock()
    workspace_mock.tutor_id = UserId(uuid4())
    workspace_repo.get_by_id.return_value = workspace_mock

    with pytest.raises(AccessDeniedError):
        await use_case(claims, workspace_id, None, page)


async def test_get_homeworks_student(use_case, homework_repo):
    student_id = UserId(uuid4())
    workspace_id = WorkspaceId(uuid4())
    claims = AccessClaims(user_id=student_id, role=Role.STUDENT)
    page = PageRequest(limit=10, offset=0)

    expected_response = PageResponse.of([], page, 0)
    homework_repo.get_all_for_student.return_value = expected_response

    response = await use_case(claims, workspace_id, None, page)

    homework_repo.get_all_for_student.assert_called_once_with(student_id, workspace_id, None, page)
    assert response == expected_response


async def test_get_homeworks_student_no_results(use_case, homework_repo):
    student_id = UserId(uuid4())
    workspace_id = WorkspaceId(uuid4())
    claims = AccessClaims(user_id=student_id, role=Role.STUDENT)
    page = PageRequest(limit=10, offset=0)

    # Repository returns empty if student is not a member
    expected_response = PageResponse.of([], page, 0)
    homework_repo.get_all_for_student.return_value = expected_response

    response = await use_case(claims, workspace_id, None, page)

    homework_repo.get_all_for_student.assert_called_once_with(student_id, workspace_id, None, page)
    assert response == expected_response


async def test_get_homeworks_student_without_workspace(use_case, homework_repo):
    student_id = UserId(uuid4())
    claims = AccessClaims(user_id=student_id, role=Role.STUDENT)
    page = PageRequest(limit=10, offset=0)

    expected_response = PageResponse.of([], page, 0)
    homework_repo.get_all_for_student.return_value = expected_response

    response = await use_case(claims, None, None, page)

    homework_repo.get_all_for_student.assert_called_once_with(student_id, None, None, page)
    assert response == expected_response


async def test_get_homeworks_admin(use_case):
    admin_id = UserId(uuid4())
    claims = AccessClaims(user_id=admin_id, role=Role.ADMIN)
    page = PageRequest(limit=10, offset=0)

    with pytest.raises(AccessDeniedError):
        await use_case(claims, None, None, page)
