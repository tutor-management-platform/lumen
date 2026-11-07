from datetime import UTC, datetime, timedelta

import pytest

from lumen.identity.application.usecases.users import PurgeDeactivatedUsersUseCase

NOW = datetime(2026, 11, 8, 3, 0, tzinfo=UTC)
RETENTION = timedelta(days=30)


@pytest.fixture
def use_case(uow, user_repo) -> PurgeDeactivatedUsersUseCase:
    user_repo.delete_deactivated_before.return_value = 3
    return PurgeDeactivatedUsersUseCase(uow, user_repo, RETENTION)


class TestPurgeDeactivatedUsers:
    async def test_reports_how_many_were_removed(self, use_case):
        assert await use_case(NOW) == 3

    async def test_spares_anyone_deactivated_inside_the_retention_window(self, use_case, user_repo):
        await use_case(NOW)

        user_repo.delete_deactivated_before.assert_awaited_once_with(NOW - RETENTION)

    async def test_commits_the_purge(self, use_case, uow):
        await use_case(NOW)

        uow.commit.assert_awaited_once()
