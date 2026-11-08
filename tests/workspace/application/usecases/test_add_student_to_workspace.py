import pytest

from lumen.core.errors import (
    InvalidInputError,
    ResourceAlreadyExistsError,
    ResourceNotFoundError,
)
from lumen.student.domain.entities import TutorStudent
from lumen.workspace.application.usecases import AddStudentToWorkspaceUseCase


@pytest.fixture
def use_case(
    uow, workspace_repo, membership_repo, tutor_student_repo, user_repo
) -> AddStudentToWorkspaceUseCase:
    return AddStudentToWorkspaceUseCase(
        uow, workspace_repo, membership_repo, tutor_student_repo, user_repo
    )


class TestAddStudentToWorkspace:
    async def test_stores_the_membership(
        self, use_case, membership_repo, workspace, tutor_id, roster_entry
    ):
        result = await use_case(tutor_id, workspace.id, roster_entry.id)

        assert result.membership.workspace_id == workspace.id
        assert result.membership.tutor_student_id == roster_entry.id
        membership_repo.create.assert_awaited_once_with(result.membership)

    async def test_returns_the_student_alongside_the_membership(
        self, use_case, workspace, tutor_id, roster_entry
    ):
        result = await use_case(tutor_id, workspace.id, roster_entry.id)

        assert result.student.full_name == "John Doe"
        assert result.student.email == "john@lumen.io"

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

    async def test_rejects_an_unknown_workspace(
        self, use_case, workspace_repo, membership_repo, workspace, tutor_id, roster_entry
    ):
        workspace_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, workspace.id, roster_entry.id)

        membership_repo.create.assert_not_awaited()

    async def test_rejects_another_tutors_workspace(
        self, use_case, membership_repo, workspace, other_tutor_id, roster_entry
    ):
        with pytest.raises(ResourceNotFoundError):
            await use_case(other_tutor_id, workspace.id, roster_entry.id)

        membership_repo.create.assert_not_awaited()

    async def test_rejects_a_student_whose_account_is_gone(
        self, use_case, user_repo, workspace, tutor_id, roster_entry
    ):
        user_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError, match="User"):
            await use_case(tutor_id, workspace.id, roster_entry.id)
