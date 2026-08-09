from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import ResourceNotFoundError
from lumen.core.usecase import UseCase
from lumen.identity.application.dto.user import ChangePasswordCommand
from lumen.identity.domain.exceptions import IncorrectPasswordError, PasswordlessAccountError
from lumen.identity.domain.interfaces.repositories import UserRepository
from lumen.identity.domain.interfaces.security import PasswordHasher
from lumen.shared.domain.ids import UserId


class ChangePasswordUseCase(UseCase):
    def __init__(
        self, uow: UnitOfWork, user_repo: UserRepository, password_hasher: PasswordHasher
    ) -> None:
        self.uow = uow
        self.user_repo = user_repo
        self.password_hasher = password_hasher

    async def execute(self, user_id: UserId, command: ChangePasswordCommand) -> None:
        user = await self.user_repo.get_by_id(user_id)
        if user is None:
            raise ResourceNotFoundError("User", user_id)

        if user.password_hash is None:
            raise PasswordlessAccountError("OAuth-only accounts cannot change password")

        if not await self.password_hasher.verify(command.current_password, user.password_hash):
            raise IncorrectPasswordError("Current password is incorrect")

        user.change_password(await self.password_hasher.hash(command.new_password))
        await self.user_repo.update(user)
        await self.uow.commit()
