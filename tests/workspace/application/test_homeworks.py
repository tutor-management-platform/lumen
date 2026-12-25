from datetime import UTC, datetime
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from pydantic import ValidationError

from lumen.core.errors import ResourceNotFoundError, StorageUnavailableError
from lumen.core.schemas.pagination import PageResponse
from lumen.identity.application.ports import AccessClaims
from lumen.identity.domain.user import Role
from lumen.shared.domain.ids import UserId, WorkspaceId
from lumen.shared.pagination import PageRequest
from lumen.workspace.application.homeworks import (
    CreateHomeworkCommand,
    CreateHomeworkUseCase,
    DeleteHomeworkUseCase,
    GetHomeworksUseCase,
    GetOwnedHomeworkUseCase,
    GetReadableHomeworkUseCase,
    GetStudentHomeworkUseCase,
    UpdateHomeworkCommand,
    UpdateHomeworkUseCase,
)
from lumen.workspace.domain.homework import HomeworkStatus

PAGE = PageRequest(page=0, size=10)
WORKSPACE_ID = WorkspaceId(uuid4())
OTHER_WORKSPACE_ID = WorkspaceId(uuid4())


def create(title: str) -> CreateHomeworkCommand:
    return CreateHomeworkCommand(
        workspace_id=WorkspaceId(uuid4()), title=title, description="Write it"
    )


@pytest.mark.parametrize("title", ["", "   ", "x" * 256], ids=["empty", "blank", "too-long"])
def test_rejects_an_unusable_title(title):
    with pytest.raises(ValidationError):
        create(title)
    with pytest.raises(ValidationError):
        UpdateHomeworkCommand(title=title)


def test_trims_the_title():
    assert create("  Essay ").title == "Essay"


class TestCreateHomework:
    @pytest.fixture
    def use_case(self, homework_repo, workspace_repo, uow) -> CreateHomeworkUseCase:
        return CreateHomeworkUseCase(homework_repo, workspace_repo, uow)

    @pytest.fixture
    def command(self, workspace) -> CreateHomeworkCommand:
        return CreateHomeworkCommand(
            workspace_id=workspace.id,
            title="Past simple",
            description="Exercises 1-5",
            due_date=datetime(2026, 11, 20, 18, 0, tzinfo=UTC),
        )

    async def test_saves_the_homework_in_the_workspace(
        self, use_case, homework_repo, uow, command, workspace, tutor_id
    ):
        homework = await use_case(tutor_id, command)

        assert (homework.workspace_id, homework.title, homework.description, homework.status) == (
            workspace.id,
            "Past simple",
            "Exercises 1-5",
            HomeworkStatus.TODO,
        )
        assert homework.due_date == command.due_date
        homework_repo.save.assert_awaited_once_with(homework)
        uow.commit.assert_awaited_once()

    @pytest.mark.parametrize("owner", ["missing", "foreign"])
    async def test_hides_a_workspace_the_tutor_does_not_own(
        self, use_case, homework_repo, workspace_repo, uow, command, tutor_id, other_tutor_id, owner
    ):
        if owner == "missing":
            workspace_repo.get_by_id.return_value = None
        caller = tutor_id if owner == "missing" else other_tutor_id

        with pytest.raises(ResourceNotFoundError):
            await use_case(caller, command)

        homework_repo.save.assert_not_awaited()
        uow.commit.assert_not_awaited()


class TestUpdateHomework:
    @pytest.fixture
    def use_case(self, homework_repo, workspace_repo, uow) -> UpdateHomeworkUseCase:
        return UpdateHomeworkUseCase(homework_repo, workspace_repo, uow)

    async def test_changes_only_the_given_fields(
        self, use_case, homework_repo, uow, homework, tutor_id
    ):
        due = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)

        await use_case(
            tutor_id,
            homework.id,
            UpdateHomeworkCommand(
                title="Irregular verbs", due_date=due, status=HomeworkStatus.COMPLETED
            ),
        )

        assert (homework.title, homework.description, homework.due_date, homework.status) == (
            "Irregular verbs",
            "Solve equations",
            due,
            HomeworkStatus.COMPLETED,
        )
        homework_repo.update.assert_awaited_once_with(homework)
        uow.commit.assert_awaited_once()

    @pytest.mark.parametrize("owner", ["missing", "foreign"])
    async def test_hides_a_homework_the_tutor_does_not_own(
        self, use_case, homework_repo, uow, homework, tutor_id, other_tutor_id, owner
    ):
        if owner == "missing":
            homework_repo.get_by_id.return_value = None
        caller = tutor_id if owner == "missing" else other_tutor_id

        with pytest.raises(ResourceNotFoundError):
            await use_case(caller, homework.id, UpdateHomeworkCommand(title="Irregular verbs"))

        assert homework.title == "Math Homework"
        homework_repo.update.assert_not_awaited()
        uow.commit.assert_not_awaited()


