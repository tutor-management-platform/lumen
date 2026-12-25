from datetime import timedelta

import pytest

from lumen.core.errors import (
    AccessDeniedError,
    InvalidStateError,
    ResourceAlreadyExistsError,
    ResourceNotFoundError,
)
from lumen.shared.domain.mixins import utcnow
from lumen.student.application.invitations import AcceptInvitationUseCase
from lumen.student.domain.invitation import InvitationStatus
from lumen.student.domain.student import StudentStatus


@pytest.fixture
def use_case(uow, invitation_repo, tutor_student_repo, user_repo):
    return AcceptInvitationUseCase(uow, invitation_repo, tutor_student_repo, user_repo)


@pytest.fixture
def pending(invitation_repo, make_invitation):
    invitation = make_invitation()
    invitation_repo.get_by_token_hash.return_value = invitation
    return invitation


class TestAcceptInvitation:
    async def test_adds_the_student_to_the_roster(
        self, use_case, pending, tutor_student_repo, invitation_repo, uow, student_id, tutor_id
    ):
        entry = await use_case(student_id, "issued-token")

        assert pending.status is InvitationStatus.ACCEPTED
        invitation_repo.update.assert_awaited_once_with(pending)
        tutor_student_repo.create.assert_awaited_once_with(entry.entry)
        assert entry.entry.tutor_id == tutor_id
        assert entry.entry.student_id == student_id
        assert entry.entry.status is StudentStatus.ACTIVE
        assert entry.student.email == "john@lumen.io"
        uow.commit.assert_awaited_once()

    async def test_accepts_regardless_of_the_address_case(
        self, use_case, invitation_repo, make_invitation, user_repo, make_student, student_id
    ):
        invitation_repo.get_by_token_hash.return_value = make_invitation(email="John@Lumen.IO")
        user_repo.get_by_id.return_value = make_student(id=student_id, email="john@lumen.io")

        entry = await use_case(student_id, "issued-token")

        assert entry.entry.student_id == student_id

    async def test_another_address_is_denied(
        self, use_case, pending, user_repo, make_student, student_id, tutor_student_repo
    ):
        user_repo.get_by_id.return_value = make_student(id=student_id, email="eve@lumen.io")

        with pytest.raises(AccessDeniedError):
            await use_case(student_id, "issued-token")

        tutor_student_repo.create.assert_not_awaited()

    async def test_an_unknown_token_is_not_found(
        self, use_case, invitation_repo, tutor_student_repo, uow, student_id
    ):
        invitation_repo.get_by_token_hash.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(student_id, "unknown")

        tutor_student_repo.create.assert_not_awaited()
        uow.commit.assert_not_awaited()

    async def test_an_expired_invitation_is_refused(
        self, use_case, invitation_repo, make_invitation, tutor_student_repo, uow, student_id
    ):
        invitation_repo.get_by_token_hash.return_value = make_invitation(
            expires_at=utcnow() - timedelta(seconds=1)
        )

        with pytest.raises(InvalidStateError):
            await use_case(student_id, "issued-token")

        tutor_student_repo.create.assert_not_awaited()
        uow.commit.assert_not_awaited()

    async def test_a_student_already_in_the_roster_is_refused_and_the_invitation_stays_open(
        self, use_case, pending, tutor_student_repo, student_id
    ):
        tutor_student_repo.exists.return_value = True

        with pytest.raises(ResourceAlreadyExistsError):
            await use_case(student_id, "issued-token")

        assert pending.status is InvitationStatus.PENDING
