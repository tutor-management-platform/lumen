from datetime import UTC, datetime, timedelta
from functools import partial

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.student.infrastructure.models import TutorStudentModel
from lumen.workspace.domain.attachment import AttachmentKind
from lumen.workspace.domain.homework import Homework
from lumen.workspace.domain.submission import (
    HomeworkSubmission,
    SubmissionAttachment,
    SubmissionStatus,
)
from lumen.workspace.domain.workspace import WorkspaceMembership
from lumen.workspace.infrastructure.models import (
    HomeworkModel,
    HomeworkSubmissionModel,
    SubmissionAttachmentModel,
    WorkspaceMembershipModel,
)
from lumen.workspace.infrastructure.repositories.homework import SQLAlchemyHomeworkRepository
from lumen.workspace.infrastructure.repositories.submission import (
    SqlAlchemyHomeworkSubmissionRepository,
)

START = datetime(2026, 10, 1, 9, 0, tzinfo=UTC)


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


@pytest.fixture
async def make_member(memberships, stored_homework):
    async def build(roster_entry) -> WorkspaceMembership:
        membership = WorkspaceMembership(
            workspace_id=stored_homework.workspace_id, tutor_student_id=roster_entry.id
        )
        await memberships.create(membership)
        return membership

    return build


@pytest.fixture
async def member(make_member, roster_entry) -> WorkspaceMembership:
    return await make_member(roster_entry)


@pytest.fixture
async def stored_submission(submissions, stored_homework, member) -> HomeworkSubmission:
    submission = HomeworkSubmission(
        homework_id=stored_homework.id, tutor_student_id=member.tutor_student_id
    )
    return await submissions.create_or_get(submission)


def file_on(submission: HomeworkSubmission, **overrides) -> SubmissionAttachment:
    defaults = {
        "submission_id": submission.id,
        "kind": AttachmentKind.FILE,
        "name": "answer.pdf",
        "s3_object_key": f"homeworks/h/submissions/{submission.id}/1.pdf",
        "mime_type": "application/pdf",
        "file_size_bytes": 2_048,
    }
    return SubmissionAttachment(**(defaults | overrides))


class TestSubmission:
    async def test_round_trips_a_draft(self, submissions, stored_submission, stored_homework):
        found = await submissions.get(stored_homework.id, stored_submission.tutor_student_id)

        assert found == stored_submission

    async def test_saves_a_submit(self, submissions, stored_submission, stored_homework):
        stored_submission.submit("x = 4", None, START)

        await submissions.update(stored_submission)

        found = await submissions.get(stored_homework.id, stored_submission.tutor_student_id)
        assert found is not None
        assert (found.answer, found.status) == ("x = 4", SubmissionStatus.SUBMITTED_ON_TIME)
        assert found.submitted_at == START

    async def test_keeps_one_submission_per_student_and_homework(
        self, submissions, stored_submission, stored_homework
    ):
        again = await submissions.create_or_get(
            HomeworkSubmission(
                homework_id=stored_homework.id,
                tutor_student_id=stored_submission.tutor_student_id,
            )
        )

        assert again.id == stored_submission.id

    async def test_the_database_allows_one_submission_per_student_and_homework(
        self, session, stored_submission, stored_homework
    ):
        duplicate = HomeworkSubmission(
            homework_id=stored_homework.id,
            tutor_student_id=stored_submission.tutor_student_id,
        )

        with pytest.raises(IntegrityError, match="uq_homework_submission"):
            await session.execute(
                sa.insert(HomeworkSubmissionModel).values(**duplicate.model_dump())
            )

    async def test_does_not_leak_across_students(
        self, submissions, stored_submission, stored_homework, make_member, other_roster_entry
    ):
        other = await make_member(other_roster_entry)

        assert await submissions.get(stored_homework.id, other.tutor_student_id) is None

    async def test_the_status_is_guarded_by_the_database(
        self, session, stored_submission, stored_homework
    ):
        with pytest.raises(IntegrityError, match="chk_homework_submission_status"):
            await session.execute(
                sa.update(HomeworkSubmissionModel)
                .where(HomeworkSubmissionModel.id == stored_submission.id)
                .values(status="GRADED")
            )


