import logging
from datetime import timedelta

from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import StorageUnavailableError
from lumen.core.storage import FileStorage
from lumen.identity.domain.interfaces.repositories import UserRepository
from lumen.shared.domain.mixins import utcnow

log = logging.getLogger(__name__)

RETENTION_PERIOD = timedelta(days=30)


class PurgeDeactivatedUsersUseCase:
    def __init__(self, uow: UnitOfWork, user_repo: UserRepository, storage: FileStorage) -> None:
        self.uow = uow
        self.user_repo = user_repo
        self.storage = storage

    async def __call__(self) -> int:
        avatar_keys = await self.user_repo.delete_deactivated_before(utcnow() - RETENTION_PERIOD)
        await self.uow.commit()

        for key in avatar_keys:
            if key is None:
                continue
            try:
                await self.storage.delete_object(key)
            except StorageUnavailableError:
                log.warning("Left the avatar of a purged user in storage: %s", key)

        return len(avatar_keys)
