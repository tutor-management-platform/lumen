import pytest

from lumen.core.errors import InvalidStateError, ResourceNotFoundError
from lumen.student.application.invitations import DeclineInvitationUseCase
from lumen.student.domain.invitation import InvitationStatus


@pytest.fixture
def use_case(uow, invitation_repo):
    return DeclineInvitationUseCase(uow, invitation_repo)


class TestDeclineInvitation:
    async def test_declines(self, use_case, invitation_repo, make_invitation, uow):
        invitation = make_invitation()
        invitation_repo.get_by_token_hash.return_value = invitation

        await use_case("issued-token")

        assert invitation.status is InvitationStatus.DECLINED
        invitation_repo.update.assert_awaited_once_with(invitation)
        uow.commit.assert_awaited_once()

    async def test_an_unknown_token_is_not_found(self, use_case, invitation_repo):
        invitation_repo.get_by_token_hash.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case("unknown")

    async def test_an_answered_invitation_cannot_be_declined(
        self, use_case, invitation_repo, make_invitation
    ):
        invitation = make_invitation()
        invitation.revoke()
        invitation_repo.get_by_token_hash.return_value = invitation

        with pytest.raises(InvalidStateError):
            await use_case("issued-token")
