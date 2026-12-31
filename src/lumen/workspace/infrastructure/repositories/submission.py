from sqlalchemy import delete, exists, func, insert, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.shared.domain.ids import (
    HomeworkId,
    HomeworkSubmissionId,
    SubmissionAttachmentId,
    TutorStudentId,
    WorkspaceId,
)
from lumen.workspace.domain.ports import HomeworkSubmissionRepository
from lumen.workspace.domain.submission import (
    HomeworkSubmission,
    SubmissionAttachment,
    SubmissionStatus,
)
from lumen.workspace.infrastructure.models import (
    HomeworkModel,
    HomeworkSubmissionModel,
    SubmissionAttachmentModel,
)


class SqlAlchemyHomeworkSubmissionRepository(HomeworkSubmissionRepository):
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_or_get(self, submission: HomeworkSubmission) -> HomeworkSubmission:
        await self.session.execute(
            pg_insert(HomeworkSubmissionModel)
            .values(**submission.model_dump())
            .on_conflict_do_nothing(index_elements=["homework_id", "tutor_student_id"])
        )
        model = (
            await self.session.execute(
                select(HomeworkSubmissionModel)
                .where(
                    HomeworkSubmissionModel.homework_id == submission.homework_id,
                    HomeworkSubmissionModel.tutor_student_id == submission.tutor_student_id,
                )
                .with_for_update()
            )
        ).scalar_one()
        return HomeworkSubmission.model_validate(model)

    async def update(self, submission: HomeworkSubmission) -> None:
        values = submission.model_dump(
            exclude={"id", "homework_id", "tutor_student_id", "created_at"}
        )
        await self.session.execute(
            update(HomeworkSubmissionModel)
            .where(HomeworkSubmissionModel.id == submission.id)
            .values(**values)
        )

    async def get(
        self,
        homework_id: HomeworkId,
        tutor_student_id: TutorStudentId,
        *,
        for_update: bool = False,
    ) -> HomeworkSubmission | None:
        statement = select(HomeworkSubmissionModel).where(
            HomeworkSubmissionModel.homework_id == homework_id,
            HomeworkSubmissionModel.tutor_student_id == tutor_student_id,
        )
        if for_update:
            statement = statement.with_for_update().execution_options(populate_existing=True)
        model = (await self.session.execute(statement)).scalar_one_or_none()
        return HomeworkSubmission.model_validate(model) if model else None

    async def get_submitted(
        self,
        homework_id: HomeworkId,
        submission_id: HomeworkSubmissionId,
        *,
        for_update: bool = False,
    ) -> HomeworkSubmission | None:
        statement = select(HomeworkSubmissionModel).where(
            HomeworkSubmissionModel.homework_id == homework_id,
            HomeworkSubmissionModel.id == submission_id,
            HomeworkSubmissionModel.status != SubmissionStatus.DRAFT,
        )
        if for_update:
            statement = statement.with_for_update().execution_options(populate_existing=True)
        model = (await self.session.execute(statement)).scalar_one_or_none()
        return HomeworkSubmission.model_validate(model) if model else None

    async def list_submitted(self, homework_id: HomeworkId) -> list[HomeworkSubmission]:
        models = (
            await self.session.execute(
                select(HomeworkSubmissionModel)
                .where(
                    HomeworkSubmissionModel.homework_id == homework_id,
                    HomeworkSubmissionModel.status != SubmissionStatus.DRAFT,
                )
                .order_by(HomeworkSubmissionModel.submitted_at, HomeworkSubmissionModel.id)
            )
        ).scalars()
        return [HomeworkSubmission.model_validate(model) for model in models]

    async def count_submitted(self, workspace_id: WorkspaceId) -> int:
        found = await self.session.execute(
            select(func.count())
            .select_from(HomeworkSubmissionModel)
            .join(HomeworkModel, HomeworkModel.id == HomeworkSubmissionModel.homework_id)
            .where(
                HomeworkModel.workspace_id == workspace_id,
                HomeworkSubmissionModel.status != SubmissionStatus.DRAFT,
            )
        )
        return found.scalar_one()

    async def add_attachment(self, attachment: SubmissionAttachment) -> None:
        await self.session.execute(
            insert(SubmissionAttachmentModel).values(**attachment.model_dump())
        )

    async def get_attachment(
        self, submission_id: HomeworkSubmissionId, attachment_id: SubmissionAttachmentId
    ) -> SubmissionAttachment | None:
        model = (
            await self.session.execute(
                select(SubmissionAttachmentModel).where(
                    SubmissionAttachmentModel.submission_id == submission_id,
                    SubmissionAttachmentModel.id == attachment_id,
                )
            )
        ).scalar_one_or_none()
        return SubmissionAttachment.model_validate(model) if model else None

    async def list_attachments(
        self, submission_id: HomeworkSubmissionId
    ) -> list[SubmissionAttachment]:
        models = (
            await self.session.execute(
                select(SubmissionAttachmentModel)
                .where(SubmissionAttachmentModel.submission_id == submission_id)
                .order_by(
                    SubmissionAttachmentModel.created_at,
                    SubmissionAttachmentModel.id,
                )
            )
        ).scalars()
        return [SubmissionAttachment.model_validate(model) for model in models]

    async def delete_attachment(self, attachment_id: SubmissionAttachmentId) -> None:
        await self.session.execute(
            delete(SubmissionAttachmentModel).where(SubmissionAttachmentModel.id == attachment_id)
        )

    async def has_work(self, workspace_id: WorkspaceId, tutor_student_id: TutorStudentId) -> bool:
        has_attachment = exists().where(
            SubmissionAttachmentModel.submission_id == HomeworkSubmissionModel.id
        )
        found = await self.session.execute(
            select(
                exists()
                .where(
                    HomeworkModel.id == HomeworkSubmissionModel.homework_id,
                    HomeworkModel.workspace_id == workspace_id,
                    HomeworkSubmissionModel.tutor_student_id == tutor_student_id,
                )
                .where(
                    or_(
                        HomeworkSubmissionModel.status != SubmissionStatus.DRAFT,
                        HomeworkSubmissionModel.answer.is_not(None),
                        has_attachment,
                    )
                )
            )
        )
        return bool(found.scalar())
