from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import ResourceNotFoundError
from lumen.core.usecase import UseCase
from lumen.identity.domain.interfaces.repositories import UserRepository
from lumen.shared.domain.ids import UserId


class ReactivateUserUseCase(UseCase):
    def __init__(self, uow: UnitOfWork, user_repo: UserRepository) -> None:
        self.uow = uow
        self.user_repo = user_repo

    async def execute(self, user_id: UserId) -> None:
        user = await self.user_repo.get_by_id(user_id)
        if user is None:
            raise ResourceNotFoundError("User", user_id)

        user.reactivate()
        await self.user_repo.update(user)
        await self.uow.commit()
