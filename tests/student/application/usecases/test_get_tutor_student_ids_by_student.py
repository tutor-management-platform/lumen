from uuid import uuid4

from lumen.shared.domain.ids import TutorStudentId, UserId
from lumen.student.application.students import GetTutorStudentIdsByStudentUseCase
from lumen.student.domain.student import StudentStatus


async def test_returns_only_the_active_roster_entries(tutor_student_repo):
    student_id = UserId(uuid4())
    entry_id = TutorStudentId(uuid4())
    tutor_student_repo.list_ids_by_student.return_value = [entry_id]

    assert await GetTutorStudentIdsByStudentUseCase(tutor_student_repo)(student_id) == [entry_id]
    tutor_student_repo.list_ids_by_student.assert_awaited_once_with(
        student_id, StudentStatus.ACTIVE
    )
