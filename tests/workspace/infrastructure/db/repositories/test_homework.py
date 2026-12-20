from datetime import UTC, datetime

import pytest

from lumen.core.schemas.pagination import PageRequest
from lumen.workspace.domain.entities import Workspace
from lumen.workspace.domain.enums.homework_status import HomeworkStatus
from lumen.workspace.infrastructure.db.repositories.homework_repo import (
    SQLAlchemyHomeworkRepository,
)


@pytest.fixture
def homework_repo(session):
    return SQLAlchemyHomeworkRepository(session)


@pytest.fixture
async def stored_workspace(workspaces, make_workspace) -> Workspace:
    workspace = make_workspace()
    await workspaces.create(workspace)
    return workspace


class TestHomeworkRepository:
    async def test_round_trips_every_field(self, homework_repo, make_homework, stored_workspace):
        homework = make_homework(workspace_id=stored_workspace.id)

        await homework_repo.save(homework)

        assert (await homework_repo.get_by_id(homework.id)).model_dump() == homework.model_dump()

    async def test_overwrites_the_stored_homework(
        self, homework_repo, make_homework, stored_workspace
    ):
        homework = make_homework(workspace_id=stored_workspace.id)
        await homework_repo.save(homework)

        homework.update(
            title="Updated HW",
            description="Updated desc",
            due_date=None,
            status=HomeworkStatus.COMPLETED,
        )
        await homework_repo.update(homework)

        assert (await homework_repo.get_by_id(homework.id)).model_dump() == homework.model_dump()

    async def test_removes_the_homework(self, homework_repo, make_homework, stored_workspace):
        homework = make_homework(workspace_id=stored_workspace.id)
        await homework_repo.save(homework)

        await homework_repo.delete(homework.id)

        assert await homework_repo.get_by_id(homework.id) is None

    async def test_pages_the_homework_of_the_given_workspaces_by_due_date(
        self, homework_repo, make_homework, make_workspace, workspaces, stored_workspace
    ):
        other_workspace = make_workspace(name="Physics")
        await workspaces.create(other_workspace)
        undated = make_homework(workspace_id=stored_workspace.id, due_date=None)
        later = make_homework(
            workspace_id=stored_workspace.id, due_date=datetime(2026, 3, 1, tzinfo=UTC)
        )
        sooner = make_homework(
            workspace_id=stored_workspace.id,
            due_date=datetime(2026, 2, 1, tzinfo=UTC),
            status=HomeworkStatus.COMPLETED,
        )
        elsewhere = make_homework(workspace_id=other_workspace.id)
        for homework in (undated, later, sooner, elsewhere):
            await homework_repo.save(homework)

        everything = await homework_repo.get_all(
            [stored_workspace.id], None, PageRequest(page=0, size=2)
        )
        completed = await homework_repo.get_all(
            [stored_workspace.id], HomeworkStatus.COMPLETED, PageRequest(page=0, size=10)
        )

        assert ([h.id for h in everything.content], everything.total_elements) == (
            [sooner.id, later.id],
            3,
        )
        assert [h.id for h in completed.content] == [sooner.id]
