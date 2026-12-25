from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.core.db.session import get_session, get_uow
from lumen.core.db.uow import UnitOfWork
from lumen.core.outbox.deps import OutboxDep
from lumen.core.schemas.pagination import PageResponse
from lumen.core.usecase import UseCase
from lumen.identity.presentation import UserRepositoryDep
from lumen.shared.domain.ids import StudentInvitationId, TutorStudentId, UserId
from lumen.shared.pagination import PageRequest
from lumen.student.application.invitations import (
    AcceptInvitationUseCase,
    DeclineInvitationUseCase,
    GetInvitationPreviewUseCase,
    GetInvitationsUseCase,
    InvitationPreview,
    InviteStudentCommand,
    InviteStudentUseCase,
    RevokeInvitationUseCase,
)
from lumen.student.application.students import (
    ActivateStudentUseCase,
    ArchiveStudentUseCase,
    GetStudentDetailUseCase,
    GetStudentDirectoryUseCase,
    GetTutorStudentIdsByStudentUseCase,
    StudentEntry,
    UpdateStudentCommand,
    UpdateStudentUseCase,
)
from lumen.student.domain.invitation import InvitationStatus, StudentInvitation
from lumen.student.domain.ports import StudentInvitationRepository, TutorStudentRepository
from lumen.student.domain.student import StudentStatus
from lumen.student.infrastructure.repositories import (
    SqlAlchemyStudentInvitationRepository,
    SqlAlchemyTutorStudentRepository,
)

UowDep = Annotated[UnitOfWork, Depends(get_uow)]
SessionDep = Annotated[AsyncSession, Depends(get_session)]


def get_tutor_student_repository(session: SessionDep) -> TutorStudentRepository:
    return SqlAlchemyTutorStudentRepository(session)


TutorStudentRepositoryDep = Annotated[TutorStudentRepository, Depends(get_tutor_student_repository)]


def get_student_directory_use_case(
    tutor_student_repo: TutorStudentRepositoryDep,
    user_repo: UserRepositoryDep,
) -> GetStudentDirectoryUseCase:
    return GetStudentDirectoryUseCase(tutor_student_repo, user_repo)


StudentDirectoryUseCaseDep = Annotated[
    UseCase[[UserId, StudentStatus | None, PageRequest], PageResponse[StudentEntry]],
    Depends(get_student_directory_use_case),
]


def get_student_detail_use_case(
    tutor_student_repo: TutorStudentRepositoryDep,
    user_repo: UserRepositoryDep,
) -> GetStudentDetailUseCase:
    return GetStudentDetailUseCase(tutor_student_repo, user_repo)


StudentDetailUseCaseDep = Annotated[
    UseCase[[UserId, TutorStudentId], StudentEntry],
    Depends(get_student_detail_use_case),
]


def get_tutor_student_ids_by_student_use_case(
    tutor_student_repo: TutorStudentRepositoryDep,
) -> GetTutorStudentIdsByStudentUseCase:
    return GetTutorStudentIdsByStudentUseCase(tutor_student_repo)


GetTutorStudentIdsByStudentUseCaseDep = Annotated[
    UseCase[[UserId], list[TutorStudentId]],
    Depends(get_tutor_student_ids_by_student_use_case),
]


def get_update_student_use_case(
    uow: UowDep,
    tutor_student_repo: TutorStudentRepositoryDep,
) -> UpdateStudentUseCase:
    return UpdateStudentUseCase(uow, tutor_student_repo)


UpdateStudentUseCaseDep = Annotated[
    UseCase[[UserId, TutorStudentId, UpdateStudentCommand], None],
    Depends(get_update_student_use_case),
]


def get_archive_student_use_case(
    uow: UowDep,
    tutor_student_repo: TutorStudentRepositoryDep,
) -> ArchiveStudentUseCase:
    return ArchiveStudentUseCase(uow, tutor_student_repo)


ArchiveStudentUseCaseDep = Annotated[
    UseCase[[UserId, TutorStudentId], None],
    Depends(get_archive_student_use_case),
]


def get_activate_student_use_case(
    uow: UowDep,
    tutor_student_repo: TutorStudentRepositoryDep,
) -> ActivateStudentUseCase:
    return ActivateStudentUseCase(uow, tutor_student_repo)


ActivateStudentUseCaseDep = Annotated[
    UseCase[[UserId, TutorStudentId], None],
    Depends(get_activate_student_use_case),
]


def get_invitation_repository(session: SessionDep) -> StudentInvitationRepository:
    return SqlAlchemyStudentInvitationRepository(session)


InvitationRepositoryDep = Annotated[StudentInvitationRepository, Depends(get_invitation_repository)]


def get_invite_student_use_case(
    uow: UowDep,
    invitation_repo: InvitationRepositoryDep,
    tutor_student_repo: TutorStudentRepositoryDep,
    user_repo: UserRepositoryDep,
    outbox: OutboxDep,
) -> InviteStudentUseCase:
    return InviteStudentUseCase(uow, invitation_repo, tutor_student_repo, user_repo, outbox)


InviteStudentUseCaseDep = Annotated[
    UseCase[[UserId, InviteStudentCommand], StudentInvitation],
    Depends(get_invite_student_use_case),
]


def get_revoke_invitation_use_case(
    uow: UowDep, invitation_repo: InvitationRepositoryDep
) -> RevokeInvitationUseCase:
    return RevokeInvitationUseCase(uow, invitation_repo)


RevokeInvitationUseCaseDep = Annotated[
    UseCase[[UserId, StudentInvitationId], None],
    Depends(get_revoke_invitation_use_case),
]


def get_invitations_use_case(invitation_repo: InvitationRepositoryDep) -> GetInvitationsUseCase:
    return GetInvitationsUseCase(invitation_repo)


InvitationsUseCaseDep = Annotated[
    UseCase[[UserId, InvitationStatus | None, PageRequest], PageResponse[StudentInvitation]],
    Depends(get_invitations_use_case),
]


def get_invitation_preview_use_case(
    invitation_repo: InvitationRepositoryDep, user_repo: UserRepositoryDep
) -> GetInvitationPreviewUseCase:
    return GetInvitationPreviewUseCase(invitation_repo, user_repo)


InvitationPreviewUseCaseDep = Annotated[
    UseCase[[str], InvitationPreview],
    Depends(get_invitation_preview_use_case),
]


def get_accept_invitation_use_case(
    uow: UowDep,
    invitation_repo: InvitationRepositoryDep,
    tutor_student_repo: TutorStudentRepositoryDep,
    user_repo: UserRepositoryDep,
) -> AcceptInvitationUseCase:
    return AcceptInvitationUseCase(uow, invitation_repo, tutor_student_repo, user_repo)


AcceptInvitationUseCaseDep = Annotated[
    UseCase[[UserId, str], StudentEntry],
    Depends(get_accept_invitation_use_case),
]


def get_decline_invitation_use_case(
    uow: UowDep, invitation_repo: InvitationRepositoryDep
) -> DeclineInvitationUseCase:
    return DeclineInvitationUseCase(uow, invitation_repo)


DeclineInvitationUseCaseDep = Annotated[
    UseCase[[str], None],
    Depends(get_decline_invitation_use_case),
]
