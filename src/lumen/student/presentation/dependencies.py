from typing import Annotated

from fastapi import Depends

from lumen.core.deps import SessionDep, UowDep
from lumen.core.outbox.deps import OutboxDep
from lumen.identity.presentation import (
    GetUserSummariesUseCaseDep,
    GetUserSummaryByEmailUseCaseDep,
    GetUserSummaryUseCaseDep,
)
from lumen.student.application.invitations import (
    AcceptInvitationUseCase,
    DeclineInvitationUseCase,
    GetInvitationPreviewUseCase,
    GetInvitationsUseCase,
    InviteStudentUseCase,
    RevokeInvitationUseCase,
)
from lumen.student.application.students import (
    ActivateStudentUseCase,
    ArchiveStudentUseCase,
    GetStudentDetailUseCase,
    GetStudentDirectoryUseCase,
    GetStudentSummariesUseCase,
    GetTutorStudentIdsByStudentUseCase,
    UpdateStudentUseCase,
)
from lumen.student.domain.ports import StudentInvitationRepository, TutorStudentRepository
from lumen.student.infrastructure.repositories import (
    SqlAlchemyStudentInvitationRepository,
    SqlAlchemyTutorStudentRepository,
)


def get_tutor_student_repository(session: SessionDep) -> TutorStudentRepository:
    return SqlAlchemyTutorStudentRepository(session)


TutorStudentRepositoryDep = Annotated[TutorStudentRepository, Depends(get_tutor_student_repository)]


def get_student_directory_use_case(
    tutor_student_repo: TutorStudentRepositoryDep,
    get_users: GetUserSummariesUseCaseDep,
) -> GetStudentDirectoryUseCase:
    return GetStudentDirectoryUseCase(tutor_student_repo, get_users)


GetStudentDirectoryUseCaseDep = Annotated[
    GetStudentDirectoryUseCase, Depends(get_student_directory_use_case)
]


def get_student_detail_use_case(
    tutor_student_repo: TutorStudentRepositoryDep,
    get_user: GetUserSummaryUseCaseDep,
) -> GetStudentDetailUseCase:
    return GetStudentDetailUseCase(tutor_student_repo, get_user)


GetStudentDetailUseCaseDep = Annotated[
    GetStudentDetailUseCase, Depends(get_student_detail_use_case)
]


def get_student_summaries_use_case(
    tutor_student_repo: TutorStudentRepositoryDep,
    get_users: GetUserSummariesUseCaseDep,
) -> GetStudentSummariesUseCase:
    return GetStudentSummariesUseCase(tutor_student_repo, get_users)


GetStudentSummariesUseCaseDep = Annotated[
    GetStudentSummariesUseCase, Depends(get_student_summaries_use_case)
]


def get_tutor_student_ids_by_student_use_case(
    tutor_student_repo: TutorStudentRepositoryDep,
) -> GetTutorStudentIdsByStudentUseCase:
    return GetTutorStudentIdsByStudentUseCase(tutor_student_repo)


GetTutorStudentIdsByStudentUseCaseDep = Annotated[
    GetTutorStudentIdsByStudentUseCase, Depends(get_tutor_student_ids_by_student_use_case)
]


def get_update_student_use_case(
    uow: UowDep,
    tutor_student_repo: TutorStudentRepositoryDep,
) -> UpdateStudentUseCase:
    return UpdateStudentUseCase(uow, tutor_student_repo)


UpdateStudentUseCaseDep = Annotated[UpdateStudentUseCase, Depends(get_update_student_use_case)]


def get_archive_student_use_case(
    uow: UowDep,
    tutor_student_repo: TutorStudentRepositoryDep,
) -> ArchiveStudentUseCase:
    return ArchiveStudentUseCase(uow, tutor_student_repo)


ArchiveStudentUseCaseDep = Annotated[ArchiveStudentUseCase, Depends(get_archive_student_use_case)]


def get_activate_student_use_case(
    uow: UowDep,
    tutor_student_repo: TutorStudentRepositoryDep,
) -> ActivateStudentUseCase:
    return ActivateStudentUseCase(uow, tutor_student_repo)


ActivateStudentUseCaseDep = Annotated[
    ActivateStudentUseCase, Depends(get_activate_student_use_case)
]


def get_invitation_repository(session: SessionDep) -> StudentInvitationRepository:
    return SqlAlchemyStudentInvitationRepository(session)


InvitationRepositoryDep = Annotated[StudentInvitationRepository, Depends(get_invitation_repository)]


def get_invite_student_use_case(
    uow: UowDep,
    invitation_repo: InvitationRepositoryDep,
    tutor_student_repo: TutorStudentRepositoryDep,
    get_user_by_email: GetUserSummaryByEmailUseCaseDep,
    outbox: OutboxDep,
) -> InviteStudentUseCase:
    return InviteStudentUseCase(uow, invitation_repo, tutor_student_repo, get_user_by_email, outbox)


InviteStudentUseCaseDep = Annotated[InviteStudentUseCase, Depends(get_invite_student_use_case)]


def get_revoke_invitation_use_case(
    uow: UowDep, invitation_repo: InvitationRepositoryDep
) -> RevokeInvitationUseCase:
    return RevokeInvitationUseCase(uow, invitation_repo)


RevokeInvitationUseCaseDep = Annotated[
    RevokeInvitationUseCase, Depends(get_revoke_invitation_use_case)
]


def get_invitations_use_case(invitation_repo: InvitationRepositoryDep) -> GetInvitationsUseCase:
    return GetInvitationsUseCase(invitation_repo)


GetInvitationsUseCaseDep = Annotated[GetInvitationsUseCase, Depends(get_invitations_use_case)]


def get_invitation_preview_use_case(
    invitation_repo: InvitationRepositoryDep, get_user: GetUserSummaryUseCaseDep
) -> GetInvitationPreviewUseCase:
    return GetInvitationPreviewUseCase(invitation_repo, get_user)


GetInvitationPreviewUseCaseDep = Annotated[
    GetInvitationPreviewUseCase, Depends(get_invitation_preview_use_case)
]


def get_accept_invitation_use_case(
    uow: UowDep,
    invitation_repo: InvitationRepositoryDep,
    tutor_student_repo: TutorStudentRepositoryDep,
    get_user: GetUserSummaryUseCaseDep,
) -> AcceptInvitationUseCase:
    return AcceptInvitationUseCase(uow, invitation_repo, tutor_student_repo, get_user)


AcceptInvitationUseCaseDep = Annotated[
    AcceptInvitationUseCase, Depends(get_accept_invitation_use_case)
]


def get_decline_invitation_use_case(
    uow: UowDep, invitation_repo: InvitationRepositoryDep
) -> DeclineInvitationUseCase:
    return DeclineInvitationUseCase(uow, invitation_repo)


DeclineInvitationUseCaseDep = Annotated[
    DeclineInvitationUseCase, Depends(get_decline_invitation_use_case)
]
