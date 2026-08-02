from datetime import timedelta

from lumen.identity.application.usecases.base import UseCase
from lumen.identity.domain.interfaces.repositories import IUserRepository
from lumen.shared.domain.mixins import utcnow

RETENTION_PERIOD = timedelta(days=30)


class PurgeDeactivatedUsersUseCase(UseCase):
    def __init__(self, user_repo: IUserRepository) -> None:
        self.user_repo = user_repo

    async def execute(self) -> int:
        return await self.user_repo.delete_deactivated_before(utcnow() - RETENTION_PERIOD)
