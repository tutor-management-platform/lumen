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
    async def test_save_and_get_by_id(self, homework_repo, make_homework, stored_workspace):
        ws_id = stored_workspace.id
        hw = make_homework(workspace_id=ws_id)

        await homework_repo.save(hw)
        loaded = await homework_repo.get_by_id(hw.id)

        assert loaded is not None
        assert loaded.id == hw.id
        assert loaded.title == hw.title

    async def test_get_all(self, homework_repo, make_homework, stored_workspace):
        ws_id = stored_workspace.id
        hw1 = make_homework(workspace_id=ws_id, title="HW 1")
        hw2 = make_homework(workspace_id=ws_id, title="HW 2")
        await homework_repo.save(hw1)
        await homework_repo.save(hw2)

        page = PageRequest(page=0, size=10)
        result = await homework_repo.get_all([ws_id], None, page)

        assert result.total_elements == 2
        assert len(result.content) == 2

    async def test_update(self, homework_repo, make_homework, stored_workspace):
        ws_id = stored_workspace.id
        hw = make_homework(workspace_id=ws_id)
        await homework_repo.save(hw)

        hw.update(
            title="Updated HW",
            description="Updated desc",
            due_date=None,
            status=HomeworkStatus.COMPLETED,
        )
        await homework_repo.update(hw)

        loaded = await homework_repo.get_by_id(hw.id)
        assert loaded.title == "Updated HW"
        assert loaded.status == HomeworkStatus.COMPLETED

    async def test_delete(self, homework_repo, make_homework, stored_workspace):
        ws_id = stored_workspace.id
        hw = make_homework(workspace_id=ws_id)
        await homework_repo.save(hw)

        await homework_repo.delete(hw.id)

        loaded = await homework_repo.get_by_id(hw.id)
        assert loaded is None
