from sqlalchemy import CheckConstraint, MetaData, Uuid
from sqlalchemy.orm import DeclarativeBase

from lumen.shared.domain import ids

NAMING_CONVENTION = {
    "ix": "idx_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "chk_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s",
    "pk": "pk_%(table_name)s",
}

ID_TYPES = (
    ids.UserId,
    ids.OAuthConnectionId,
    ids.WorkspaceId,
    ids.WorkspaceMembershipId,
    ids.TutorStudentId,
    ids.HomeworkId,
    ids.HomeworkAttachmentId,
    ids.HomeworkSubmissionId,
    ids.SubmissionAttachmentId,
    ids.LessonId,
    ids.LessonSeriesId,
    ids.MaterialId,
    ids.MaterialCategoryId,
    ids.PaymentId,
    ids.StudentInvitationId,
)


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    type_annotation_map = dict.fromkeys(ID_TYPES, Uuid())


def price_check(column: str) -> CheckConstraint:
    return CheckConstraint(
        f"num_nulls({column}, currency) IN (0, 2) AND {column} >= 0", name=column
    )
