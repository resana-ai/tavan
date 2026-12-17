"""Development stand-ins, mounted only when ``TAVAN_ENV=dev`` and ``TAVAN_DEV_TOOLS=true``.

Online payment goes through Core billing; on a laptop there may be none, so a person can give
themselves a credit for one badge exam to try the whole flow. Never mounted in staging or prod
(the settings refuse it there).
"""

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict

from tavan_api.api.v1.me import Me
from tavan_api.deps import UserDB
from tavan_api.errors import Problem, problem_responses
from tavan_api.models.content import Test
from tavan_api.services import me as svc

router = APIRouter(prefix="/dev", tags=["dev"])


class CreditIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    test_id: str


@router.post(
    "/exam-credits",
    response_model=dict[str, Any],
    status_code=201,
    responses=problem_responses(401, 404),
)
async def grant_exam_credit(body: CreditIn, session: UserDB, principal: Me) -> dict[str, Any]:
    """A free credit for one badge exam of the signed-in person (dev stack only)."""
    if await session.get(Test, body.test_id) is None:
        raise Problem(404, "not-found", "Not found")
    credit = await svc.grant_credit(session, principal.sub, body.test_id, source="dev")
    return {"id": credit.id, "test_id": credit.test_id, "expires_at": credit.expires_at}
