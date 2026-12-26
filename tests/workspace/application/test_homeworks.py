from datetime import UTC, datetime
from uuid import uuid4

import pytest
from pydantic import ValidationError

from lumen.identity.application.ports import AccessClaims
from lumen.identity.domain.user import Role
from lumen.shared.domain.ids import WorkspaceId
from lumen.shared.errors import ResourceNotFoundError, StorageUnavailableError
from lumen.shared.pagination import Page, PageRequest
from lumen.workspace.application.homeworks import (
    CreateHomeworkCommand,
    CreateHomeworkUseCase,
    DeleteHomeworkUseCase,
    GetHomeworksUseCase,
    GetReadableHomeworkUseCase,
    GetStudentHomeworkUseCase,
    UpdateHomeworkCommand,
    UpdateHomeworkUseCase,
)
from lumen.workspace.domain.homework import Homework, HomeworkStatus

PAGE = PageRequest(page=0, size=10)
DUE = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)


def create(title: str) -> CreateHomeworkCommand:
    return CreateHomeworkCommand(
        workspace_id=WorkspaceId(uuid4()), title=title, description="Write it"
    )


# GIVEN a title that is empty, blank or too long
# WHEN a command to create or to update a homework is built
# THEN the title is refused
@pytest.mark.parametrize("title", ["", "   ", "x" * 256], ids=["empty", "blank", "too-long"])
def test_rejects_an_unusable_title(title):
    with pytest.raises(ValidationError):
        create(title)
    with pytest.raises(ValidationError):
        UpdateHomeworkCommand(title=title)


# GIVEN a title with spaces around it
# WHEN a command to create a homework is built
# THEN the spaces are removed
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

    # GIVEN a class of the tutor
    # WHEN the tutor creates a homework in it
    # THEN the homework is stored with the sent values and is not started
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

    # GIVEN a class of another tutor
    # WHEN a homework is created in it
    # THEN the class is not found, and nothing is stored
    @pytest.mark.usefixtures("foreign_workspace")
    async def test_hides_a_workspace_the_tutor_does_not_own(
        self, use_case, homework_repo, workspace_repo, uow, command, workspace, tutor_id
    ):
        with pytest.raises(ResourceNotFoundError, match="Workspace"):
            await use_case(tutor_id, command)

        workspace_repo.get_for_tutor.assert_awaited_once_with(tutor_id, workspace.id)
        homework_repo.save.assert_not_awaited()
        uow.commit.assert_not_awaited()


class TestUpdateHomework:
    @pytest.fixture
    def use_case(self, homework_repo, uow) -> UpdateHomeworkUseCase:
        return UpdateHomeworkUseCase(homework_repo, uow)

    # GIVEN a homework of the tutor
    # WHEN the tutor sends a title, a due date and a status
    # THEN these fields are stored, and the description keeps its value
    async def test_changes_only_the_given_fields(
        self, use_case, homework_repo, uow, homework, tutor_id
    ):
        await use_case(
            tutor_id,
            homework.id,
            UpdateHomeworkCommand(
                title="Irregular verbs", due_date=DUE, status=HomeworkStatus.COMPLETED
            ),
        )

        assert (homework.title, homework.description, homework.due_date, homework.status) == (
            "Irregular verbs",
            "Solve equations",
            DUE,
            HomeworkStatus.COMPLETED,
        )
        homework_repo.update.assert_awaited_once_with(homework)
        uow.commit.assert_awaited_once()

    # GIVEN a homework with a due date
    # WHEN the tutor sends no fields, an empty description or the due date as null
    # THEN only the field that was sent changes, and null removes the due date
    @pytest.mark.parametrize(
        ("changes", "expected"),
        [
            ({}, ("Math Homework", "Solve equations", DUE, HomeworkStatus.TODO)),
            ({"description": ""}, ("Math Homework", "", DUE, HomeworkStatus.TODO)),
            ({"due_date": None}, ("Math Homework", "Solve equations", None, HomeworkStatus.TODO)),
        ],
        ids=["nothing", "empty-description", "due-date-as-null"],
    )
    async def test_changes_only_the_fields_sent(
        self, use_case, homework, tutor_id, changes, expected
    ):
        homework.due_date = DUE

        await use_case(tutor_id, homework.id, UpdateHomeworkCommand(**changes))

        assert (
            homework.title,
            homework.description,
            homework.due_date,
            homework.status,
        ) == expected

    # GIVEN a homework of another tutor
    # WHEN it is updated
    # THEN the homework is not found, and nothing changes
    @pytest.mark.usefixtures("foreign_homework")
    async def test_hides_a_homework_the_tutor_does_not_own(
        self, use_case, homework_repo, uow, homework, tutor_id
    ):
        with pytest.raises(ResourceNotFoundError, match="Homework"):
            await use_case(tutor_id, homework.id, UpdateHomeworkCommand(title="Irregular verbs"))

        homework_repo.get_for_tutor.assert_awaited_once_with(tutor_id, homework.id)
        assert homework.title == "Math Homework"
        homework_repo.update.assert_not_awaited()
        uow.commit.assert_not_awaited()


