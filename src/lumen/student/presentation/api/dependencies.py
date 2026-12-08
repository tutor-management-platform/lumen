from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.core.config import Settings, get_settings
from lumen.core.db.session import get_session, get_uow
from lumen.core.db.uow import UnitOfWork
from lumen.core.email.deps import EmailSenderDep
from lumen.core.schemas.pagination import PageRequest, PageResponse
from lumen.core.usecase import UseCase
from lumen.identity.presentation.api import UserRepositoryDep
from lumen.shared.domain.ids import StudentInvitationId, TutorStudentId, UserId
from lumen.student.application.dto import (
    InvitationPreview,
    InviteStudentCommand,
    IssuedInvitation,
    StudentEntry,
    UpdateStudentCommand,
)
from lumen.student.application.usecases import (
    AcceptInvitationUseCase,
    ActivateStudentUseCase,
    ArchiveStudentUseCase,
    DeclineInvitationUseCase,
    GetInvitationPreviewUseCase,
    GetInvitationsUseCase,
    GetStudentDetailUseCase,
    GetStudentDirectoryUseCase,
    GetTutorStudentIdsByStudentUseCase,
    InviteStudentUseCase,
    ResendInvitationUseCase,
    RevokeInvitationUseCase,
    SendInvitationEmailUseCase,
    UpdateStudentUseCase,
)
from lumen.student.domain.entities import StudentInvitation
from lumen.student.domain.enums import InvitationStatus, StudentStatus
from lumen.student.domain.interfaces.repositories import (
    StudentInvitationRepository,
    TutorStudentRepository,
)
from lumen.student.infrastructure.db.repositories import (
    SqlAlchemyStudentInvitationRepository,
    SqlAlchemyTutorStudentRepository,
)

UowDep = Annotated[UnitOfWork, Depends(get_uow)]
SessionDep = Annotated[AsyncSession, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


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
    settings: SettingsDep,
) -> InviteStudentUseCase:
    return InviteStudentUseCase(
        uow, invitation_repo, tutor_student_repo, user_repo, settings.frontend_url
    )


InviteStudentUseCaseDep = Annotated[
    UseCase[[UserId, InviteStudentCommand], IssuedInvitation],
    Depends(get_invite_student_use_case),
]


def get_resend_invitation_use_case(
    uow: UowDep,
    invitation_repo: InvitationRepositoryDep,
    user_repo: UserRepositoryDep,
    settings: SettingsDep,
) -> ResendInvitationUseCase:
    return ResendInvitationUseCase(uow, invitation_repo, user_repo, settings.frontend_url)


ResendInvitationUseCaseDep = Annotated[
    UseCase[[UserId, StudentInvitationId], IssuedInvitation],
    Depends(get_resend_invitation_use_case),
]


def get_send_invitation_email_use_case(
    uow: UowDep, invitation_repo: InvitationRepositoryDep, email_sender: EmailSenderDep
) -> SendInvitationEmailUseCase:
    return SendInvitationEmailUseCase(uow, invitation_repo, email_sender)


SendInvitationEmailUseCaseDep = Annotated[
    UseCase[[IssuedInvitation], None],
    Depends(get_send_invitation_email_use_case),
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
