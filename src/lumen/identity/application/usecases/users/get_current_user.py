from lumen.core.errors import ResourceNotFoundError
from lumen.identity.application.usecases.base import UseCase
from lumen.identity.domain.entities import User
from lumen.identity.domain.interfaces.repositories import IUserRepository
from lumen.shared.domain.ids import UserId


class GetCurrentUserUseCase(UseCase):
    def __init__(self, user_repo: IUserRepository) -> None:
        self.user_repo = user_repo

    async def execute(self, user_id: UserId) -> User:
        user = await self.user_repo.get_by_id(user_id)
        if user is None:
            raise ResourceNotFoundError("User", user_id)
        return user
