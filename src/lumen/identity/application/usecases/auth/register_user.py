from lumen.core.errors import ResourceAlreadyExistsError
from lumen.identity.application.dto.auth import RegisterUserCommand
from lumen.identity.application.usecases.base import UseCase
from lumen.identity.domain.entities import TutorProfile, User
from lumen.identity.domain.enums import Role
from lumen.identity.domain.interfaces.repositories import (
    ITutorProfileRepository,
    IUserRepository,
)
from lumen.identity.domain.interfaces.security import IPasswordHasher


class RegisterUserUseCase(UseCase):
    def __init__(
        self,
        user_repo: IUserRepository,
        tutor_profile_repo: ITutorProfileRepository,
        password_hasher: IPasswordHasher,
    ) -> None:
        self.user_repo = user_repo
        self.tutor_profile_repo = tutor_profile_repo
        self.password_hasher = password_hasher

    async def execute(self, command: RegisterUserCommand) -> User:
        if await self.user_repo.exists_by_email(command.email):
            raise ResourceAlreadyExistsError("User", command.email)

        user = User(
            email=command.email,
            password_hash=self.password_hasher.hash(command.password),
            full_name=command.full_name,
            role=command.role,
        )
        await self.user_repo.save(user)

        if user.role is Role.TUTOR:
            await self.tutor_profile_repo.save(TutorProfile(user_id=user.id))

        return user