class TestDeleteHomework:
    @pytest.fixture
    def use_case(self, homework_repo, uow, storage) -> DeleteHomeworkUseCase:
        return DeleteHomeworkUseCase(homework_repo, uow, storage)

    # GIVEN a homework with two files in the storage
    # WHEN the tutor deletes the homework
    # THEN the homework is deleted, and then both files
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

    # GIVEN a homework and a storage that is down
    # WHEN the tutor deletes the homework
    # THEN it is still deleted, and no error is raised
    async def test_survives_a_storage_outage(
        self, use_case, homework_repo, uow, storage, homework, tutor_id
    ):
        storage.list_object_keys.side_effect = StorageUnavailableError("down")

        await use_case(tutor_id, homework.id)

        homework_repo.delete.assert_awaited_once_with(homework.id)
        uow.commit.assert_awaited_once()

    # GIVEN a homework of another tutor
    # WHEN it is deleted
    # THEN the homework is not found, and nothing is deleted
    @pytest.mark.usefixtures("foreign_homework")
    async def test_leaves_a_homework_the_tutor_does_not_own(
        self, use_case, homework_repo, uow, storage, homework, tutor_id
    ):
        with pytest.raises(ResourceNotFoundError, match="Homework"):
            await use_case(tutor_id, homework.id)

        homework_repo.get_for_tutor.assert_awaited_once_with(tutor_id, homework.id)
        homework_repo.delete.assert_not_awaited()
        uow.commit.assert_not_awaited()
        storage.list_object_keys.assert_not_awaited()


class TestGetHomeworks:
    @pytest.fixture
    def use_case(self, homework_repo, workspace_repo, get_tutor_student_ids) -> GetHomeworksUseCase:
        return GetHomeworksUseCase(homework_repo, workspace_repo, get_tutor_student_ids)

    @pytest.fixture
    def page(self, homework_repo, homework) -> Page[Homework]:
        page = Page(items=[homework], total=11)
        homework_repo.list_for_tutor.return_value = page
        homework_repo.list_for_student.return_value = page
        return page

    # GIVEN a tutor with a homework
    # WHEN the tutor lists the homework without a class
    # THEN the homework of all classes of the tutor is returned, with the given status and page
    async def test_gives_a_tutor_the_homework_of_all_their_workspaces(
        self,
        use_case,
        homework_repo,
        workspace_repo,
        get_tutor_student_ids,
        page,
        tutor_claims,
        tutor_id,
    ):
        assert await use_case(tutor_claims, None, HomeworkStatus.TODO, PAGE) == page
        homework_repo.list_for_tutor.assert_awaited_once_with(
            tutor_id, None, HomeworkStatus.TODO, PAGE
        )
        homework_repo.list_for_student.assert_not_awaited()
        workspace_repo.get_for_tutor.assert_not_awaited()
        get_tutor_student_ids.assert_not_awaited()

    # GIVEN a student with a homework
    # WHEN the student lists the homework without a class
    # THEN the homework of all classes of the student is returned, with the given status and page
    async def test_gives_a_student_the_homework_of_all_workspaces_they_attend(
        self,
        use_case,
        homework_repo,
        workspace_repo,
        get_tutor_student_ids,
        page,
        roster_entry,
        student_claims,
        student_id,
    ):
        assert await use_case(student_claims, None, HomeworkStatus.TODO, PAGE) == page
        get_tutor_student_ids.assert_awaited_once_with(student_id)
        homework_repo.list_for_student.assert_awaited_once_with(
            [roster_entry.id], None, HomeworkStatus.TODO, PAGE
        )
        homework_repo.list_for_tutor.assert_not_awaited()
        workspace_repo.get_for_student.assert_not_awaited()

    # GIVEN a class of the tutor that the student attends
    # WHEN each of them lists the homework of this class
    # THEN the access to the class is checked first, and only its homework is returned
    async def test_checks_the_workspace_before_narrowing_to_it(
        self,
        use_case,
        homework_repo,
        workspace_repo,
        page,
        workspace,
        roster_entry,
        tutor_claims,
        student_claims,
        tutor_id,
    ):
        assert await use_case(tutor_claims, workspace.id, None, PAGE) == page
        assert await use_case(student_claims, workspace.id, None, PAGE) == page

        workspace_repo.get_for_tutor.assert_awaited_once_with(tutor_id, workspace.id)
        workspace_repo.get_for_student.assert_awaited_once_with([roster_entry.id], workspace.id)
        homework_repo.list_for_tutor.assert_awaited_once_with(tutor_id, workspace.id, None, PAGE)
        homework_repo.list_for_student.assert_awaited_once_with(
            [roster_entry.id], workspace.id, None, PAGE
        )

    # GIVEN a class that neither the tutor nor the student has access to
    # WHEN one of them lists its homework
    # THEN the class is not found, and no homework is read
    @pytest.mark.usefixtures("foreign_workspace")
    @pytest.mark.parametrize("claims", ["tutor_claims", "student_claims"])
    async def test_answers_404_for_a_workspace_out_of_reach(
        self, request, use_case, homework_repo, workspace, claims
    ):
        with pytest.raises(ResourceNotFoundError, match="Workspace"):
            await use_case(request.getfixturevalue(claims), workspace.id, None, PAGE)

        homework_repo.list_for_tutor.assert_not_awaited()
        homework_repo.list_for_student.assert_not_awaited()


