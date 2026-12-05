from uuid import uuid4

import pytest

from lumen.core.errors import InvalidStateError, ResourceNotFoundError
from lumen.shared.domain.ids import UserId
from lumen.shared.domain.mixins import utcnow
from lumen.student.application.usecases import ResendInvitationUseCase
from lumen.student.domain.entities import hash_token


@pytest.fixture
def use_case(uow, invitation_repo, user_repo, tutor_user):
    user_repo.get_by_id.return_value = tutor_user
    return ResendInvitationUseCase(uow, invitation_repo, user_repo, "http://localhost:5173")


class TestResendInvitation:
    async def test_reissues_and_returns_a_new_email(
        self, use_case, invitation_repo, make_invitation, uow, tutor_id
    ):
        invitation = make_invitation()
        invitation_repo.get_by_id.return_value = invitation

        issued = await use_case(tutor_id, invitation.id)

        assert issued.invitation.token_hash != hash_token("issued-token")
        assert issued.message.to == "john@lumen.io"
        invitation_repo.update.assert_awaited_once_with(invitation)
        uow.commit.assert_awaited_once()

    async def test_another_tutors_invitation_is_not_found(
        self, use_case, invitation_repo, make_invitation, tutor_id
    ):
        invitation = make_invitation(tutor_id=UserId(uuid4()))
        invitation_repo.get_by_id.return_value = invitation

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, invitation.id)

    async def test_refused_within_the_cooldown(
        self, use_case, invitation_repo, make_invitation, tutor_id
    ):
        invitation = make_invitation(last_sent_at=utcnow())
        invitation_repo.get_by_id.return_value = invitation

        with pytest.raises(InvalidStateError):
            await use_case(tutor_id, invitation.id)
