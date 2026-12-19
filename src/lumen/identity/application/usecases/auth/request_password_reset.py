from lumen.core.db.uow import UnitOfWork
from lumen.core.outbox import Outbox
from lumen.identity.application.dto.auth import RequestPasswordResetCommand, SendPasswordResetEmail
from lumen.identity.domain.interfaces.repositories import UserRepository


class RequestPasswordResetUseCase:
    def __init__(self, uow: UnitOfWork, user_repo: UserRepository, outbox: Outbox) -> None:
        self.uow = uow
        self.user_repo = user_repo
        self.outbox = outbox

    async def __call__(self, command: RequestPasswordResetCommand) -> None:
        user = await self.user_repo.get_by_email(command.email)
        if user is None or not user.is_active:
            return

        await self.outbox.enqueue(user.id, SendPasswordResetEmail())
        await self.uow.commit()
