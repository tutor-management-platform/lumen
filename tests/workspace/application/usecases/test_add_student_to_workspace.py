import pytest

from lumen.core.errors import (
    AccessDeniedError,
    InvalidInputError,
    ResourceAlreadyExistsError,
    ResourceNotFoundError,
)
from lumen.workspace.application.usecases import AddStudentToWorkspaceUseCase


@pytest.fixture
def use_case(
    workspace_repo, membership_repo, roster_query_service, identity_query_service
) -> AddStudentToWorkspaceUseCase:
    return AddStudentToWorkspaceUseCase(
        workspace_repo, membership_repo, roster_query_service, identity_query_service
    )


class TestAddStudentToWorkspace:
    async def test_stores_the_membership(
        self, use_case, membership_repo, workspace, tutor_id, student_id
    ):
        result = await use_case.execute(tutor_id, workspace.id, student_id)

        assert result.membership.workspace_id == workspace.id
        assert result.membership.student_id == student_id
        membership_repo.save.assert_awaited_once_with(result.membership)

    async def test_returns_the_student_alongside_the_membership(
        self, use_case, workspace, tutor_id, student_id
    ):
        result = await use_case.execute(tutor_id, workspace.id, student_id)

        assert result.student.full_name == "John Doe"
        assert result.student.email == "john@lumen.io"

    async def test_rejects_a_student_outside_the_roster(
        self, use_case, membership_repo, roster_query_service, workspace, tutor_id, student_id
    ):
        roster_query_service.exists_in_roster.return_value = False

        with pytest.raises(InvalidInputError, match="roster"):
            await use_case.execute(tutor_id, workspace.id, student_id)

        membership_repo.save.assert_not_awaited()

    async def test_checks_the_roster_against_the_calling_tutor(
        self, use_case, roster_query_service, workspace, tutor_id, student_id
    ):
        await use_case.execute(tutor_id, workspace.id, student_id)

        roster_query_service.exists_in_roster.assert_awaited_once_with(tutor_id, student_id)

    async def test_rejects_a_student_already_in_the_workspace(
        self, use_case, membership_repo, workspace, tutor_id, student_id
    ):
        membership_repo.exists.return_value = True

        with pytest.raises(ResourceAlreadyExistsError):
            await use_case.execute(tutor_id, workspace.id, student_id)

        membership_repo.save.assert_not_awaited()

    async def test_rejects_an_unknown_workspace(
        self, use_case, workspace_repo, membership_repo, workspace, tutor_id, student_id
    ):
        workspace_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case.execute(tutor_id, workspace.id, student_id)

        membership_repo.save.assert_not_awaited()

    async def test_rejects_another_tutors_workspace(
        self, use_case, membership_repo, workspace, other_tutor_id, student_id
    ):
        with pytest.raises(AccessDeniedError):
            await use_case.execute(other_tutor_id, workspace.id, student_id)

        membership_repo.save.assert_not_awaited()

    async def test_rejects_a_student_whose_account_is_gone(
        self, use_case, identity_query_service, workspace, tutor_id, student_id
    ):
        identity_query_service.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError, match="User"):
            await use_case.execute(tutor_id, workspace.id, student_id)