class TestSubmitted:
    async def test_a_draft_is_not_submitted(self, submissions, stored_submission, stored_homework):
        assert await submissions.get_submitted(stored_homework.id, stored_submission.id) is None
        assert await submissions.list_submitted(stored_homework.id) == []

    async def test_finds_a_handed_in_submission(
        self, submissions, stored_submission, stored_homework
    ):
        stored_submission.submit("x = 4", None, START)
        await submissions.update(stored_submission)

        assert await submissions.get_submitted(stored_homework.id, stored_submission.id) == (
            stored_submission
        )
        assert await submissions.list_submitted(stored_homework.id) == [stored_submission]

    async def test_lists_submissions_in_hand_in_order(
        self,
        submissions,
        stored_submission,
        stored_homework,
        make_member,
        other_roster_entry,
    ):
        other = await submissions.create_or_get(
            HomeworkSubmission(
                homework_id=stored_homework.id,
                tutor_student_id=(await make_member(other_roster_entry)).tutor_student_id,
            )
        )
        other.submit("first", None, START)
        stored_submission.submit("second", None, START + timedelta(hours=1))
        await submissions.update(other)
        await submissions.update(stored_submission)

        assert await submissions.list_submitted(stored_homework.id) == [other, stored_submission]

    async def test_saves_a_review(self, submissions, stored_submission, stored_homework):
        stored_submission.submit("x = 4", None, START)
        stored_submission.review(10, "Perfect", START + timedelta(days=1))

        await submissions.update(stored_submission)

        found = await submissions.get_submitted(stored_homework.id, stored_submission.id)
        assert found is not None
        assert (found.grade, found.feedback, found.status) == (
            10,
            "Perfect",
            SubmissionStatus.REVIEWED,
        )

    @pytest.mark.parametrize("grade", [0, 11])
    async def test_the_grade_scale_is_guarded_by_the_database(
        self, session, stored_submission, grade
    ):
        with pytest.raises(IntegrityError, match="chk_homework_submission_grade"):
            await session.execute(
                sa.update(HomeworkSubmissionModel)
                .where(HomeworkSubmissionModel.id == stored_submission.id)
                .values(grade=grade)
            )


class TestAttachments:
    async def test_lists_files_and_links_in_attach_order(self, submissions, stored_submission):
        link = SubmissionAttachment(
            submission_id=stored_submission.id,
            kind=AttachmentKind.LINK,
            url="https://a.io",
            created_at=START + timedelta(hours=1),
        )
        file = file_on(stored_submission, created_at=START)
        await submissions.add_attachment(link)
        await submissions.add_attachment(file)

        assert await submissions.list_attachments(stored_submission.id) == [file, link]
        assert await submissions.get_attachment(stored_submission.id, link.id) == link

    async def test_finds_nothing_under_another_submission(
        self, submissions, stored_submission, stored_homework, other_roster_entry
    ):
        other = HomeworkSubmission(
            homework_id=stored_homework.id, tutor_student_id=other_roster_entry.id
        )
        await submissions.create_or_get(other)
        file = file_on(stored_submission)
        await submissions.add_attachment(file)

        assert await submissions.get_attachment(other.id, file.id) is None
        assert await submissions.list_attachments(other.id) == []

    async def test_deletes_one_attachment(self, submissions, stored_submission):
        kept = file_on(stored_submission, s3_object_key="k/1.pdf")
        gone = file_on(stored_submission, s3_object_key="k/2.pdf")
        await submissions.add_attachment(kept)
        await submissions.add_attachment(gone)

        await submissions.delete_attachment(gone.id)

        assert await submissions.list_attachments(stored_submission.id) == [kept]

    async def test_the_check_constraint_guards_the_columns_per_kind(
        self, session, stored_submission
    ):
        with pytest.raises(IntegrityError, match="chk_submission_attachment_kind_columns"):
            await session.execute(
                sa.insert(SubmissionAttachmentModel).values(
                    id=file_on(stored_submission).id,
                    submission_id=stored_submission.id,
                    kind="LINK",
                    url="https://a.io",
                    s3_object_key="k",
                )
            )


