import pytest
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError

from lumen.workspace.domain.entities import HomeworkSubmission, SubmissionAttachment
from lumen.workspace.domain.entities.homework import Homework
from lumen.workspace.infrastructure.db.models import SubmissionAttachmentModel
from lumen.workspace.infrastructure.db.repositories import SqlAlchemyHomeworkSubmissionRepository
from lumen.workspace.infrastructure.db.repositories.homework_repo import (
    SQLAlchemyHomeworkRepository,
)


def attachment(name: str) -> SubmissionAttachment:
    return SubmissionAttachment(
        file_name=name,
        mime_type="application/pdf",
        file_size_bytes=2_048,
        s3_object_key=f"homework-submissions/h/s/{name}",
    )


@pytest.fixture
def submissions(session) -> SqlAlchemyHomeworkSubmissionRepository:
    return SqlAlchemyHomeworkSubmissionRepository(session)


@pytest.fixture
async def stored_homework(session, workspaces, make_workspace, make_homework) -> Homework:
    workspace = make_workspace()
    await workspaces.create(workspace)
    homework = make_homework(workspace_id=workspace.id)
    await SQLAlchemyHomeworkRepository(session).save(homework)
    return homework


async def attachment_names(session) -> list[str]:
    return list(
        (
            await session.execute(
                sa.select(SubmissionAttachmentModel.file_name).order_by("file_name")
            )
        )
        .scalars()
        .all()
    )


class TestHomeworkSubmissionRepository:
    async def test_round_trips_a_submission_with_its_attachments(
        self, submissions, stored_homework, student_id
    ):
        submission = HomeworkSubmission.submit(
            stored_homework.id, student_id, None, "42", [attachment("a.pdf"), attachment("b.pdf")]
        )

        await submissions.create(submission)
        loaded = await submissions.get(stored_homework.id, student_id)

        assert loaded is not None
        assert loaded.model_dump() == submission.model_dump()

    async def test_finds_nothing_for_another_student(
        self, submissions, stored_homework, student_id, other_student_id
    ):
        await submissions.create(
            HomeworkSubmission.submit(stored_homework.id, student_id, None, "42", [])
        )

        assert await submissions.get(stored_homework.id, other_student_id) is None

    async def test_update_keeps_drops_and_adds_attachments(
        self, session, submissions, stored_homework, student_id
    ):
        kept, dropped = attachment("kept.pdf"), attachment("dropped.pdf")
        first = HomeworkSubmission.submit(
            stored_homework.id, student_id, None, "draft", [kept, dropped]
        )
        await submissions.create(first)

        second = first.replace(None, "final", [kept, attachment("new.pdf")])
        await submissions.update(second)
        session.expire_all()
        loaded = await submissions.get(stored_homework.id, student_id)

        assert loaded is not None
        assert loaded.answer == "final"
        assert {a.file_name for a in loaded.attachments} == {"kept.pdf", "new.pdf"}
        assert await attachment_names(session) == ["kept.pdf", "new.pdf"]

    async def test_allows_one_submission_per_student_and_homework(
        self, submissions, stored_homework, student_id
    ):
        await submissions.create(
            HomeworkSubmission.submit(stored_homework.id, student_id, None, "one", [])
        )

        with pytest.raises(IntegrityError):
            await submissions.create(
                HomeworkSubmission.submit(stored_homework.id, student_id, None, "two", [])
            )
