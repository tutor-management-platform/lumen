from uuid import uuid4

from lumen.scheduling.domain.attendance import AttendanceStatus, LessonAttendance
from lumen.shared.domain.ids import LessonId, TutorStudentId


# GIVEN an attendance mark without a status
# WHEN it is created
# THEN the student is absent
def test_marks_the_student_absent_by_default():
    attendance = LessonAttendance(
        lesson_id=LessonId(uuid4()),
        tutor_student_id=TutorStudentId(uuid4()),
        chargeable=False,
        notified=True,
    )

    assert attendance.status is AttendanceStatus.ABSENT