class TestCascades:
    async def test_deleting_the_homework_removes_the_submission_and_its_attachments(
        self, session, submissions, stored_submission, stored_homework
    ):
        await submissions.add_attachment(file_on(stored_submission))

        await session.execute(
            sa.delete(HomeworkModel).where(HomeworkModel.id == stored_homework.id)
        )

        assert await submissions.get(stored_homework.id, stored_submission.tutor_student_id) is None
        assert await submissions.list_attachments(stored_submission.id) == []

    async def test_leaving_and_rejoining_the_workspace_keeps_the_submission(
        self, session, submissions, stored_submission, stored_homework, make_member, roster_entry
    ):
        await session.execute(
            sa.delete(WorkspaceMembershipModel).where(
                WorkspaceMembershipModel.tutor_student_id == roster_entry.id
            )
        )
        rejoined = await make_member(roster_entry)

        assert await submissions.get(stored_homework.id, rejoined.tutor_student_id) == (
            stored_submission
        )

    async def test_deleting_the_student_removes_the_submission(
        self, session, submissions, stored_submission, stored_homework, member
    ):
        await session.execute(
            sa.delete(TutorStudentModel).where(TutorStudentModel.id == member.tutor_student_id)
        )

        assert await submissions.get(stored_homework.id, member.tutor_student_id) is None


class TestHasWork:
    async def test_an_untouched_draft_is_no_work(
        self, submissions, stored_submission, stored_homework, member
    ):
        assert not await submissions.has_work(stored_homework.workspace_id, member.tutor_student_id)

    async def test_an_attachment_on_a_draft_is_work(
        self, submissions, stored_submission, stored_homework, member
    ):
        await submissions.add_attachment(file_on(stored_submission))

        assert await submissions.has_work(stored_homework.workspace_id, member.tutor_student_id)

    async def test_a_submit_is_work(self, submissions, stored_submission, stored_homework, member):
        stored_submission.submit("x = 4", None, START)
        await submissions.update(stored_submission)

        assert await submissions.has_work(stored_homework.workspace_id, member.tutor_student_id)

    async def test_only_counts_the_given_student(
        self, submissions, stored_submission, stored_homework, other_roster_entry
    ):
        stored_submission.submit("x = 4", None, START)
        await submissions.update(stored_submission)

        assert not await submissions.has_work(stored_homework.workspace_id, other_roster_entry.id)

    async def test_only_counts_the_given_workspace(
        self, submissions, stored_submission, workspaces, make_workspace, member
    ):
        stored_submission.submit("x = 4", None, START)
        await submissions.update(stored_submission)
        other_workspace = make_workspace()
        await workspaces.create(other_workspace)

        assert not await submissions.has_work(other_workspace.id, member.tutor_student_id)


class TestLock:
    @pytest.fixture
    async def submitted(self, session, submissions, stored_submission) -> HomeworkSubmission:
        stored_submission.submit("Answer", None, START)
        await submissions.update(stored_submission)
        await session.commit()
        return stored_submission

    @pytest.fixture(params=["get", "get_submitted"])
    def read(self, request, submissions, submitted):
        key = submitted.tutor_student_id if request.param == "get" else submitted.id
        return partial(getattr(submissions, request.param), submitted.homework_id, key)

    async def test_a_read_for_an_update_locks_the_submission_until_commit(
        self, session, read, submitted
    ):
        """GIVEN a submitted homework
        WHEN the submission is read for an update by the student or the tutor
        THEN another session cannot lock the row"""
        await read(for_update=True)

        async with AsyncSession(session.bind) as other:
            with pytest.raises(DBAPIError, match="could not obtain lock"):
                await other.execute(sa.select(HomeworkSubmissionModel).with_for_update(nowait=True))

    async def test_a_plain_read_does_not_wait_for_a_lock(self, session, read, submitted):
        """GIVEN a submission locked by another session
        WHEN the student or the tutor reads it
        THEN the read returns at once"""
        async with AsyncSession(session.bind) as other:
            await other.execute(sa.select(HomeworkSubmissionModel).with_for_update())
            await session.execute(sa.text("SET LOCAL lock_timeout = '500ms'"))

            assert await read() == submitted

    async def test_a_read_for_an_update_does_not_return_what_the_session_had_loaded(
        self, session, read, submitted
    ):
        """GIVEN a session that has loaded a submission which another session graded since
        WHEN the first session reads it for an update
        THEN it gets the grade"""
        loaded = await session.get(HomeworkSubmissionModel, submitted.id)
        async with AsyncSession(session.bind) as other:
            await other.execute(sa.update(HomeworkSubmissionModel).values(grade=9))
            await other.commit()

        locked = await read(for_update=True)

        assert loaded is not None
        assert locked.grade == 9
