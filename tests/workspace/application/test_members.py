from datetime import timedelta

import pytest

from lumen.shared.domain.mixins import utcnow
from lumen.shared.errors import (
    InvalidInputError,
    InvalidStateError,
    ResourceAlreadyExistsError,
    ResourceNotFoundError,
)
from lumen.workspace.application.members import (
    AddStudentToWorkspaceUseCase,
    GetMembershipHistoryUseCase,
    GetStudentMembershipHistoryUseCase,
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

    # GIVEN a class and a student of the tutor
    # WHEN the tutor adds the student to the class
    # THEN the membership is stored and returned with the name and the address of the student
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

    # GIVEN a student who does not exist or belongs to another tutor
    # WHEN the student is added to a class
    # THEN the student is not found, and nothing is stored
    async def test_hides_a_roster_entry_that_is_missing_or_foreign(
        self, use_case, uow, membership_repo, tutor_student_repo, workspace, tutor_id, roster_entry
    ):
        tutor_student_repo.get_for_tutor.side_effect = ResourceNotFoundError(
            "TutorStudent", roster_entry.id
        )

        with pytest.raises(ResourceNotFoundError, match="TutorStudent"):
            await use_case(tutor_id, workspace.id, roster_entry.id)

        tutor_student_repo.get_for_tutor.assert_awaited_once_with(tutor_id, roster_entry.id)
        membership_repo.create.assert_not_awaited()
        uow.commit.assert_not_awaited()

    # GIVEN an archived student
    # WHEN the tutor adds the student to a class
    # THEN the request is refused, and nothing is stored
    async def test_rejects_an_archived_roster_entry(
        self, use_case, membership_repo, workspace, tutor_id, roster_entry
    ):
        roster_entry.archive()

        with pytest.raises(InvalidInputError, match="archived"):
            await use_case(tutor_id, workspace.id, roster_entry.id)

        membership_repo.create.assert_not_awaited()

    # GIVEN a student who is already in the class
    # WHEN the tutor adds the student again
    # THEN the request is refused, and nothing is stored
    async def test_rejects_a_student_already_in_the_workspace(
        self, use_case, membership_repo, membership, workspace, tutor_id, roster_entry
    ):
        membership_repo.get_active.return_value = membership

        with pytest.raises(ResourceAlreadyExistsError):
            await use_case(tutor_id, workspace.id, roster_entry.id)

        membership_repo.create.assert_not_awaited()

    # GIVEN a class that does not exist or belongs to another tutor
    # WHEN a student is added to it
    # THEN the class is not found, and nothing is stored
    @pytest.mark.usefixtures("foreign_workspace")
    async def test_hides_a_workspace_that_is_missing_or_foreign(
        self,
        use_case,
        uow,
        workspace_repo,
        tutor_student_repo,
        membership_repo,
        workspace,
        tutor_id,
        roster_entry,
    ):
        with pytest.raises(ResourceNotFoundError, match="Workspace"):
            await use_case(tutor_id, workspace.id, roster_entry.id)

        workspace_repo.get_for_tutor.assert_awaited_once_with(tutor_id, workspace.id)
        tutor_student_repo.get_for_tutor.assert_not_awaited()
        membership_repo.create.assert_not_awaited()
        uow.commit.assert_not_awaited()

    # GIVEN a student whose account no longer exists
    # WHEN the tutor adds the student to a class
    # THEN the user is not found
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

    # GIVEN a student in a class
    # WHEN the tutor removes the student
    # THEN the membership is stored with the time of the removal and is not deleted
    async def test_keeps_the_membership_as_removed(
        self, use_case, uow, membership_repo, membership, workspace, tutor_id, roster_entry
    ):
        membership_repo.get_active.return_value = membership

        await use_case(tutor_id, workspace.id, roster_entry.id)

        membership_repo.get_active.assert_awaited_once_with(workspace.id, roster_entry.id)
        assert membership.removed_at is not None
        membership_repo.update.assert_awaited_once_with(membership)
        uow.commit.assert_awaited_once()

    # GIVEN a student who is not in the class
    # WHEN the tutor removes the student
    # THEN the membership is not found, and nothing is stored
    async def test_rejects_a_student_without_an_active_membership(
        self, use_case, membership_repo, workspace, tutor_id, roster_entry
    ):
        with pytest.raises(ResourceNotFoundError, match="WorkspaceMembership"):
            await use_case(tutor_id, workspace.id, roster_entry.id)

        membership_repo.update.assert_not_awaited()

    # GIVEN a class that does not exist or belongs to another tutor
    # WHEN a student is removed from it
    # THEN the class is not found, and nothing is stored
    @pytest.mark.usefixtures("foreign_workspace")
    async def test_hides_a_workspace_that_is_missing_or_foreign(
        self,
        use_case,
        uow,
        workspace_repo,
        submission_repo,
        membership_repo,
        workspace,
        tutor_id,
        roster_entry,
    ):
        with pytest.raises(ResourceNotFoundError, match="Workspace"):
            await use_case(tutor_id, workspace.id, roster_entry.id)

        workspace_repo.get_for_tutor.assert_awaited_once_with(tutor_id, workspace.id)
        submission_repo.has_work.assert_not_awaited()
        membership_repo.update.assert_not_awaited()
        uow.commit.assert_not_awaited()

    # GIVEN a student who has work in this class
    # WHEN the tutor removes the student
    # THEN the request is refused, and nothing is stored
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

    # GIVEN a class with one student
    # WHEN the tutor opens the members
    # THEN the membership is returned with its student
    async def test_pairs_each_membership_with_its_student(
        self, use_case, membership_repo, membership, workspace, tutor_id
    ):
        membership_repo.list_active.return_value = [membership]

        members = await use_case(tutor_id, workspace.id)

        assert len(members) == 1
        assert members[0].membership == membership
        assert members[0].student.full_name == "John Doe"

    # GIVEN a student who left the class and came back, and one who joined later
    # WHEN the members at a moment before the first student left are requested
    # THEN only the first student is returned, once and with the membership of that time
    async def test_returns_the_members_of_a_given_moment(
        self,
        use_case,
        membership_repo,
        workspace,
        tutor_id,
        roster_entry,
        other_roster_entry,
    ):
        moment = utcnow() - timedelta(days=10)
        left, again, later = (
            WorkspaceMembership(
                workspace_id=workspace.id,
                tutor_student_id=entry.id,
                added_at=moment + timedelta(days=added),
                removed_at=removed and moment + timedelta(days=removed),
            )
            for entry, added, removed in (
                (roster_entry, -5, 1),
                (roster_entry, 3, None),
                (other_roster_entry, 2, None),
            )
        )
        membership_repo.list_by_workspace.return_value = [left, later, again]

        members = await use_case(tutor_id, workspace.id, moment)

        assert [member.membership for member in members] == [left]
        membership_repo.list_by_workspace.assert_awaited_once_with(workspace.id)

    # GIVEN a class without students
    # WHEN the tutor opens the members
    # THEN the list is empty, and no student is looked up
    async def test_skips_the_lookups_when_empty(
        self, use_case, tutor_student_repo, user_repo, workspace, tutor_id
    ):
        members = await use_case(tutor_id, workspace.id)

        assert members == []
        tutor_student_repo.get_by_ids.assert_not_awaited()
        user_repo.get_by_ids.assert_not_awaited()

    # GIVEN a membership whose student or account no longer exists
    # WHEN the tutor opens the members
    # THEN the membership is left out
    @pytest.mark.parametrize(
        "gone", ["tutor_student_repo", "user_repo"], ids=["roster-entry", "user"]
    )
    async def test_drops_a_membership_whose_student_is_gone(
        self, request, use_case, membership_repo, membership, workspace, tutor_id, gone
    ):
        membership_repo.list_active.return_value = [membership]
        request.getfixturevalue(gone).get_by_ids.return_value = []

        assert await use_case(tutor_id, workspace.id) == []

    # GIVEN a class with two students
    # WHEN the tutor opens the members
    # THEN both students are looked up with one call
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

    # GIVEN a class that does not exist or belongs to another tutor
    # WHEN its members are opened
    # THEN the class is not found, and no member is read
    @pytest.mark.usefixtures("foreign_workspace")
    async def test_hides_a_workspace_that_is_missing_or_foreign(
        self, use_case, workspace_repo, membership_repo, workspace, tutor_id
    ):
        with pytest.raises(ResourceNotFoundError, match="Workspace"):
            await use_case(tutor_id, workspace.id)

        workspace_repo.get_for_tutor.assert_awaited_once_with(tutor_id, workspace.id)
        membership_repo.list_active.assert_not_awaited()


class TestGetMembershipHistory:
    @pytest.fixture
    def use_case(self, membership_repo) -> GetMembershipHistoryUseCase:
        return GetMembershipHistoryUseCase(membership_repo)

    # GIVEN a tutor with a student who was removed from a class
    # WHEN the history of memberships is requested
    # THEN the removed membership is in it
    async def test_returns_every_membership_of_the_tutor(
        self, use_case, membership_repo, workspace, roster_entry, tutor_id
    ):
        removed = WorkspaceMembership(workspace_id=workspace.id, tutor_student_id=roster_entry.id)
        removed.remove()
        membership_repo.list_for_tutor.return_value = [removed]

        assert await use_case(tutor_id) == [removed]
        membership_repo.list_for_tutor.assert_awaited_once_with(tutor_id)


class TestGetStudentMembershipHistory:
    @pytest.fixture
    def use_case(
        self, membership_repo, get_tutor_student_ids
    ) -> GetStudentMembershipHistoryUseCase:
        return GetStudentMembershipHistoryUseCase(membership_repo, get_tutor_student_ids)

    # GIVEN a student who was removed from a class of one of the tutors
    # WHEN the history of memberships of the student is requested
    # THEN it is read for every roster entry of the student, and the removed membership is in it
    async def test_returns_every_membership_of_the_student(
        self, use_case, membership_repo, workspace, roster_entry, student_id
    ):
        removed = WorkspaceMembership(workspace_id=workspace.id, tutor_student_id=roster_entry.id)
        removed.remove()
        membership_repo.list_for_tutor_students.return_value = [removed]

        assert await use_case(student_id) == [removed]
        membership_repo.list_for_tutor_students.assert_awaited_once_with([roster_entry.id])
