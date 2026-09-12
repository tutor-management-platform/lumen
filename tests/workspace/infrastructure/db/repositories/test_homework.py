
import pytest
import sqlalchemy as sa
from sqlalchemy import insert
from uuid import uuid4

from lumen.core.schemas.pagination import PageRequest
from lumen.workspace.infrastructure.db.repositories.homework_repo import SQLAlchemyHomeworkRepository
from lumen.workspace.domain.enums.homework_status import HomeworkStatus
from lumen.shared.domain.ids import UserId, WorkspaceId


@pytest.fixture
def homework_repo(session):
    return SQLAlchemyHomeworkRepository(session)


@pytest.fixture
async def setup_workspace(session):
    tutor_id = UserId(uuid4())
    workspace_id = WorkspaceId(uuid4())
    # create tutor
    await session.execute(
        sa.text("INSERT INTO \"user\" (id, email, full_name, password, role) VALUES (:id, :e, :n, :p, 'TUTOR')"),
        {"id": tutor_id, "e": f"{uuid4()}@test.com", "n": "Tutor", "p": "pwd"}
    )
    # create workspace
    await session.execute(
        sa.text("INSERT INTO workspace (id, tutor_id, name, status) VALUES (:id, :t, :n, 'ACTIVE')"),
        {"id": workspace_id, "t": tutor_id, "n": "Test WS"}
    )
    return workspace_id, tutor_id


class TestHomeworkRepository:
    async def test_save_and_get_by_id(self, homework_repo, session, make_homework, setup_workspace):
        ws_id, _ = setup_workspace
        hw = make_homework(workspace_id=ws_id)
        
        await homework_repo.save(hw)
        loaded = await homework_repo.get_by_id(hw.id)
        
        assert loaded is not None
        assert loaded.id == hw.id
        assert loaded.title == hw.title

    async def test_get_all(self, homework_repo, session, make_homework, setup_workspace):
        ws_id, _ = setup_workspace
        hw1 = make_homework(workspace_id=ws_id, title="HW 1")
        hw2 = make_homework(workspace_id=ws_id, title="HW 2")
        await homework_repo.save(hw1)
        await homework_repo.save(hw2)
        
        page = PageRequest(page=1, size=10)
        result = await homework_repo.get_all([ws_id], None, page)
        
        assert result.total_elements == 2
        assert len(result.content) == 2

    async def test_update(self, homework_repo, session, make_homework, setup_workspace):
        ws_id, _ = setup_workspace
        hw = make_homework(workspace_id=ws_id)
        await homework_repo.save(hw)
        
        hw.update(title="Updated HW", description="Updated desc", due_date=None, status=HomeworkStatus.COMPLETED)
        await homework_repo.update(hw)
        
        loaded = await homework_repo.get_by_id(hw.id)
        assert loaded.title == "Updated HW"
        assert loaded.status == HomeworkStatus.COMPLETED

    async def test_delete(self, homework_repo, session, make_homework, setup_workspace):
        ws_id, _ = setup_workspace
        hw = make_homework(workspace_id=ws_id)
        await homework_repo.save(hw)
        
        await homework_repo.delete(hw.id)
        
        loaded = await homework_repo.get_by_id(hw.id)
        assert loaded is None
