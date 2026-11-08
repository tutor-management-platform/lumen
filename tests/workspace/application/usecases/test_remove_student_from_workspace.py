import pytest

from lumen.core.errors import ResourceNotFoundError
from lumen.workspace.application.usecases import RemoveStudentFromWorkspaceUseCase


@pytest.fixture
def use_case(uow, workspace_repo, membership_repo) -> RemoveStudentFromWorkspaceUseCase:
    return RemoveStudentFromWorkspaceUseCase(uow, workspace_repo, membership_repo)


class TestRemoveStudentFromWorkspace:
    async def test_keeps_the_membership_as_removed(
        self, use_case, membership_repo, membership, workspace, tutor_id, roster_entry
    ):
        membership_repo.get_active.return_value = membership

        await use_case(tutor_id, workspace.id, roster_entry.id)

        membership_repo.get_active.assert_awaited_once_with(workspace.id, roster_entry.id)
        assert membership.removed_at is not None
        membership_repo.update.assert_awaited_once_with(membership)

    async def test_rejects_a_student_without_an_active_membership(
        self, use_case, membership_repo, workspace, tutor_id, roster_entry
    ):
        with pytest.raises(ResourceNotFoundError, match="WorkspaceMembership"):
            await use_case(tutor_id, workspace.id, roster_entry.id)

        membership_repo.update.assert_not_awaited()

    async def test_rejects_an_unknown_workspace(
        self, use_case, workspace_repo, membership_repo, workspace, tutor_id, roster_entry
    ):
        workspace_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, workspace.id, roster_entry.id)

        membership_repo.update.assert_not_awaited()

    async def test_rejects_another_tutors_workspace(
        self, use_case, membership_repo, workspace, other_tutor_id, roster_entry
    ):
        with pytest.raises(ResourceNotFoundError):
            await use_case(other_tutor_id, workspace.id, roster_entry.id)

        membership_repo.update.assert_not_awaited()
