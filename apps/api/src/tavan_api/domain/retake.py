"""Re-take and renewal rules of badge exams (spec §3 "آزمون مجدد", "تمدید")."""

from dataclasses import dataclass
from datetime import datetime, timedelta

COOLDOWN_DAYS = 30
MAX_ATTEMPTS_PER_YEAR = 3
RETAKE_DISCOUNT = 0.5
RENEWAL_DISCOUNT = 0.3
CREDIT_VALID_DAYS = 90  # a purchase must be started within 90 days


@dataclass(frozen=True)
class PastAttempt:
    started_at: datetime
    passed: bool
    voided: bool = False


def check(
    past: list[PastAttempt], now: datetime, *, holds_badge_at_lower_level: bool = False
) -> tuple[bool, str | None, datetime | None]:
    """May the person start a new badge exam for this test? ``(ok, reason, available_from)``.

    A voided attempt (our error) never counts and gives an immediate free retake. Otherwise, after a
    failure there is a 30-day gap, and at most 3 attempts in 12 months. A badge holder going for a
    higher level waits 30 days as well.
    """
    live = [a for a in past if not a.voided]
    year_ago = now - timedelta(days=365)
    in_year = [a for a in live if a.started_at >= year_ago]
    if len(in_year) >= MAX_ATTEMPTS_PER_YEAR:
        oldest = min(a.started_at for a in in_year)
        return False, "retake-cooldown", oldest + timedelta(days=365)
    if live:
        last = max(a.started_at for a in live)
        if now < last + timedelta(days=COOLDOWN_DAYS) and (
            not live[-1].passed or holds_badge_at_lower_level
        ):
            return False, "retake-cooldown", last + timedelta(days=COOLDOWN_DAYS)
    return True, None, None


def price_for(
    base_irr: int, *, retake: bool = False, renewal: bool = False, free: bool = False
) -> int:
    if free:
        return 0
    if renewal:
        return round(base_irr * (1 - RENEWAL_DISCOUNT))
    if retake:
        return round(base_irr * (1 - RETAKE_DISCOUNT))
    return base_irr
