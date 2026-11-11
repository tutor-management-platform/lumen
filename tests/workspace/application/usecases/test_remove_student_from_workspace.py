import pytest

from lumen.core.errors import InvalidStateError, ResourceNotFoundError
from lumen.workspace.application.usecases import RemoveStudentFromWorkspaceUseCase


@pytest.fixture
def use_case(
    uow, workspace_repo, membership_repo, submission_repo
) -> RemoveStudentFromWorkspaceUseCase:
    return RemoveStudentFromWorkspaceUseCase(uow, workspace_repo, membership_repo, submission_repo)


class TestRemoveStudentFromWorkspace:
    async def test_removes_the_membership(
        self, use_case, membership_repo, workspace, tutor_id, roster_entry
    ):
        await use_case(tutor_id, workspace.id, roster_entry.id)

        membership_repo.delete.assert_awaited_once_with(workspace.id, roster_entry.id)

    async def test_stays_quiet_for_a_student_who_was_never_a_member(
        self, use_case, workspace, tutor_id, roster_entry
    ):
        await use_case(tutor_id, workspace.id, roster_entry.id)

    async def test_rejects_an_unknown_workspace(
        self, use_case, workspace_repo, membership_repo, workspace, tutor_id, roster_entry
    ):
        workspace_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, workspace.id, roster_entry.id)

        membership_repo.delete.assert_not_awaited()

    async def test_rejects_another_tutors_workspace(
        self, use_case, membership_repo, workspace, other_tutor_id, roster_entry
    ):
        with pytest.raises(ResourceNotFoundError):
            await use_case(other_tutor_id, workspace.id, roster_entry.id)

        membership_repo.delete.assert_not_awaited()

    async def test_keeps_a_student_who_has_submitted_work(
        self, use_case, uow, submission_repo, membership_repo, workspace, tutor_id, roster_entry
    ):
        submission_repo.has_work.return_value = True

        with pytest.raises(InvalidStateError):
            await use_case(tutor_id, workspace.id, roster_entry.id)

        submission_repo.has_work.assert_awaited_once_with(workspace.id, roster_entry.id)
        membership_repo.delete.assert_not_awaited()
        uow.commit.assert_not_awaited()
