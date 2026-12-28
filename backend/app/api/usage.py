from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import MemberDep, SessionDep
from app.schemas.usage import UsageOut
from app.services.usage import get_usage

router = APIRouter(tags=["usage"])


@router.get("/usage")
async def usage(
    session: SessionDep, member: MemberDep, days: Annotated[int, Query(ge=1, le=90)] = 30
) -> UsageOut:
    """Totals for the last days, including today.

    Owners also see the questions that had no answer, without who asked them.
    """
    return UsageOut.model_validate(await get_usage(session, member, days))