class TestGetStudentHomework:
    @pytest.fixture
    def use_case(self, homework_repo, get_tutor_student_ids) -> GetStudentHomeworkUseCase:
        return GetStudentHomeworkUseCase(homework_repo, get_tutor_student_ids)

    # GIVEN a student with an active link to a tutor
    # WHEN the student opens a homework
    # THEN it is looked up by the active links of the student
    async def test_looks_the_homework_up_by_the_active_links_of_the_student(
        self,
        use_case,
        homework_repo,
        get_tutor_student_ids,
        student_homework,
        homework,
        student_id,
        roster_entry,
    ):
        assert await use_case(student_id, homework.id) == student_homework
        get_tutor_student_ids.assert_awaited_once_with(student_id)
        homework_repo.get_for_student.assert_awaited_once_with([roster_entry.id], homework.id)

    # GIVEN a homework of a class that the student does not attend
    # WHEN the student opens it
    # THEN the homework is not found
    @pytest.mark.usefixtures("foreign_homework")
    async def test_hides_the_homework_of_a_workspace_the_student_is_not_in(
        self, use_case, homework, student_id
    ):
        with pytest.raises(ResourceNotFoundError, match="Homework"):
            await use_case(student_id, homework.id)


class TestGetReadableHomework:
    @pytest.fixture
    def use_case(self, homework_repo, get_student_homework) -> GetReadableHomeworkUseCase:
        return GetReadableHomeworkUseCase(homework_repo, get_student_homework)

    # GIVEN a homework of the tutor
    # WHEN the tutor opens it
    # THEN it is returned with the id of the tutor
    async def test_lets_the_tutor_read_their_homework(
        self, use_case, homework_repo, get_student_homework, tutor_claims, homework, tutor_id
    ):
        access = await use_case(tutor_claims, homework.id)

        assert (access.homework, access.tutor_id) == (homework, tutor_id)
        homework_repo.get_for_tutor.assert_awaited_once_with(tutor_id, homework.id)
        get_student_homework.assert_not_awaited()

    # GIVEN a homework of a class that the student attends
    # WHEN the student opens it
    # THEN it is returned with the access of the student
    async def test_lets_a_student_read_the_homework_of_their_workspace(
        self, use_case, homework_repo, student_homework, homework, student_id
    ):
        claims = AccessClaims(user_id=student_id, role=Role.STUDENT)

        assert await use_case(claims, homework.id) == student_homework
        homework_repo.get_for_tutor.assert_not_awaited()

    # GIVEN a homework of a class that the student does not attend
    # WHEN the student opens it
    # THEN the homework is not found
    async def test_hides_the_homework_from_a_student_outside_the_workspace(
        self, use_case, get_student_homework, homework, other_student_id
    ):
        get_student_homework.side_effect = ResourceNotFoundError("Homework", homework.id)
        claims = AccessClaims(user_id=other_student_id, role=Role.STUDENT)

        with pytest.raises(ResourceNotFoundError):
            await use_case(claims, homework.id)
