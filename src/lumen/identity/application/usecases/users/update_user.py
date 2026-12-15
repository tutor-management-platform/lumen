from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import ResourceNotFoundError
from lumen.core.usecase import UseCase
from lumen.identity.application.dto.user import UpdateUserCommand, UserProfile
from lumen.identity.domain.interfaces.repositories import UserRepository
from lumen.shared.domain.ids import UserId


class UpdateUserUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        user_repo: UserRepository,
        get_user_profile: UseCase[[UserId], UserProfile],
    ) -> None:
        self.uow = uow
        self.user_repo = user_repo
        self.get_user_profile = get_user_profile

    async def __call__(self, user_id: UserId, command: UpdateUserCommand) -> UserProfile:
        user = await self.user_repo.get_by_id(user_id)
        if user is None:
            raise ResourceNotFoundError("User", user_id)

        sent = command.model_fields_set
        user.update_profile(
            full_name=command.full_name if command.full_name is not None else user.full_name,
            phone=command.phone_number if "phone_number" in sent else user.phone,
            bio=command.bio if "bio" in sent else user.bio,
            timezone=command.timezone if command.timezone is not None else user.timezone,
            locale=command.locale if command.locale is not None else user.locale,
        )
        await self.user_repo.update(user)
        await self.uow.commit()

        return await self.get_user_profile(user_id)
