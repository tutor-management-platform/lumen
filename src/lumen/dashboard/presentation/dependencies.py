from typing import Annotated

from fastapi import Depends

from lumen.dashboard.application.dashboard import GetDashboardUseCase
from lumen.finance.presentation import GetMoneySummaryUseCaseDep
from lumen.scheduling.presentation import GetLessonsUseCaseDep
from lumen.student.presentation import GetStudentSummariesUseCaseDep
from lumen.workspace.presentation import WorkspaceServiceDep


def get_dashboard_use_case(
    get_lessons: GetLessonsUseCaseDep,
    get_money: GetMoneySummaryUseCaseDep,
    get_students: GetStudentSummariesUseCaseDep,
    workspace_service: WorkspaceServiceDep,
) -> GetDashboardUseCase:
    return GetDashboardUseCase(get_lessons, get_money, get_students, workspace_service)


GetDashboardUseCaseDep = Annotated[GetDashboardUseCase, Depends(get_dashboard_use_case)]
