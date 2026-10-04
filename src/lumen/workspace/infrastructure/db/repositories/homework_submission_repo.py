from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.shared.domain.ids import HomeworkId, UserId
from lumen.workspace.domain.entities import HomeworkSubmission, SubmissionAttachment
from lumen.workspace.domain.interfaces.repositories import HomeworkSubmissionRepository
from lumen.workspace.infrastructure.db.models import (
    HomeworkSubmissionModel,
    SubmissionAttachmentModel,
)


def _attachment_model(attachment: SubmissionAttachment) -> SubmissionAttachmentModel:
    return SubmissionAttachmentModel(**attachment.model_dump())


class SqlAlchemyHomeworkSubmissionRepository(HomeworkSubmissionRepository):
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def _find(
        self, homework_id: HomeworkId, student_id: UserId
    ) -> HomeworkSubmissionModel | None:
        return (
            await self.session.execute(
                select(HomeworkSubmissionModel).where(
                    HomeworkSubmissionModel.homework_id == homework_id,
                    HomeworkSubmissionModel.student_id == student_id,
                )
            )
        ).scalar_one_or_none()

    async def get(self, homework_id: HomeworkId, student_id: UserId) -> HomeworkSubmission | None:
        model = await self._find(homework_id, student_id)
        return HomeworkSubmission.model_validate(model) if model else None

    async def create(self, submission: HomeworkSubmission) -> None:
        model = HomeworkSubmissionModel(
            **submission.model_dump(exclude={"attachments"}),
            attachments=[_attachment_model(attachment) for attachment in submission.attachments],
        )
        self.session.add(model)
        await self.session.flush()

    async def update(self, submission: HomeworkSubmission) -> None:
        model = await self._find(submission.homework_id, submission.student_id)
        if model is None:
            raise LookupError(f"Homework submission {submission.id} is not stored")

        kept = {attachment.id: attachment for attachment in model.attachments}
        model.answer = submission.answer
        model.submitted_at = submission.submitted_at
        model.late = submission.late
        model.updated_at = submission.updated_at
        model.attachments = [
            kept.get(attachment.id) or _attachment_model(attachment)
            for attachment in submission.attachments
        ]
        await self.session.flush()
