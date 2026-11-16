from typing import Annotated

from fastapi import APIRouter, Query

from lumen.finance.presentation.api.dependencies import GetBalancesUseCaseDep
from lumen.finance.presentation.api.schemas.balance import BalanceResponse
from lumen.identity.presentation.api import CurrentTutorId
from lumen.shared.domain.ids import TutorStudentId

router = APIRouter(prefix="/balances", tags=["balances"])


@router.get("")
async def get_balances(
    tutor_id: CurrentTutorId,
    use_case: GetBalancesUseCaseDep,
    tutor_student_id: Annotated[TutorStudentId | None, Query(alias="tutorStudentId")] = None,
) -> list[BalanceResponse]:
    return [BalanceResponse.of(row) for row in await use_case(tutor_id, tutor_student_id)]
