from datetime import timedelta

from lumen.core.db.uow import UnitOfWork
from lumen.core.usecase import UseCase
from lumen.identity.domain.interfaces.repositories import UserRepository
from lumen.shared.domain.mixins import utcnow

RETENTION_PERIOD = timedelta(days=30)


class PurgeDeactivatedUsersUseCase(UseCase):
    def __init__(self, uow: UnitOfWork, user_repo: UserRepository) -> None:
        self.uow = uow
        self.user_repo = user_repo

    async def execute(self) -> int:
        purged = await self.user_repo.delete_deactivated_before(utcnow() - RETENTION_PERIOD)
        await self.uow.commit()
        return purged
