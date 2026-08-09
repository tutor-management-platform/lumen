import pytest

from lumen.core.errors import AccessDeniedError, ResourceNotFoundError
from lumen.workspace.application.usecases import RemoveStudentFromWorkspaceUseCase


@pytest.fixture
def use_case(uow, workspace_repo, membership_repo) -> RemoveStudentFromWorkspaceUseCase:
    return RemoveStudentFromWorkspaceUseCase(uow, workspace_repo, membership_repo)


class TestRemoveStudentFromWorkspace:
    async def test_removes_the_membership(
        self, use_case, membership_repo, workspace, tutor_id, student_id
    ):
        await use_case.execute(tutor_id, workspace.id, student_id)

        membership_repo.delete.assert_awaited_once_with(workspace.id, student_id)

    async def test_stays_quiet_for_a_student_who_was_never_a_member(
        self, use_case, workspace, tutor_id, student_id
    ):
        await use_case.execute(tutor_id, workspace.id, student_id)

    async def test_rejects_an_unknown_workspace(
        self, use_case, workspace_repo, membership_repo, workspace, tutor_id, student_id
    ):
        workspace_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case.execute(tutor_id, workspace.id, student_id)

        membership_repo.delete.assert_not_awaited()

    async def test_rejects_another_tutors_workspace(
        self, use_case, membership_repo, workspace, other_tutor_id, student_id
    ):
        with pytest.raises(AccessDeniedError):
            await use_case.execute(other_tutor_id, workspace.id, student_id)

        membership_repo.delete.assert_not_awaited()
