from collections.abc import Sequence

from lumen.identity.application.dto.user import UserSummary
from lumen.identity.domain.interfaces.repositories import IUserRepository
from lumen.shared.domain.ids import UserId


class IdentityQueryService:
    def __init__(self, user_repo: IUserRepository) -> None:
        self.user_repo = user_repo

    async def get_by_id(self, user_id: UserId) -> UserSummary | None:
        user = await self.user_repo.get_by_id(user_id)
        return UserSummary.model_validate(user) if user else None

    async def get_by_ids(self, user_ids: Sequence[UserId]) -> list[UserSummary]:
        users = await self.user_repo.get_by_ids(user_ids)
        return [UserSummary.model_validate(user) for user in users]

    async def get_by_email(self, email: str) -> UserSummary | None:
        user = await self.user_repo.get_by_email(email)
        return UserSummary.model_validate(user) if user else None
