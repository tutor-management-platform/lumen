import pytest

from lumen.core.errors import (
    InvalidInputError,
    InvalidStateError,
    ResourceAlreadyExistsError,
    ResourceNotFoundError,
)
from lumen.student.domain.student import TutorStudent
from lumen.workspace.application.members import (
    AddStudentToWorkspaceUseCase,
    GetMembershipHistoryUseCase,
    GetWorkspaceMembersUseCase,
    RemoveStudentFromWorkspaceUseCase,
)
from lumen.workspace.domain.workspace import WorkspaceMembership


class TestAddStudentToWorkspace:
    @pytest.fixture
    def use_case(
        self, uow, workspace_repo, membership_repo, tutor_student_repo, user_repo
    ) -> AddStudentToWorkspaceUseCase:
        return AddStudentToWorkspaceUseCase(
            uow, workspace_repo, membership_repo, tutor_student_repo, user_repo
        )

    async def test_stores_and_commits_the_membership_and_returns_the_student(
        self, use_case, uow, membership_repo, workspace, tutor_id, roster_entry
    ):
        result = await use_case(tutor_id, workspace.id, roster_entry.id)

        assert (result.membership.workspace_id, result.membership.tutor_student_id) == (
            workspace.id,
            roster_entry.id,
        )
        assert (result.student.full_name, result.student.email) == ("John Doe", "john@lumen.io")
        membership_repo.create.assert_awaited_once_with(result.membership)
        uow.commit.assert_awaited_once()

    async def test_rejects_an_unknown_roster_entry(
        self, use_case, membership_repo, tutor_student_repo, workspace, tutor_id, roster_entry
    ):
        tutor_student_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError, match="TutorStudent"):
            await use_case(tutor_id, workspace.id, roster_entry.id)

        membership_repo.create.assert_not_awaited()

    async def test_rejects_another_tutors_roster_entry(
        self,
        use_case,
        membership_repo,
        tutor_student_repo,
        workspace,
        tutor_id,
        other_tutor_id,
        student_id,
    ):
        foreign_entry = TutorStudent(tutor_id=other_tutor_id, student_id=student_id)
        tutor_student_repo.get_by_id.return_value = foreign_entry

        with pytest.raises(ResourceNotFoundError, match="TutorStudent"):
            await use_case(tutor_id, workspace.id, foreign_entry.id)

        membership_repo.create.assert_not_awaited()

    async def test_rejects_an_archived_roster_entry(
        self, use_case, membership_repo, workspace, tutor_id, roster_entry
    ):
        roster_entry.archive()

        with pytest.raises(InvalidInputError, match="archived"):
            await use_case(tutor_id, workspace.id, roster_entry.id)

        membership_repo.create.assert_not_awaited()

    async def test_rejects_a_student_already_in_the_workspace(
        self, use_case, membership_repo, membership, workspace, tutor_id, roster_entry
    ):
        membership_repo.get_active.return_value = membership

        with pytest.raises(ResourceAlreadyExistsError):
            await use_case(tutor_id, workspace.id, roster_entry.id)

        membership_repo.create.assert_not_awaited()

    @pytest.mark.parametrize("owner", ["missing", "foreign"])
    async def test_hides_a_workspace_that_is_missing_or_foreign(
        self,
        use_case,
        workspace_repo,
        membership_repo,
        workspace,
        other_tutor_id,
        roster_entry,
        owner,
    ):
        if owner == "missing":
            workspace_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(other_tutor_id, workspace.id, roster_entry.id)

        membership_repo.create.assert_not_awaited()

    async def test_rejects_a_student_whose_account_is_gone(
        self, use_case, user_repo, workspace, tutor_id, roster_entry
    ):
        user_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError, match="User"):
            await use_case(tutor_id, workspace.id, roster_entry.id)


