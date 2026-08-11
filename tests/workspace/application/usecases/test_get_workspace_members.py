import pytest

from lumen.core.errors import ResourceNotFoundError
from lumen.workspace.application.usecases import GetWorkspaceMembersUseCase
from lumen.workspace.domain.entities import WorkspaceMembership


@pytest.fixture
def use_case(
    workspace_repo, membership_repo, tutor_student_repo, user_repo
) -> GetWorkspaceMembersUseCase:
    return GetWorkspaceMembersUseCase(
        workspace_repo, membership_repo, tutor_student_repo, user_repo
    )


class TestGetWorkspaceMembers:
    async def test_pairs_each_membership_with_its_student(
        self, use_case, membership_repo, membership, workspace, tutor_id
    ):
        membership_repo.list_by_workspace.return_value = [membership]

        members = await use_case(tutor_id, workspace.id)

        assert len(members) == 1
        assert members[0].membership == membership
        assert members[0].student.full_name == "John Doe"

    async def test_skips_the_lookups_when_empty(
        self, use_case, tutor_student_repo, user_repo, workspace, tutor_id
    ):
        members = await use_case(tutor_id, workspace.id)

        assert members == []
        tutor_student_repo.get_by_ids.assert_not_awaited()
        user_repo.get_by_ids.assert_not_awaited()

    async def test_drops_a_membership_whose_roster_entry_is_gone(
        self, use_case, membership_repo, tutor_student_repo, membership, workspace, tutor_id
    ):
        membership_repo.list_by_workspace.return_value = [membership]
        tutor_student_repo.get_by_ids.return_value = []

        assert await use_case(tutor_id, workspace.id) == []

    async def test_drops_a_membership_whose_user_is_gone(
        self, use_case, membership_repo, user_repo, membership, workspace, tutor_id
    ):
        membership_repo.list_by_workspace.return_value = [membership]
        user_repo.get_by_ids.return_value = []

        assert await use_case(tutor_id, workspace.id) == []

    async def test_looks_the_students_up_in_one_call(
        self,
        use_case,
        membership_repo,
        tutor_student_repo,
        user_repo,
        membership,
        workspace,
        tutor_id,
        roster_entry,
        other_roster_entry,
    ):
        other = WorkspaceMembership(
            workspace_id=workspace.id, tutor_student_id=other_roster_entry.id
        )
        membership_repo.list_by_workspace.return_value = [membership, other]
        tutor_student_repo.get_by_ids.return_value = [roster_entry, other_roster_entry]

        await use_case(tutor_id, workspace.id)

        tutor_student_repo.get_by_ids.assert_awaited_once_with(
            [roster_entry.id, other_roster_entry.id]
        )
        user_repo.get_by_ids.assert_awaited_once_with(
            [roster_entry.student_id, other_roster_entry.student_id]
        )

    async def test_rejects_an_unknown_workspace(
        self, use_case, workspace_repo, workspace, tutor_id
    ):
        workspace_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, workspace.id)

    async def test_rejects_another_tutors_workspace(self, use_case, workspace, other_tutor_id):
        with pytest.raises(ResourceNotFoundError):
            await use_case(other_tutor_id, workspace.id)
