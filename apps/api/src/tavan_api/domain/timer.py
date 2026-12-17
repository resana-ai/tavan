"""The server-side timer with "disconnect credit" (spec §3 "محیط آزمون", §10 "اینترنت ضعیف جریمه نیست").

The clock lives on the server only. While a candidate's connection is down the heartbeat stops;
the gap between two heartbeats beyond the normal interval is *credited* back (at most 10 minutes per
attempt) by moving the deadline, so a dropped connection never costs exam time. A coding section
whose sandbox is unavailable credits the whole outage (no cap) the same way.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta

HEARTBEAT_S = 10  # the player sends one every 10 s (6 per minute, the API's limit)
GRACE_S = 25  # a gap up to this is normal network jitter and not credited
MAX_CREDIT_S = 600  # 10 minutes per attempt
AUTO_SUBMIT_AFTER_S = 60  # the job submits an attempt this long after deadline + credit
WARNINGS_S = (600, 120)


@dataclass(frozen=True)
class Clock:
    deadline_at: datetime | None
    disconnect_credit_s: int = 0
    sandbox_pause_s: int = 0

    def effective_deadline(self) -> datetime | None:
        """Where the clock really ends: the stored deadline already contains granted credit."""
        return self.deadline_at

    def remaining_s(self, now: datetime) -> int | None:
        if self.deadline_at is None:
            return None
        return max(0, int((self.deadline_at - now).total_seconds()))

    def expired(self, now: datetime) -> bool:
        return self.deadline_at is not None and now >= self.deadline_at


def duration_s(base_minutes: int, extra_time_pct: int = 0) -> int:
    """Exam length in seconds with an accessibility extension of 25 % or 50 %."""
    return round(base_minutes * 60 * (1 + extra_time_pct / 100))


def heartbeat_credit(last_seen: datetime | None, now: datetime, already_credited_s: int) -> int:
    """Seconds to add to the deadline for a heartbeat arriving ``now`` after ``last_seen``.

    ``already_credited_s`` is what this attempt got so far; the total never passes MAX_CREDIT_S.
    """
    if last_seen is None:
        return 0
    gap = (now - last_seen).total_seconds() - HEARTBEAT_S
    if gap <= GRACE_S:
        return 0
    return int(max(0, min(gap, MAX_CREDIT_S - already_credited_s)))


def extend(deadline: datetime, seconds: int) -> datetime:
    return deadline + timedelta(seconds=seconds)


def should_auto_submit(deadline: datetime | None, now: datetime) -> bool:
    """The scheduled job submits an in-progress attempt one minute after its (credited) deadline."""
    return deadline is not None and now >= deadline + timedelta(seconds=AUTO_SUBMIT_AFTER_S)


def warnings_due(remaining_s: int | None, sent: set[int]) -> list[int]:
    """Which of the 10-minute and 2-minute warnings the stream should emit now."""
    if remaining_s is None:
        return []
    return [w for w in WARNINGS_S if remaining_s <= w and w not in sent]
