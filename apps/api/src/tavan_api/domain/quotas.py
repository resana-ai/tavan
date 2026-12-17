"""Practice quota per Jalali month in Tehran time (spec §3 "سهمیه"): 5 free attempts a month,
unlimited (fair use 100) with Tavan Plus; abandoned attempts with fewer than 2 answers are free."""

from datetime import UTC, datetime, timedelta

from tavan_api.domain.display import TEHRAN
from tavan_common.jalali import month_bounds, to_jalali

FREE_PER_MONTH = 5
PLUS_FAIR_USE = 100
MIN_ANSWERS_TO_COUNT = 2


def month_window(now: datetime) -> tuple[datetime, datetime]:
    """UTC start and end of the Jalali month containing ``now`` (the month turns at Tehran midnight)."""
    local = now.astimezone(TEHRAN)
    j = to_jalali(local.date())
    first, last = month_bounds(j.year, j.month)
    start = datetime(first.year, first.month, first.day, tzinfo=TEHRAN).astimezone(UTC)
    end = datetime(last.year, last.month, last.day, tzinfo=TEHRAN).astimezone(UTC) + timedelta(
        days=1
    )
    return start, end


def allowance(plus: bool) -> int:
    return PLUS_FAIR_USE if plus else FREE_PER_MONTH


def counts(answered: int, status: str) -> bool:
    """An abandoned attempt with fewer than two answers does not use up the quota."""
    return not (status == "abandoned" and answered < MIN_ANSWERS_TO_COUNT)
