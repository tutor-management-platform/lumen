import pytest

from lumen.identity.application.usecases.users import GetTutorProfileUseCase
from lumen.identity.domain.entities import TutorProfile


@pytest.fixture
def use_case(tutor_profile_repo) -> GetTutorProfileUseCase:
    return GetTutorProfileUseCase(tutor_profile_repo)


class TestGetTutorProfile:
    async def test_returns_the_profile(self, use_case, tutor_profile_repo, user):
        profile = TutorProfile(user_id=user.id)
        tutor_profile_repo.get_by_user_id.return_value = profile

        assert await use_case(user.id) is profile
        tutor_profile_repo.get_by_user_id.assert_awaited_once_with(user.id)

    async def test_answers_none_without_a_profile(self, use_case, tutor_profile_repo, user):
        tutor_profile_repo.get_by_user_id.return_value = None

        assert await use_case(user.id) is None
