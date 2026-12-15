import logging

from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import ResourceNotFoundError, StorageUnavailableError
from lumen.core.storage import FileStorage
from lumen.identity.domain.interfaces.repositories import UserRepository
from lumen.shared.domain.ids import UserId

log = logging.getLogger(__name__)


class DeleteAvatarUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        user_repo: UserRepository,
        storage: FileStorage,
    ) -> None:
        self.uow = uow
        self.user_repo = user_repo
        self.storage = storage

    async def __call__(self, user_id: UserId) -> None:
        user = await self.user_repo.get_by_id(user_id)
        if user is None:
            raise ResourceNotFoundError("User", user_id)

        key = user.avatar_key
        if key is None:
            return

        user.change_avatar(None)
        await self.user_repo.update(user)
        await self.uow.commit()

        try:
            await self.storage.delete_object(key)
        except StorageUnavailableError:
            log.warning("Left an unreferenced avatar in storage: %s", key)
