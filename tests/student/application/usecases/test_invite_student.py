import re

import pytest

from lumen.core.errors import InvalidStateError, ResourceAlreadyExistsError
from lumen.shared.domain.mixins import utcnow
from lumen.student.application.dto import InviteStudentCommand
from lumen.student.application.usecases import InviteStudentUseCase
from lumen.student.domain.entities import hash_token
from lumen.student.domain.enums import InvitationStatus

FRONTEND = "http://localhost:5173"


@pytest.fixture
def use_case(uow, invitation_repo, tutor_student_repo, user_repo, tutor_user, student_user):
    user_repo.get_by_id.return_value = tutor_user
    user_repo.get_by_email.return_value = student_user
    return InviteStudentUseCase(uow, invitation_repo, tutor_student_repo, user_repo, FRONTEND)


def token_in(text: str) -> str:
    match = re.search(r"/invitations/([A-Za-z0-9_-]+)", text)
    assert match is not None
    return match.group(1)


class TestInviteStudent:
    async def test_creates_a_pending_invitation_and_returns_its_email(
        self, use_case, invitation_repo, tutor_id
    ):
        issued = await use_case(tutor_id, InviteStudentCommand(email="John@Lumen.io"))

        invitation_repo.create.assert_awaited_once_with(issued.invitation)
        assert issued.invitation.status is InvitationStatus.PENDING
        assert issued.invitation.email == "john@lumen.io"
        assert issued.message.to == "john@lumen.io"
        assert issued.message.subject == "Iryna Melnyk invited you to Lumen"

    async def test_the_email_links_to_the_frontend_with_the_raw_token(self, use_case, tutor_id):
        issued = await use_case(tutor_id, InviteStudentCommand(email="john@lumen.io"))

        assert f"{FRONTEND}/invitations/" in issued.message.text
        assert hash_token(token_in(issued.message.text)) == issued.invitation.token_hash

    async def test_reissues_an_existing_pending_invitation(
        self, use_case, invitation_repo, make_invitation, tutor_id
    ):
        existing = make_invitation()
        invitation_repo.get_pending.return_value = existing

        issued = await use_case(tutor_id, InviteStudentCommand(email="john@lumen.io"))

        invitation_repo.create.assert_not_awaited()
        invitation_repo.update.assert_awaited_once_with(existing)
        assert issued.invitation.token_hash != hash_token("issued-token")

    async def test_reinviting_within_a_minute_is_refused(
        self, use_case, invitation_repo, make_invitation, tutor_id
    ):
        invitation_repo.get_pending.return_value = make_invitation(last_sent_at=utcnow())

        with pytest.raises(InvalidStateError):
            await use_case(tutor_id, InviteStudentCommand(email="john@lumen.io"))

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
        self, use_case, tutor_student_repo, invitation_repo, tutor_id
    ):
        tutor_student_repo.exists.return_value = True

        with pytest.raises(ResourceAlreadyExistsError):
            await use_case(tutor_id, InviteStudentCommand(email="john@lumen.io"))

        invitation_repo.create.assert_not_awaited()

    async def test_commits(self, use_case, uow, tutor_id):
        await use_case(tutor_id, InviteStudentCommand(email="john@lumen.io"))

        uow.commit.assert_awaited_once()