class TestRemoveStudentFromWorkspace:
    @pytest.fixture
    def use_case(
        self, uow, workspace_repo, membership_repo, submission_repo
    ) -> RemoveStudentFromWorkspaceUseCase:
        return RemoveStudentFromWorkspaceUseCase(
            uow, workspace_repo, membership_repo, submission_repo
        )

    async def test_keeps_the_membership_as_removed(
        self, use_case, uow, membership_repo, membership, workspace, tutor_id, roster_entry
    ):
        membership_repo.get_active.return_value = membership

        await use_case(tutor_id, workspace.id, roster_entry.id)

        membership_repo.get_active.assert_awaited_once_with(workspace.id, roster_entry.id)
        assert membership.removed_at is not None
        membership_repo.update.assert_awaited_once_with(membership)
        uow.commit.assert_awaited_once()

    async def test_rejects_a_student_without_an_active_membership(
        self, use_case, membership_repo, workspace, tutor_id, roster_entry
    ):
        with pytest.raises(ResourceNotFoundError, match="WorkspaceMembership"):
            await use_case(tutor_id, workspace.id, roster_entry.id)

        membership_repo.update.assert_not_awaited()

    @pytest.mark.parametrize("owner", ["missing", "foreign"])
    async def test_hides_a_workspace_that_is_missing_or_foreign(
        self,
        use_case,
        workspace_repo,
        membership_repo,
        workspace,
        other_tutor_id,
        roster_entry,
        owner,
    ):
        if owner == "missing":
            workspace_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(other_tutor_id, workspace.id, roster_entry.id)

        membership_repo.update.assert_not_awaited()

    async def test_keeps_a_student_who_has_submitted_work(
        self, use_case, uow, submission_repo, membership_repo, workspace, tutor_id, roster_entry
    ):
        submission_repo.has_work.return_value = True

        with pytest.raises(InvalidStateError):
            await use_case(tutor_id, workspace.id, roster_entry.id)

        submission_repo.has_work.assert_awaited_once_with(workspace.id, roster_entry.id)
        membership_repo.update.assert_not_awaited()
        uow.commit.assert_not_awaited()


class TestGetWorkspaceMembers:
    @pytest.fixture
    def use_case(
        self, workspace_repo, membership_repo, tutor_student_repo, user_repo
    ) -> GetWorkspaceMembersUseCase:
        return GetWorkspaceMembersUseCase(
            workspace_repo, membership_repo, tutor_student_repo, user_repo
        )

    async def test_pairs_each_membership_with_its_student(
        self, use_case, membership_repo, membership, workspace, tutor_id
    ):
        membership_repo.list_active.return_value = [membership]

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

    @pytest.mark.parametrize(
        "gone", ["tutor_student_repo", "user_repo"], ids=["roster-entry", "user"]
    )
    async def test_drops_a_membership_whose_student_is_gone(
        self, request, use_case, membership_repo, membership, workspace, tutor_id, gone
    ):
        membership_repo.list_active.return_value = [membership]
        request.getfixturevalue(gone).get_by_ids.return_value = []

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
        membership_repo.list_active.return_value = [membership, other]
        tutor_student_repo.get_by_ids.return_value = [roster_entry, other_roster_entry]

        await use_case(tutor_id, workspace.id)

        tutor_student_repo.get_by_ids.assert_awaited_once_with(
            [roster_entry.id, other_roster_entry.id]
        )
        user_repo.get_by_ids.assert_awaited_once_with(
            [roster_entry.student_id, other_roster_entry.student_id]
        )

    @pytest.mark.parametrize("owner", ["missing", "foreign"])
    async def test_hides_a_workspace_that_is_missing_or_foreign(
        self, use_case, workspace_repo, workspace, other_tutor_id, owner
    ):
        if owner == "missing":
            workspace_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(other_tutor_id, workspace.id)


class TestGetMembershipHistory:
    @pytest.fixture
    def use_case(self, membership_repo) -> GetMembershipHistoryUseCase:
        return GetMembershipHistoryUseCase(membership_repo)

    async def test_returns_every_membership_of_the_tutor(
        self, use_case, membership_repo, workspace, roster_entry, tutor_id
    ):
        removed = WorkspaceMembership(workspace_id=workspace.id, tutor_student_id=roster_entry.id)
        removed.remove()
        membership_repo.list_by_tutor.return_value = [removed]

        assert await use_case(tutor_id) == [removed]
        membership_repo.list_by_tutor.assert_awaited_once_with(tutor_id)
