from lumen.identity.application.usecases.users import GetTutorProfileUseCase
from lumen.identity.domain.entities import TutorProfile


async def test_reads_the_profile_of_the_tutor(tutor_profile_repo, user):
    profile = TutorProfile(user_id=user.id)
    tutor_profile_repo.get_by_user_id.return_value = profile

    assert await GetTutorProfileUseCase(tutor_profile_repo)(user.id) is profile
    tutor_profile_repo.get_by_user_id.assert_awaited_once_with(user.id)
