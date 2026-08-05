import pytest

from lumen.core.errors import AccessDeniedError, ResourceNotFoundError
from lumen.workspace.application.usecases import GetWorkspaceMembersUseCase
from lumen.workspace.domain.entities import WorkspaceMembership


@pytest.fixture
def use_case(workspace_repo, membership_repo, identity_query_service) -> GetWorkspaceMembersUseCase:
    return GetWorkspaceMembersUseCase(workspace_repo, membership_repo, identity_query_service)


class TestGetWorkspaceMembers:
    async def test_pairs_each_membership_with_its_student(
        self, use_case, membership_repo, membership, workspace, tutor_id
    ):
        membership_repo.list_by_workspace.return_value = [membership]

        members = await use_case.execute(tutor_id, workspace.id)

        assert len(members) == 1
        assert members[0].membership == membership
        assert members[0].student.full_name == "John Doe"

    async def test_skips_the_identity_lookup_when_empty(
        self, use_case, identity_query_service, workspace, tutor_id
    ):
        members = await use_case.execute(tutor_id, workspace.id)

        assert members == []
        identity_query_service.get_by_ids.assert_not_awaited()

    async def test_drops_a_membership_whose_user_is_gone(
        self, use_case, membership_repo, identity_query_service, membership, workspace, tutor_id
    ):
        membership_repo.list_by_workspace.return_value = [membership]
        identity_query_service.get_by_ids.return_value = []

        assert await use_case.execute(tutor_id, workspace.id) == []

    async def test_looks_the_students_up_in_one_call(
        self,
        use_case,
        membership_repo,
        identity_query_service,
        membership,
        workspace,
        tutor_id,
        other_student_id,
    ):
        other = WorkspaceMembership(workspace_id=workspace.id, student_id=other_student_id)
        membership_repo.list_by_workspace.return_value = [membership, other]

        await use_case.execute(tutor_id, workspace.id)

        identity_query_service.get_by_ids.assert_awaited_once_with(
            [membership.student_id, other_student_id]
        )

    async def test_rejects_an_unknown_workspace(
        self, use_case, workspace_repo, workspace, tutor_id
    ):
        workspace_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case.execute(tutor_id, workspace.id)

    async def test_rejects_another_tutors_workspace(self, use_case, workspace, other_tutor_id):
        with pytest.raises(AccessDeniedError):
            await use_case.execute(other_tutor_id, workspace.id)
