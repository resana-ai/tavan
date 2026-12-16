"""Public API v1: one router per resource.

Every operation documents the standard RFC 9457 problems; routes that take ``If-Match`` add
``problem_responses(412, 428)``.
"""

from fastapi import APIRouter

from tavan_api import problems  # noqa: F401 — registers Tavan's problem titles (fa/en)
from tavan_api.api.v1 import (
    assessments,
    attempts,
    badges,
    catalog,
    integrations,
    invitations,
    items,
    me,
    ops,
    org,
    results,
    review,
)
from tavan_api.errors import STANDARD_ERRORS, problem_responses
from tavan_api.idempotency import IdempotentRoute

router = APIRouter(route_class=IdempotentRoute, responses=problem_responses(*STANDARD_ERRORS))
for module in (
    catalog,
    results,
    attempts,
    assessments,
    invitations,
    items,
    review,
    badges,
    me,
    org,
    ops,
    integrations,
):
    router.include_router(module.router)

from tavan_api.settings import get_settings  # noqa: E402

if get_settings().env == "dev" and get_settings().dev_tools:
    from tavan_api.api.v1 import dev

    router.include_router(dev.router)
