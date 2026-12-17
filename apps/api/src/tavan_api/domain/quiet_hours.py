"""Quiet hours (default 22:00–08:00 Tehran): scheduled messages never land inside them.

A message whose time falls in quiet hours moves to the nearest allowed minute: the last one before
they start (so the 2-hour reminder of an early-morning slot goes out the evening before) or the
first one after them, as long as that is still before the slot; otherwise it is dropped
(spec §2 s5, §4 scheduler "messages"). OTP codes and replies to the person's own action are exempt.
"""

from datetime import datetime, time, timedelta

from tavan_api.domain.display import TEHRAN

DEFAULT_QUIET = (time(22, 0), time(8, 0))
LEAD = timedelta(minutes=30)


def in_quiet_hours(at: datetime, quiet: tuple[time, time] = DEFAULT_QUIET) -> bool:
    t = at.astimezone(TEHRAN).time()
    start, end = quiet
    return (t >= start or t < end) if start > end else (start <= t < end)


def _quiet_start_before(local: datetime, quiet: tuple[time, time]) -> datetime:
    start, end = quiet
    candidate = local.replace(hour=start.hour, minute=start.minute, second=0, microsecond=0)
    if start > end and local.time() < end:
        candidate -= timedelta(days=1)  # we are after midnight: quiet began last evening
    return candidate


def _quiet_end_after(local: datetime, quiet: tuple[time, time]) -> datetime:
    start, end = quiet
    candidate = local.replace(hour=end.hour, minute=end.minute, second=0, microsecond=0)
    if start > end and local.time() >= start:
        candidate += timedelta(days=1)
    return candidate


def schedule(
    desired: datetime,
    *,
    deadline: datetime,
    now: datetime,
    quiet: tuple[time, time] = DEFAULT_QUIET,
) -> datetime | None:
    """When to actually send a message wanted at ``desired`` that is useless after ``deadline``."""
    if not in_quiet_hours(desired, quiet):
        return desired if desired < deadline else None
    local = desired.astimezone(TEHRAN)
    options = []
    before = _quiet_start_before(local, quiet) - timedelta(minutes=1)
    if now < before < deadline - LEAD:
        options.append(before)
    after = _quiet_end_after(local, quiet)
    if after < deadline - LEAD:
        options.append(max(after, now))
    return min(options, key=lambda at: abs(at - desired)) if options else None
