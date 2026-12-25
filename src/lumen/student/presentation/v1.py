from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Query, Request, status

from lumen.core.deps import PageRequestDep
from lumen.core.ratelimit.decorators import limit
from lumen.core.schemas.pagination import PageResponse
from lumen.identity.presentation.api import CurrentStudentId, CurrentTutorId, user_rate_limit_key
from lumen.shared.domain.ids import StudentInvitationId, TutorStudentId
from lumen.student.domain.invitation import InvitationStatus
from lumen.student.domain.student import StudentStatus
from lumen.student.presentation.dependencies import (
    AcceptInvitationUseCaseDep,
    ActivateStudentUseCaseDep,
    ArchiveStudentUseCaseDep,
    DeclineInvitationUseCaseDep,
    InvitationPreviewUseCaseDep,
    InvitationsUseCaseDep,
    InviteStudentUseCaseDep,
    RevokeInvitationUseCaseDep,
    StudentDetailUseCaseDep,
    StudentDirectoryUseCaseDep,
    UpdateStudentUseCaseDep,
)
from lumen.student.presentation.schemas import (
    InvitationPreviewResponse,
    InvitationResponse,
    InviteStudentRequest,
    StudentResponse,
    UpdateStudentRequest,
)

tutor_router = APIRouter(prefix="/students/invitations", tags=["students"])


@tutor_router.post("", status_code=status.HTTP_202_ACCEPTED)
@limit(requests=30, window=timedelta(hours=1), key=user_rate_limit_key)
async def invite_student(
    request: Request,
    body: InviteStudentRequest,
    tutor_id: CurrentTutorId,
    use_case: InviteStudentUseCaseDep,
) -> InvitationResponse:
    return InvitationResponse.of(await use_case(tutor_id, body.to_command()))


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


@tutor_router.delete("/{invitation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_invitation(
    invitation_id: StudentInvitationId,
    tutor_id: CurrentTutorId,
    use_case: RevokeInvitationUseCaseDep,
) -> None:
    await use_case(tutor_id, invitation_id)


public_router = APIRouter(prefix="/invitations", tags=["invitations"])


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


student_router = APIRouter(prefix="/students", tags=["students"])


@student_router.get("")
async def get_students(
    tutor_id: CurrentTutorId,
    page_request: PageRequestDep,
    use_case: StudentDirectoryUseCaseDep,
    status_filter: Annotated[StudentStatus | None, Query(alias="status")] = None,
) -> PageResponse[StudentResponse]:
    page = await use_case(tutor_id, status_filter, page_request)
    return PageResponse.of(
        [StudentResponse.of(item) for item in page.content], page_request, page.total_elements
    )


@student_router.get("/{tutor_student_id}")
async def get_student(
    tutor_student_id: TutorStudentId,
    tutor_id: CurrentTutorId,
    use_case: StudentDetailUseCaseDep,
) -> StudentResponse:
    return StudentResponse.of(await use_case(tutor_id, tutor_student_id))


@student_router.patch("/{tutor_student_id}", status_code=status.HTTP_204_NO_CONTENT)
async def update_student(
    tutor_student_id: TutorStudentId,
    request: UpdateStudentRequest,
    tutor_id: CurrentTutorId,
    use_case: UpdateStudentUseCaseDep,
) -> None:
    await use_case(tutor_id, tutor_student_id, request.to_command())


@student_router.patch("/{tutor_student_id}/archive", status_code=status.HTTP_204_NO_CONTENT)
async def archive_student(
    tutor_student_id: TutorStudentId,
    tutor_id: CurrentTutorId,
    use_case: ArchiveStudentUseCaseDep,
) -> None:
    await use_case(tutor_id, tutor_student_id)


@student_router.patch("/{tutor_student_id}/activate", status_code=status.HTTP_204_NO_CONTENT)
async def activate_student(
    tutor_student_id: TutorStudentId,
    tutor_id: CurrentTutorId,
    use_case: ActivateStudentUseCaseDep,
) -> None:
    await use_case(tutor_id, tutor_student_id)


router = APIRouter()
router.include_router(tutor_router)
router.include_router(public_router)
router.include_router(student_router)
