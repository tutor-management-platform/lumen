from unittest.mock import Mock

import pytest

from lumen.core.errors import InvalidStateError, ResourceAlreadyExistsError
from lumen.shared.domain.mixins import utcnow
from lumen.student.application.dto import InviteStudentCommand, SendInvitationEmail
from lumen.student.application.usecases import InviteStudentUseCase
from lumen.student.domain.entities import hash_token
from lumen.student.domain.enums import InvitationStatus


@pytest.fixture
def use_case(uow, invitation_repo, tutor_student_repo, user_repo, outbox):
    return InviteStudentUseCase(uow, invitation_repo, tutor_student_repo, user_repo, outbox)


class TestInviteStudent:
    async def test_creates_a_pending_invitation(self, use_case, invitation_repo, tutor_id):
        invitation = await use_case(tutor_id, InviteStudentCommand(email="John@Lumen.io"))

        invitation_repo.create.assert_awaited_once_with(invitation)
        assert invitation.status is InvitationStatus.PENDING
        assert invitation.email == "john@lumen.io"

    async def test_queues_the_email_before_committing(self, use_case, uow, outbox, tutor_id):
        order = Mock()
        order.attach_mock(outbox.enqueue, "enqueue")
        order.attach_mock(uow.commit, "commit")

        invitation = await use_case(tutor_id, InviteStudentCommand(email="john@lumen.io"))

        outbox.enqueue.assert_awaited_once_with(invitation.id, SendInvitationEmail())
        assert [name for name, *_ in order.mock_calls] == ["enqueue", "commit"]

    async def test_renews_and_requeues_a_failed_invitation(
        self, use_case, invitation_repo, outbox, make_invitation, tutor_id
    ):
        existing = make_invitation(send_failed_at=utcnow())
        invitation_repo.get_pending.return_value = existing

        invitation = await use_case(tutor_id, InviteStudentCommand(email="john@lumen.io"))

        invitation_repo.create.assert_not_awaited()
        invitation_repo.update.assert_awaited_once_with(existing)
        outbox.enqueue.assert_awaited_once_with(existing.id, SendInvitationEmail())
        assert invitation.send_failed_at is None
        assert invitation.token_hash != hash_token("issued-token")

    @pytest.mark.parametrize("delivery", [{}, {"last_sent_at": utcnow()}], ids=["queued", "sent"])
    async def test_reinviting_while_the_email_is_on_its_way_conflicts(
        self, use_case, invitation_repo, outbox, uow, make_invitation, tutor_id, delivery
    ):
        invitation_repo.get_pending.return_value = make_invitation(**delivery)

        with pytest.raises(InvalidStateError, match="already on its way"):
            await use_case(tutor_id, InviteStudentCommand(email="john@lumen.io"))

        outbox.enqueue.assert_not_awaited()
        uow.commit.assert_not_awaited()

    async def test_an_unknown_address_is_invited_all_the_same(
        self, use_case, user_repo, invitation_repo, tutor_id
    ):
        user_repo.get_by_email.return_value = None

        await use_case(tutor_id, InviteStudentCommand(email="nobody@lumen.io"))

        invitation_repo.create.assert_awaited_once()

    async def test_a_tutor_address_is_invited_all_the_same(
        self, use_case, user_repo, tutor_user, invitation_repo, tutor_id
    ):
        user_repo.get_by_email.return_value = tutor_user

        await use_case(tutor_id, InviteStudentCommand(email="iryna@lumen.io"))

        invitation_repo.create.assert_awaited_once()

    async def test_refuses_a_student_already_in_the_roster(
        self, use_case, tutor_student_repo, invitation_repo, outbox, tutor_id
    ):
        tutor_student_repo.exists.return_value = True

        with pytest.raises(ResourceAlreadyExistsError):
            await use_case(tutor_id, InviteStudentCommand(email="john@lumen.io"))

        invitation_repo.create.assert_not_awaited()
        outbox.enqueue.assert_not_awaited()
