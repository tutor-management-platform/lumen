from decimal import Decimal
from typing import Self

from pydantic import MISSING, Field, model_validator

from lumen.core.schemas.base import BaseSchema, UtcTimestamp
from lumen.shared.domain.ids import (
    MaterialCategoryId,
    MaterialId,
    TutorStudentId,
    UserId,
    WorkspaceId,
    WorkspaceMembershipId,
)
from lumen.shared.domain.value_objects import CurrencyCode, Email, Money, MoneyAmount
from lumen.workspace.application.materials import WorkspaceMaterialEntry
from lumen.workspace.application.members import WorkspaceMember
from lumen.workspace.application.workspaces import (
    CreateWorkspaceCommand,
    StudentWorkspace,
    UpdateWorkspaceCommand,
)
from lumen.workspace.domain.workspace import MAX_NAME_LENGTH, Workspace, WorkspaceStatus


class CreateWorkspaceRequest(BaseSchema):
    name: str = Field(min_length=1, max_length=MAX_NAME_LENGTH)
    description: str | None = None
    lesson_price: MoneyAmount | None = None
    currency: CurrencyCode | None = None

    @model_validator(mode="after")
    def _check_price_is_complete(self) -> Self:
        if (self.lesson_price is None) != (self.currency is None):
            raise ValueError("lessonPrice and currency must be given together")
        return self

    def to_command(self) -> CreateWorkspaceCommand:
        return CreateWorkspaceCommand(
            name=self.name,
            description=self.description,
            lesson_price=Money.of(self.lesson_price, self.currency),
        )


class UpdateWorkspaceRequest(BaseSchema):
    name: str | MISSING = Field(default=MISSING, min_length=1, max_length=MAX_NAME_LENGTH)
    description: str | MISSING | None = MISSING
    lesson_price: MoneyAmount | MISSING | None = MISSING
    currency: CurrencyCode | MISSING | None = MISSING

    @model_validator(mode="after")
    def _check_price_is_complete(self) -> Self:
        half_sent = (self.lesson_price is MISSING) != (self.currency is MISSING)
        if half_sent or (self.lesson_price is None) != (self.currency is None):
            raise ValueError("lessonPrice and currency must be given together")
        return self

    def to_command(self) -> UpdateWorkspaceCommand:
        return UpdateWorkspaceCommand(
            name=self.name,
            description=self.description,
            lesson_price=MISSING
            if self.lesson_price is MISSING or self.currency is MISSING
            else Money.of(self.lesson_price, self.currency),
        )


class AddWorkspaceMemberRequest(BaseSchema):
    tutor_student_id: TutorStudentId


class WorkspaceResponse(BaseSchema):
    id: WorkspaceId
    tutor_id: UserId
    name: str
    description: str | None
    lesson_price: Decimal | None
    currency: str | None
    status: WorkspaceStatus
    created_at: UtcTimestamp
    updated_at: UtcTimestamp

    @classmethod
    def of(cls, workspace: Workspace) -> Self:
        price = workspace.lesson_price
        return cls(
            id=workspace.id,
            tutor_id=workspace.tutor_id,
            name=workspace.name,
            description=workspace.description,
            lesson_price=price.amount if price else None,
            currency=price.currency if price else None,
            status=workspace.status,
            created_at=workspace.created_at,
            updated_at=workspace.updated_at,
        )


class WorkspaceSummaryResponse(BaseSchema):
    id: WorkspaceId
    name: str
    description: str | None
    status: WorkspaceStatus


class WorkspaceTutorResponse(BaseSchema):
    id: UserId
    full_name: str


class WorkspaceCoMemberResponse(BaseSchema):
    full_name: str
    email: Email


class StudentWorkspaceResponse(BaseSchema):
    id: WorkspaceId
    name: str
    description: str | None
    status: WorkspaceStatus
    tutor: WorkspaceTutorResponse
    members: list[WorkspaceCoMemberResponse]

    @classmethod
    def of(cls, view: StudentWorkspace) -> Self:
        workspace = view.workspace
        return cls(
            id=workspace.id,
            name=workspace.name,
            description=workspace.description,
            status=workspace.status,
            tutor=WorkspaceTutorResponse(id=view.tutor.id, full_name=view.tutor.full_name),
            members=[
                WorkspaceCoMemberResponse(full_name=member.full_name, email=member.email)
                for member in view.members
            ],
        )


class WorkspaceMemberResponse(BaseSchema):
    id: WorkspaceMembershipId
    tutor_student_id: TutorStudentId
    student_id: UserId
    full_name: str
    email: Email
    added_at: UtcTimestamp

    @classmethod
    def of(cls, member: WorkspaceMember) -> Self:
        return cls(
            id=member.membership.id,
            tutor_student_id=member.membership.tutor_student_id,
            student_id=member.student.id,
            full_name=member.student.full_name,
            email=member.student.email,
            added_at=member.membership.added_at,
        )


class AttachWorkspaceMaterialRequest(BaseSchema):
    material_id: MaterialId


class WorkspaceMaterialResponse(BaseSchema):
    id: MaterialId
    title: str
    description: str | None
    file_name: str
    mime_type: str
    file_size_bytes: int
    category_id: MaterialCategoryId | None
    created_at: UtcTimestamp
    attached_at: UtcTimestamp

    @classmethod
    def of(cls, entry: WorkspaceMaterialEntry) -> Self:
        material = entry.material
        return cls(
            id=material.id,
            title=material.title,
            description=material.description,
            file_name=material.file_name,
            mime_type=material.mime_type,
            file_size_bytes=material.file_size_bytes,
            category_id=material.category_id,
            created_at=material.created_at,
            attached_at=entry.attached_at,
        )
