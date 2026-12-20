from uuid import uuid4

import pytest

from lumen.core.errors import ResourceNotFoundError
from lumen.core.schemas.pagination import PageRequest, PageResponse
from lumen.identity.domain.enums import Role
from lumen.identity.domain.interfaces.security import AccessClaims
from lumen.shared.domain.ids import WorkspaceId
from lumen.workspace.application.usecases.get_homeworks import GetHomeworksUseCase

PAGE = PageRequest(page=1, size=5)


@pytest.fixture
def use_case(homework_repo, workspace_repo) -> GetHomeworksUseCase:
    return GetHomeworksUseCase(homework_repo, workspace_repo)


@pytest.fixture
def page_of_homework(homework_repo, homework) -> PageResponse:
    page = PageResponse.of([homework], PAGE, 6)
    homework_repo.get_all.return_value = page
    return page


@pytest.fixture
def student_claims(student_id) -> AccessClaims:
    return AccessClaims(user_id=student_id, role=Role.STUDENT)


class TestTutor:
    async def test_lists_one_owned_workspace(
        self, use_case, homework_repo, page_of_homework, workspace, tutor_claims
    ):
        result = await use_case(tutor_claims, workspace.id, None, PAGE)

        assert result == page_of_homework
        homework_repo.get_all.assert_awaited_once_with([workspace.id], None, PAGE)

    async def test_lists_every_owned_workspace(
        self, use_case, homework_repo, workspace_repo, page_of_homework, tutor_claims
    ):
        owned = [WorkspaceId(uuid4()), WorkspaceId(uuid4())]
        workspace_repo.get_workspace_ids_by_tutor.return_value = owned

        result = await use_case(tutor_claims, None, None, PAGE)

        assert result == page_of_homework
        homework_repo.get_all.assert_awaited_once_with(owned, None, PAGE)

    async def test_answers_an_empty_page_without_workspaces(
        self, use_case, homework_repo, workspace_repo, tutor_claims
    ):
        workspace_repo.get_workspace_ids_by_tutor.return_value = []

        assert await use_case(tutor_claims, None, None, PAGE) == PageResponse.of([], PAGE, 0)
        homework_repo.get_all.assert_not_awaited()

    @pytest.mark.parametrize("owner", ["missing", "foreign"])
    async def test_hides_a_workspace_the_tutor_does_not_own(
        self,
        use_case,
        homework_repo,
        workspace_repo,
        workspace,
        other_tutor_id,
        tutor_claims,
        owner,
    ):
        if owner == "missing":
            workspace_repo.get_by_id.return_value = None
        claims = (
            tutor_claims
            if owner == "missing"
            else AccessClaims(user_id=other_tutor_id, role=Role.TUTOR)
        )

        with pytest.raises(ResourceNotFoundError):
            await use_case(claims, workspace.id, None, PAGE)

        homework_repo.get_all.assert_not_awaited()


class TestStudent:
    async def test_lists_the_workspaces_of_the_student(
        self, use_case, homework_repo, workspace_repo, page_of_homework, student_claims
    ):
        member_of = [WorkspaceId(uuid4()), WorkspaceId(uuid4())]
        workspace_repo.get_workspace_ids_by_student.return_value = member_of

        result = await use_case(student_claims, None, None, PAGE)

        assert result == page_of_homework
        homework_repo.get_all.assert_awaited_once_with(member_of, None, PAGE)

    async def test_narrows_to_one_workspace_of_the_student(
        self, use_case, homework_repo, workspace_repo, page_of_homework, student_claims
    ):
        chosen, other = WorkspaceId(uuid4()), WorkspaceId(uuid4())
        workspace_repo.get_workspace_ids_by_student.return_value = [other, chosen]

        await use_case(student_claims, chosen, None, PAGE)

        homework_repo.get_all.assert_awaited_once_with([chosen], None, PAGE)

    async def test_answers_an_empty_page_for_a_workspace_without_the_student(
        self, use_case, homework_repo, workspace_repo, student_claims
    ):
        workspace_repo.get_workspace_ids_by_student.return_value = [WorkspaceId(uuid4())]

        result = await use_case(student_claims, WorkspaceId(uuid4()), None, PAGE)

        assert result == PageResponse.of([], PAGE, 0)
        homework_repo.get_all.assert_not_awaited()
