import pytest

from lumen.core.errors import ResourceNotFoundError
from lumen.student.application.usecases import GetInvitationPreviewUseCase
from lumen.student.domain.entities import hash_token


@pytest.fixture
def use_case(invitation_repo, user_repo, tutor_user):
    user_repo.get_by_id.return_value = tutor_user
    return GetInvitationPreviewUseCase(invitation_repo, user_repo)


class TestGetInvitationPreview:
    async def test_shows_the_tutor_and_the_invitation(
        self, use_case, invitation_repo, make_invitation
    ):
        invitation = make_invitation()
        invitation_repo.get_by_token_hash.return_value = invitation

        preview = await use_case("issued-token")

        invitation_repo.get_by_token_hash.assert_awaited_once_with(hash_token("issued-token"))
        assert preview.invitation == invitation
        assert preview.tutor.full_name == "Iryna Melnyk"

    async def test_an_unknown_token_is_not_found(self, use_case, invitation_repo):
        invitation_repo.get_by_token_hash.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case("unknown")

    async def test_an_old_token_is_unknown_after_a_new_link(
        self, use_case, invitation_repo, make_invitation
    ):
        invitation = make_invitation()
        token = invitation.new_link()
        invitation_repo.get_by_token_hash.side_effect = lambda token_hash: (
            invitation if token_hash == invitation.token_hash else None
        )

        with pytest.raises(ResourceNotFoundError):
            await use_case("issued-token")
        assert (await use_case(token)).invitation == invitation
