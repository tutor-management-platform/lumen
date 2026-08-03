from unittest.mock import AsyncMock

import pytest

from lumen.identity.application.services import IdentityQueryService
from lumen.identity.domain.enums import Role


@pytest.fixture
def user_repo(user_repo, user) -> AsyncMock:
    user_repo.get_by_id.return_value = user
    return user_repo


@pytest.fixture
def service(user_repo) -> IdentityQueryService:
    return IdentityQueryService(user_repo)


class TestIdentityQueryService:
    async def test_summarises_a_user_found_by_id(self, service, user):
        summary = await service.get_by_id(user.id)

        assert summary is not None
        assert summary.id == user.id
        assert summary.full_name == "Ada Lovelace"
        assert summary.email == "tutor@lumen.io"
        assert summary.role is Role.TUTOR

    async def test_carries_no_password_hash(self, service, user):
        summary = await service.get_by_id(user.id)

        assert not hasattr(summary, "password_hash")

    async def test_returns_nothing_for_an_unknown_id(self, service, user_repo, user):
        user_repo.get_by_id.return_value = None

        assert await service.get_by_id(user.id) is None

    async def test_summarises_a_user_found_by_email(self, service, user_repo, user):
        user_repo.get_by_email.return_value = user

        summary = await service.get_by_email("tutor@lumen.io")

        assert summary is not None
        assert summary.id == user.id

    async def test_returns_nothing_for_an_unknown_email(self, service, user_repo):
        user_repo.get_by_email.return_value = None

        assert await service.get_by_email("ghost@lumen.io") is None

    async def test_summarises_a_batch(self, service, user_repo, user):
        user_repo.get_by_ids.return_value = [user]

        summaries = await service.get_by_ids([user.id])

        assert [summary.id for summary in summaries] == [user.id]

    async def test_returns_an_empty_batch(self, service, user_repo):
        user_repo.get_by_ids.return_value = []

        assert await service.get_by_ids([]) == []
