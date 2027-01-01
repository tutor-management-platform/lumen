from fastapi import APIRouter

from lumen.dashboard.presentation.dependencies import GetDashboardUseCaseDep
from lumen.dashboard.presentation.schemas import DashboardResponse
from lumen.identity.presentation import CurrentTutorId

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("")
async def get_dashboard(
    tutor_id: CurrentTutorId, use_case: GetDashboardUseCaseDep
) -> DashboardResponse:
    return DashboardResponse.of(await use_case(tutor_id))
