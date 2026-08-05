from lumen.core.errors import AccessDeniedError, ResourceNotFoundError
from lumen.shared.domain.ids import TutorId, TutorStudentId
from lumen.student.domain.entities import TutorStudent
from lumen.student.domain.interfaces.repositories import TutorStudentRepository


async def load_owned_entry(
    tutor_student_repo: TutorStudentRepository,
    tutor_id: TutorId,
    tutor_student_id: TutorStudentId,
) -> TutorStudent:
    entry = await tutor_student_repo.get_by_id(tutor_student_id)
    if entry is None:
        raise ResourceNotFoundError("TutorStudent", tutor_student_id)
    if entry.tutor_id != tutor_id:
        raise AccessDeniedError("Access denied")
    return entry