class TestDeleteHomework:
    @pytest.fixture
    def use_case(self, homework_repo, workspace_repo, uow, storage) -> DeleteHomeworkUseCase:
        return DeleteHomeworkUseCase(homework_repo, workspace_repo, uow, storage)

    async def test_deletes_the_homework_and_its_files(
        self, use_case, homework_repo, uow, storage, homework, tutor_id
    ):
        storage.list_object_keys.return_value = ["homeworks/x/a.pdf", "homeworks/x/b.pdf"]

        await use_case(tutor_id, homework.id)

        homework_repo.delete.assert_awaited_once_with(homework.id)
        uow.commit.assert_awaited_once()
        storage.list_object_keys.assert_awaited_once_with(f"homeworks/{homework.id}")
        assert [call.args[0] for call in storage.delete_object.await_args_list] == [
            "homeworks/x/a.pdf",
            "homeworks/x/b.pdf",
        ]

    async def test_survives_a_storage_outage(
        self, use_case, homework_repo, uow, storage, homework, tutor_id
    ):
        storage.list_object_keys.side_effect = StorageUnavailableError("down")

        await use_case(tutor_id, homework.id)

        homework_repo.delete.assert_awaited_once_with(homework.id)
        uow.commit.assert_awaited_once()

    @pytest.mark.parametrize("owner", ["missing", "foreign"])
    async def test_leaves_a_homework_the_tutor_does_not_own(
        self, use_case, homework_repo, uow, storage, homework, tutor_id, other_tutor_id, owner
    ):
        if owner == "missing":
            homework_repo.get_by_id.return_value = None
        caller = tutor_id if owner == "missing" else other_tutor_id

        with pytest.raises(ResourceNotFoundError):
            await use_case(caller, homework.id)

        homework_repo.delete.assert_not_awaited()
        uow.commit.assert_not_awaited()
        storage.list_object_keys.assert_not_awaited()


class TestGetHomeworks:
    @pytest.fixture
    def homework_repo(self) -> AsyncMock:
        repo = AsyncMock()
        repo.get_all.return_value = PageResponse.of([], PAGE, 0)
        return repo

    @pytest.fixture
    def get_accessible_workspace_ids(self) -> AsyncMock:
        return AsyncMock(return_value=[WORKSPACE_ID, OTHER_WORKSPACE_ID])

    @pytest.fixture
    def use_case(self, homework_repo, get_accessible_workspace_ids) -> GetHomeworksUseCase:
        return GetHomeworksUseCase(homework_repo, get_accessible_workspace_ids)

    @pytest.fixture(params=[Role.TUTOR, Role.STUDENT])
    def claims(self, request) -> AccessClaims:
        return AccessClaims(user_id=UserId(uuid4()), role=request.param)

    async def test_lists_the_homework_of_every_accessible_workspace(
        self, use_case, homework_repo, get_accessible_workspace_ids, claims
    ):
        await use_case(claims, None, None, PAGE)

        get_accessible_workspace_ids.assert_awaited_once_with(claims)
        homework_repo.get_all.assert_awaited_once_with(
            [WORKSPACE_ID, OTHER_WORKSPACE_ID], None, PAGE
        )

    async def test_narrows_to_one_accessible_workspace(self, use_case, homework_repo, claims):
        await use_case(claims, WORKSPACE_ID, None, PAGE)

        homework_repo.get_all.assert_awaited_once_with([WORKSPACE_ID], None, PAGE)

    async def test_answers_404_for_a_workspace_out_of_reach(self, use_case, homework_repo, claims):
        with pytest.raises(ResourceNotFoundError):
            await use_case(claims, WorkspaceId(uuid4()), None, PAGE)
        homework_repo.get_all.assert_not_awaited()

    async def test_answers_an_empty_page_without_any_workspace(
        self, use_case, homework_repo, get_accessible_workspace_ids, claims
    ):
        get_accessible_workspace_ids.return_value = []

        assert await use_case(claims, None, None, PAGE) == PageResponse.of([], PAGE, 0)
        homework_repo.get_all.assert_not_awaited()


