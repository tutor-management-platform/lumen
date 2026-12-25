from lumen.core.schemas.pagination import PageRequest
from lumen.student.application.invitations import GetInvitationsUseCase
from lumen.student.domain.invitation import InvitationStatus


async def test_pages_the_tutors_invitations(invitation_repo, make_invitation, tutor_id):
    invitations = [make_invitation(), make_invitation(email="other@lumen.io")]
    invitation_repo.count_by_tutor.return_value = 7
    invitation_repo.list_by_tutor.return_value = invitations

    page = await GetInvitationsUseCase(invitation_repo)(
        tutor_id, InvitationStatus.PENDING, PageRequest(page=1, size=2)
    )

    assert page.content == invitations
    assert page.total_elements == 7
    invitation_repo.list_by_tutor.assert_awaited_once_with(tutor_id, InvitationStatus.PENDING, 2, 2)
