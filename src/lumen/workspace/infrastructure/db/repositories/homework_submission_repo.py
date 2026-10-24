from sqlalchemy import delete, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.shared.domain.ids import (
    HomeworkId,
    HomeworkSubmissionId,
    SubmissionAttachmentId,
    WorkspaceMembershipId,
)
from lumen.workspace.domain.entities import HomeworkSubmission, SubmissionAttachment
from lumen.workspace.domain.interfaces.repositories import HomeworkSubmissionRepository
from lumen.workspace.infrastructure.db.models import (
    HomeworkSubmissionAttachmentModel,
    HomeworkSubmissionModel,
)


class SqlAlchemyHomeworkSubmissionRepository(HomeworkSubmissionRepository):
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, submission: HomeworkSubmission) -> None:
        await self.session.execute(
            insert(HomeworkSubmissionModel).values(**submission.model_dump())
        )

    async def update(self, submission: HomeworkSubmission) -> None:
        values = submission.model_dump(exclude={"id", "homework_id", "workspace_student_id"})
        await self.session.execute(
            update(HomeworkSubmissionModel)
            .where(HomeworkSubmissionModel.id == submission.id)
            .values(**values)
        )

    async def get(
        self, homework_id: HomeworkId, workspace_student_id: WorkspaceMembershipId
    ) -> HomeworkSubmission | None:
        model = (
            await self.session.execute(
                select(HomeworkSubmissionModel).where(
                    HomeworkSubmissionModel.homework_id == homework_id,
                    HomeworkSubmissionModel.workspace_student_id == workspace_student_id,
                )
            )
        ).scalar_one_or_none()
        return HomeworkSubmission.model_validate(model) if model else None

    async def add_attachment(self, attachment: SubmissionAttachment) -> None:
        await self.session.execute(
            insert(HomeworkSubmissionAttachmentModel).values(**attachment.model_dump())
        )

    async def get_attachment(
        self, submission_id: HomeworkSubmissionId, attachment_id: SubmissionAttachmentId
    ) -> SubmissionAttachment | None:
        model = (
            await self.session.execute(
                select(HomeworkSubmissionAttachmentModel).where(
                    HomeworkSubmissionAttachmentModel.submission_id == submission_id,
                    HomeworkSubmissionAttachmentModel.id == attachment_id,
                )
            )
        ).scalar_one_or_none()
        return SubmissionAttachment.model_validate(model) if model else None

    async def list_attachments(
        self, submission_id: HomeworkSubmissionId
    ) -> list[SubmissionAttachment]:
        models = (
            await self.session.execute(
                select(HomeworkSubmissionAttachmentModel)
                .where(HomeworkSubmissionAttachmentModel.submission_id == submission_id)
                .order_by(
                    HomeworkSubmissionAttachmentModel.created_at,
                    HomeworkSubmissionAttachmentModel.id,
                )
            )
        ).scalars()
        return [SubmissionAttachment.model_validate(model) for model in models]

    async def delete_attachment(self, attachment_id: SubmissionAttachmentId) -> None:
        await self.session.execute(
            delete(HomeworkSubmissionAttachmentModel).where(
                HomeworkSubmissionAttachmentModel.id == attachment_id
            )
        )
