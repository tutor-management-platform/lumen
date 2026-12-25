import pytest

from lumen.workspace.application.members import GetMembershipHistoryUseCase
from lumen.workspace.domain.workspace import WorkspaceMembership


@pytest.fixture
def use_case(membership_repo) -> GetMembershipHistoryUseCase:
    return GetMembershipHistoryUseCase(membership_repo)


class TestGetMembershipHistory:
    async def test_returns_every_membership_of_the_tutor(
        self, use_case, membership_repo, workspace, roster_entry, tutor_id
    ):
        removed = WorkspaceMembership(workspace_id=workspace.id, tutor_student_id=roster_entry.id)
        removed.remove()
        membership_repo.list_by_tutor.return_value = [removed]

        assert await use_case(tutor_id) == [removed]
        membership_repo.list_by_tutor.assert_awaited_once_with(tutor_id)