class TestGetOwnedHomework:
    @pytest.fixture
    def use_case(self, homework_repo, workspace_repo) -> GetOwnedHomeworkUseCase:
        return GetOwnedHomeworkUseCase(homework_repo, workspace_repo)

    async def test_returns_homework_of_the_tutors_workspace(self, use_case, homework, tutor_id):
        assert await use_case(tutor_id, homework.id) == homework

    async def test_hides_homework_of_another_tutor(self, use_case, homework, other_tutor_id):
        with pytest.raises(ResourceNotFoundError):
            await use_case(other_tutor_id, homework.id)

    async def test_reports_a_missing_homework_the_same_way(
        self, use_case, homework_repo, homework, tutor_id
    ):
        homework_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, homework.id)

    async def test_reports_a_homework_without_its_workspace_the_same_way(
        self, use_case, workspace_repo, homework, tutor_id
    ):
        workspace_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, homework.id)


class TestGetStudentHomework:
    @pytest.fixture
    def homework(self, make_homework, workspace):
        return make_homework(workspace_id=workspace.id)

    @pytest.fixture
    def get_tutor_student_ids(self, roster_entry) -> AsyncMock:
        return AsyncMock(return_value=[roster_entry.id])

    @pytest.fixture
    def use_case(
        self, homework_repo, workspace_repo, membership_repo, get_tutor_student_ids
    ) -> GetStudentHomeworkUseCase:
        return GetStudentHomeworkUseCase(
            homework_repo, workspace_repo, membership_repo, get_tutor_student_ids
        )

    async def test_returns_the_homework_of_a_workspace_the_student_is_in(
        self, use_case, membership_repo, membership, homework, workspace, student_id, roster_entry
    ):
        membership_repo.find_active_among.return_value = membership

        found = await use_case(student_id, homework.id)

        assert found.homework == homework
        assert found.tutor_student_id == membership.tutor_student_id
        assert found.tutor_id == workspace.tutor_id
        assert found.workspace_active
        membership_repo.find_active_among.assert_awaited_once_with(workspace.id, [roster_entry.id])

    async def test_hides_the_homework_of_a_workspace_the_student_is_not_in(
        self, use_case, membership_repo, homework, other_student_id
    ):
        membership_repo.find_active_among.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(other_student_id, homework.id)

    async def test_reports_a_missing_homework_the_same_way(
        self, use_case, homework_repo, membership_repo, homework, student_id
    ):
        homework_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(student_id, homework.id)
        membership_repo.find_active_among.assert_not_awaited()

    async def test_tells_when_the_workspace_is_archived(
        self, use_case, membership_repo, membership, workspace, homework, student_id
    ):
        membership_repo.find_active_among.return_value = membership
        workspace.archive()

        assert not (await use_case(student_id, homework.id)).workspace_active


class TestGetReadableHomework:
    @pytest.fixture
    def use_case(self, get_owned_homework, get_student_homework) -> GetReadableHomeworkUseCase:
        return GetReadableHomeworkUseCase(get_owned_homework, get_student_homework)

    async def test_lets_the_tutor_read_their_homework(
        self, use_case, get_student_homework, tutor_claims, homework, tutor_id
    ):
        access = await use_case(tutor_claims, homework.id)

        assert (access.homework, access.tutor_id) == (homework, tutor_id)
        get_student_homework.assert_not_awaited()

    async def test_lets_a_student_read_the_homework_of_their_workspace(
        self, use_case, get_owned_homework, student_homework, homework, student_id
    ):
        claims = AccessClaims(user_id=student_id, role=Role.STUDENT)

        assert await use_case(claims, homework.id) == student_homework
        get_owned_homework.assert_not_awaited()

    async def test_hides_the_homework_from_a_student_outside_the_workspace(
        self, use_case, get_student_homework, homework, other_student_id
    ):
        get_student_homework.side_effect = ResourceNotFoundError("Homework", homework.id)
        claims = AccessClaims(user_id=other_student_id, role=Role.STUDENT)

        with pytest.raises(ResourceNotFoundError):
            await use_case(claims, homework.id)
