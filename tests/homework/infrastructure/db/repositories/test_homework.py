
import pytest

from lumen.homework.infrastructure.db.repositories.homework import SQLAlchemyHomeworkRepository


@pytest.fixture
def homework_repo(session):
    return SQLAlchemyHomeworkRepository(session)


class TestHomeworkRepository:
    async def test_save_and_get_by_id(self, homework_repo, session):
        pass

    async def test_get_all(self, homework_repo, session):
        pass

    async def test_update(self, homework_repo, session):
        pass

    async def test_delete(self, homework_repo, session):
        pass
