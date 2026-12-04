from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Query, Request, status

from lumen.core.deps import PageRequestDep
from lumen.core.ratelimit.decorators import limit
from lumen.core.schemas.pagination import PageResponse
from lumen.identity.presentation.api import CurrentStudentId, CurrentTutorId, user_rate_limit_key
from lumen.shared.domain.ids import StudentInvitationId
from lumen.student.domain.enums import InvitationStatus
from lumen.student.presentation.api.dependencies import (
    AcceptInvitationUseCaseDep,
    DeclineInvitationUseCaseDep,
    InvitationPreviewUseCaseDep,
    InvitationsUseCaseDep,
    InviteStudentUseCaseDep,
    ResendInvitationUseCaseDep,
    RevokeInvitationUseCaseDep,
    SendInvitationEmailUseCaseDep,
)
from lumen.student.presentation.api.schemas import (
    InvitationPreviewResponse,
    InvitationResponse,
    InviteStudentRequest,
    StudentResponse,
)

tutor_router = APIRouter(prefix="/students/invitations", tags=["students"])
public_router = APIRouter(prefix="/invitations", tags=["invitations"])


@tutor_router.post("", status_code=status.HTTP_202_ACCEPTED)
@limit(requests=30, window=timedelta(hours=1), key=user_rate_limit_key)
async def invite_student(
    request: Request,
    body: InviteStudentRequest,
    tutor_id: CurrentTutorId,
    use_case: InviteStudentUseCaseDep,
    send_email: SendInvitationEmailUseCaseDep,
    background_tasks: BackgroundTasks,
) -> InvitationResponse:
    issued = await use_case(tutor_id, body.to_command())
    background_tasks.add_task(send_email, issued)
    return InvitationResponse.of(issued.invitation)


@tutor_router.get("")
async def get_invitations(
    tutor_id: CurrentTutorId,
    page_request: PageRequestDep,
    use_case: InvitationsUseCaseDep,
    status_filter: Annotated[InvitationStatus, Query(alias="status")] = InvitationStatus.PENDING,
) -> PageResponse[InvitationResponse]:
    page = await use_case(tutor_id, status_filter, page_request)
    return PageResponse.of(
        [InvitationResponse.of(invitation) for invitation in page.content],
        page_request,
        page.total_elements,
    )


@tutor_router.post("/{invitation_id}/resend", status_code=status.HTTP_202_ACCEPTED)
@limit(requests=30, window=timedelta(hours=1), key=user_rate_limit_key)
async def resend_invitation(
    request: Request,
    invitation_id: StudentInvitationId,
    tutor_id: CurrentTutorId,
    use_case: ResendInvitationUseCaseDep,
    send_email: SendInvitationEmailUseCaseDep,
    background_tasks: BackgroundTasks,
) -> InvitationResponse:
    issued = await use_case(tutor_id, invitation_id)
    background_tasks.add_task(send_email, issued)
    return InvitationResponse.of(issued.invitation)


@tutor_router.delete("/{invitation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_invitation(
    invitation_id: StudentInvitationId,
    tutor_id: CurrentTutorId,
    use_case: RevokeInvitationUseCaseDep,
) -> None:
    await use_case(tutor_id, invitation_id)


@public_router.get("/{token}")
@limit(requests=30, window=timedelta(minutes=1))
async def get_invitation_preview(
    request: Request, token: str, use_case: InvitationPreviewUseCaseDep
) -> InvitationPreviewResponse:
    return InvitationPreviewResponse.of(await use_case(token))


@public_router.post("/{token}/accept", status_code=status.HTTP_201_CREATED)
@limit(requests=30, window=timedelta(minutes=1))
async def accept_invitation(
    request: Request,
    token: str,
    student_id: CurrentStudentId,
    use_case: AcceptInvitationUseCaseDep,
) -> StudentResponse:
    return StudentResponse.of(await use_case(student_id, token))


@public_router.post("/{token}/decline", status_code=status.HTTP_204_NO_CONTENT)
@limit(requests=30, window=timedelta(minutes=1))
async def decline_invitation(
    request: Request, token: str, use_case: DeclineInvitationUseCaseDep
) -> None:
    await use_case(token)
