from lumen.identity.domain.entities import TutorProfile
from lumen.identity.domain.interfaces.repositories import TutorProfileRepository
from lumen.shared.domain.ids import UserId


class GetTutorProfileUseCase:
    def __init__(self, profile_repo: TutorProfileRepository) -> None:
        self.profile_repo = profile_repo

    async def __call__(self, tutor_id: UserId) -> TutorProfile | None:
        return await self.profile_repo.get_by_user_id(tutor_id)
