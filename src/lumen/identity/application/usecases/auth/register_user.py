from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import ResourceAlreadyExistsError
from lumen.core.usecase import UseCase
from lumen.identity.application.dto.auth import RegisterUserCommand
from lumen.identity.domain.entities import TutorProfile, User
from lumen.identity.domain.enums import Role
from lumen.identity.domain.interfaces.repositories import (
    TutorProfileRepository,
    UserRepository,
)
from lumen.identity.domain.interfaces.security import PasswordHasher


class RegisterUserUseCase(UseCase):
    def __init__(
        self,
        uow: UnitOfWork,
        user_repo: UserRepository,
        tutor_profile_repo: TutorProfileRepository,
        password_hasher: PasswordHasher,
    ) -> None:
        self.uow = uow
        self.user_repo = user_repo
        self.tutor_profile_repo = tutor_profile_repo
        self.password_hasher = password_hasher

    async def execute(self, command: RegisterUserCommand) -> User:
        if await self.user_repo.exists_by_email(command.email):
            raise ResourceAlreadyExistsError("User", command.email)

        user = User(
            email=command.email,
            password_hash=await self.password_hasher.hash(command.password),
            full_name=command.full_name,
            role=command.role,
        )
        await self.user_repo.create(user)

        if user.role is Role.TUTOR:
            await self.tutor_profile_repo.create(TutorProfile(user_id=user.id))

        await self.uow.commit()

        return user
