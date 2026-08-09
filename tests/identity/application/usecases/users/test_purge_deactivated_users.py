from datetime import timedelta

import pytest

from lumen.identity.application.usecases.users import PurgeDeactivatedUsersUseCase
from lumen.identity.application.usecases.users.purge_deactivated_users import RETENTION_PERIOD
from lumen.shared.domain.mixins import utcnow


@pytest.fixture
def use_case(uow, user_repo) -> PurgeDeactivatedUsersUseCase:
    user_repo.delete_deactivated_before.return_value = 3
    return PurgeDeactivatedUsersUseCase(uow, user_repo)


class TestPurgeDeactivatedUsers:
    async def test_reports_how_many_were_removed(self, use_case):
        assert await use_case.execute() == 3

    async def test_spares_anyone_deactivated_inside_the_retention_period(self, use_case, user_repo):
        await use_case.execute()

        cutoff = user_repo.delete_deactivated_before.await_args.args[0]
        assert utcnow() - RETENTION_PERIOD - cutoff < timedelta(seconds=1)
