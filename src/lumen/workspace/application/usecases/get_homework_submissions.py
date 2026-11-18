from lumen.identity.domain.interfaces.repositories import UserRepository
from lumen.shared.domain.ids import HomeworkId, UserId
from lumen.student.domain.interfaces.repositories import TutorStudentRepository
from lumen.workspace.application.dto import HomeworkSubmissionEntry
from lumen.workspace.application.usecases.get_owned_homework import GetOwnedHomeworkUseCase
from lumen.workspace.domain.interfaces.repositories import (
    HomeworkSubmissionRepository,
    WorkspaceMembershipRepository,
)


class GetHomeworkSubmissionsUseCase:
    def __init__(
        self,
        submission_repo: HomeworkSubmissionRepository,
        membership_repo: WorkspaceMembershipRepository,
        tutor_student_repo: TutorStudentRepository,
        user_repo: UserRepository,
        get_owned_homework: GetOwnedHomeworkUseCase,
    ) -> None:
        self.submission_repo = submission_repo
        self.membership_repo = membership_repo
        self.tutor_student_repo = tutor_student_repo
        self.user_repo = user_repo
        self.get_owned_homework = get_owned_homework

    async def __call__(
        self, tutor_id: UserId, homework_id: HomeworkId
    ) -> list[HomeworkSubmissionEntry]:
        homework = await self.get_owned_homework(tutor_id, homework_id)
        memberships = await self.membership_repo.list_active(homework.workspace_id)
        submission_by_entry = {
            submission.tutor_student_id: submission
            for submission in await self.submission_repo.list_submitted(homework_id)
        }
        entry_ids = list(
            dict.fromkeys(
                [membership.tutor_student_id for membership in memberships]
                + list(submission_by_entry)
            )
        )
        if not entry_ids:
            return []

        entries = await self.tutor_student_repo.get_by_ids(entry_ids)
        students = await self.user_repo.get_by_ids([entry.student_id for entry in entries])
        student_by_id = {student.id: student for student in students}
        student_by_entry = {
            entry.id: student_by_id[entry.student_id]
            for entry in entries
            if entry.student_id in student_by_id
        }

        return [
            HomeworkSubmissionEntry(
                tutor_student_id=entry_id,
                student_id=student.id,
                full_name=student.full_name,
                email=student.email,
                submission=submission_by_entry.get(entry_id),
            )
            for entry_id in entry_ids
            if (student := student_by_entry.get(entry_id))
        ]
