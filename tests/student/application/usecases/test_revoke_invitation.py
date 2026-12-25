from uuid import uuid4

import pytest

from lumen.core.errors import InvalidStateError, ResourceNotFoundError
from lumen.shared.domain.ids import UserId
from lumen.student.application.invitations import RevokeInvitationUseCase
from lumen.student.domain.invitation import InvitationStatus


@pytest.fixture
def use_case(uow, invitation_repo):
    return RevokeInvitationUseCase(uow, invitation_repo)


class TestRevokeInvitation:
    async def test_revokes(self, use_case, invitation_repo, make_invitation, uow, tutor_id):
        invitation = make_invitation()
        invitation_repo.get_by_id.return_value = invitation

        await use_case(tutor_id, invitation.id)

        assert invitation.status is InvitationStatus.REVOKED
        invitation_repo.update.assert_awaited_once_with(invitation)
        uow.commit.assert_awaited_once()

    @pytest.mark.parametrize("owner", ["missing", "foreign"])
    async def test_hides_an_invitation_that_is_missing_or_foreign(
        self, use_case, invitation_repo, make_invitation, uow, tutor_id, owner
    ):
        invitation_repo.get_by_id.return_value = (
            None if owner == "missing" else make_invitation(tutor_id=UserId(uuid4()))
        )

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, uuid4())

        invitation_repo.update.assert_not_awaited()
        uow.commit.assert_not_awaited()

    async def test_an_answered_invitation_cannot_be_revoked(
        self, use_case, invitation_repo, make_invitation, tutor_id
    ):
        invitation = make_invitation()
        invitation.decline()
        invitation_repo.get_by_id.return_value = invitation

        with pytest.raises(InvalidStateError):
            await use_case(tutor_id, invitation.id)
