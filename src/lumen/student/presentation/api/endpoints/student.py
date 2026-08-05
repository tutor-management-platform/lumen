from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status

from lumen.core.deps import PageRequestDep
from lumen.core.schemas.pagination import PageResponse
from lumen.identity.presentation.api import CurrentTutorId
from lumen.shared.domain.ids import TutorStudentId
from lumen.student.application.dto import AddStudentCommand
from lumen.student.application.usecases import (
    ActivateStudentUseCase,
    AddStudentToRosterUseCase,
    ArchiveStudentUseCase,
    GetStudentDetailUseCase,
    GetStudentDirectoryUseCase,
    UpdateStudentUseCase,
)
from lumen.student.domain.enums import StudentStatus
from lumen.student.presentation.api.dependencies import (
    get_activate_student_use_case,
    get_add_student_use_case,
    get_archive_student_use_case,
    get_student_detail_use_case,
    get_student_directory_use_case,
    get_update_student_use_case,
)
from lumen.student.presentation.api.schemas.student import (
    AddStudentRequest,
    StudentResponse,
    UpdateStudentRequest,
)

router = APIRouter(prefix="/students", tags=["students"])


@router.post("", status_code=status.HTTP_201_CREATED)
async def add_student(
    request: AddStudentRequest,
    tutor_id: CurrentTutorId,
    use_case: Annotated[AddStudentToRosterUseCase, Depends(get_add_student_use_case)],
) -> StudentResponse:
    command = AddStudentCommand(student_id=request.student_id, email=request.email)
    return StudentResponse.of(await use_case.execute(tutor_id, command))


@router.get("")
async def get_students(
    tutor_id: CurrentTutorId,
    page_request: PageRequestDep,
    use_case: Annotated[GetStudentDirectoryUseCase, Depends(get_student_directory_use_case)],
    status_filter: Annotated[StudentStatus | None, Query(alias="status")] = None,
) -> PageResponse[StudentResponse]:
    page = await use_case.execute(tutor_id, status_filter, page_request)
    return PageResponse.of(
        [StudentResponse.of(item) for item in page.content], page_request, page.total_elements
    )


@router.get("/{tutor_student_id}")
async def get_student(
    tutor_student_id: TutorStudentId,
    tutor_id: CurrentTutorId,
    use_case: Annotated[GetStudentDetailUseCase, Depends(get_student_detail_use_case)],
) -> StudentResponse:
    return StudentResponse.of(await use_case.execute(tutor_id, tutor_student_id))


@router.patch("/{tutor_student_id}", status_code=status.HTTP_204_NO_CONTENT)
async def update_student(
    tutor_student_id: TutorStudentId,
    request: UpdateStudentRequest,
    tutor_id: CurrentTutorId,
    use_case: Annotated[UpdateStudentUseCase, Depends(get_update_student_use_case)],
) -> Response:
    await use_case.execute(tutor_id, tutor_student_id, request.to_command())
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.patch("/{tutor_student_id}/archive", status_code=status.HTTP_204_NO_CONTENT)
async def archive_student(
    tutor_student_id: TutorStudentId,
    tutor_id: CurrentTutorId,
    use_case: Annotated[ArchiveStudentUseCase, Depends(get_archive_student_use_case)],
) -> Response:
    await use_case.execute(tutor_id, tutor_student_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.patch("/{tutor_student_id}/activate", status_code=status.HTTP_204_NO_CONTENT)
async def activate_student(
    tutor_student_id: TutorStudentId,
    tutor_id: CurrentTutorId,
    use_case: Annotated[ActivateStudentUseCase, Depends(get_activate_student_use_case)],
) -> Response:
    await use_case.execute(tutor_id, tutor_student_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
