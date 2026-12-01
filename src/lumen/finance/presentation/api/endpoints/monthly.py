from typing import Annotated

from fastapi import APIRouter, Query

from lumen.finance.presentation.api.dependencies import GetMonthlyFiguresUseCaseDep
from lumen.finance.presentation.api.schemas.monthly_figure import MonthlyFigureResponse
from lumen.identity.presentation.api import CurrentTutorId

router = APIRouter(prefix="/finance", tags=["finance"])


@router.get("/monthly")
async def get_monthly_figures(
    tutor_id: CurrentTutorId,
    use_case: GetMonthlyFiguresUseCaseDep,
    months: Annotated[int, Query(ge=1, le=24)] = 12,
) -> list[MonthlyFigureResponse]:
    return [MonthlyFigureResponse.of(figure) for figure in await use_case(tutor_id, months)]
