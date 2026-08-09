from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import ResourceNotFoundError
from lumen.core.usecase import UseCase
from lumen.identity.application.dto.user import UpdateUserCommand
from lumen.identity.domain.entities import User
from lumen.identity.domain.interfaces.repositories import UserRepository
from lumen.shared.domain.ids import UserId


class UpdateUserUseCase(UseCase):
    def __init__(self, uow: UnitOfWork, user_repo: UserRepository) -> None:
        self.uow = uow
        self.user_repo = user_repo

    async def execute(self, user_id: UserId, command: UpdateUserCommand) -> User:
        user = await self.user_repo.get_by_id(user_id)
        if user is None:
            raise ResourceNotFoundError("User", user_id)

        user.update_profile(
            full_name=command.full_name if command.full_name is not None else user.full_name,
            phone=command.phone_number if command.phone_number is not None else user.phone,
            avatar_url=command.avatar_url if command.avatar_url is not None else user.avatar_url,
            bio=command.bio if command.bio is not None else user.bio,
            timezone=command.timezone if command.timezone is not None else user.timezone,
            locale=command.locale if command.locale is not None else user.locale,
        )
        await self.user_repo.update(user)
        await self.uow.commit()

        return user
