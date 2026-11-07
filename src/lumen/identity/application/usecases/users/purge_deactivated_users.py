from datetime import datetime, timedelta

from lumen.core.db.uow import UnitOfWork
from lumen.identity.domain.interfaces.repositories import UserRepository


class PurgeDeactivatedUsersUseCase:
    def __init__(self, uow: UnitOfWork, user_repo: UserRepository, retention: timedelta) -> None:
        self.uow = uow
        self.user_repo = user_repo
        self.retention = retention

    async def __call__(self, now: datetime) -> int:
        purged = await self.user_repo.delete_deactivated_before(now - self.retention)
        await self.uow.commit()
        return purged
