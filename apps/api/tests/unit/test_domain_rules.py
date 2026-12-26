"""The product rules of the spec as plain functions: timer credit, retakes, quiet hours, the practice quota."""

from datetime import UTC, datetime, time, timedelta

import pytest

from tavan_api.domain import quiet_hours, quotas, resume, retake, timer

T0 = datetime(2026, 11, 1, 6, 30, tzinfo=UTC)  # 10:00 in Tehran


class TestTimer:
    def test_extra_time_is_a_percentage_of_the_exam(self) -> None:
        assert timer.duration_s(40) == 2400
        assert timer.duration_s(40, 25) == 3000
        assert timer.duration_s(40, 50) == 3600

    def test_a_jitter_gap_is_not_credited(self) -> None:
        assert (
            timer.heartbeat_credit(T0, T0 + timedelta(seconds=timer.HEARTBEAT_S + timer.GRACE_S), 0)
            == 0
        )

    def test_an_outage_is_credited_by_its_length(self) -> None:
        gap = timedelta(seconds=timer.HEARTBEAT_S + 200)
        assert timer.heartbeat_credit(T0, T0 + gap, 0) == 200

    def test_a_five_minute_outage_costs_nothing_and_ten_is_the_ceiling(self) -> None:
        five = timer.heartbeat_credit(T0, T0 + timedelta(seconds=timer.HEARTBEAT_S + 300), 0)
        assert five == 300
        assert timer.heartbeat_credit(T0, T0 + timedelta(hours=1), 0) == timer.MAX_CREDIT_S
        assert (
            timer.heartbeat_credit(T0, T0 + timedelta(hours=1), 500) == 100
        )  # what is left of the 10 minutes
        assert timer.heartbeat_credit(T0, T0 + timedelta(hours=1), timer.MAX_CREDIT_S) == 0

    def test_the_first_heartbeat_has_nothing_to_credit(self) -> None:
        assert timer.heartbeat_credit(None, T0, 0) == 0

    def test_an_expired_attempt_is_submitted_a_minute_after_its_credited_deadline(self) -> None:
        deadline = T0
        assert not timer.should_auto_submit(deadline, T0 + timedelta(seconds=59))
        assert timer.should_auto_submit(deadline, T0 + timedelta(seconds=60))
        assert not timer.should_auto_submit(None, T0)  # untimed (practice) is never auto-submitted

    def test_warnings_at_ten_and_two_minutes_fire_once(self) -> None:
        assert timer.warnings_due(700, set()) == []
        assert timer.warnings_due(600, set()) == [600]
        assert timer.warnings_due(100, {600}) == [120]
        assert timer.warnings_due(100, {600, 120}) == []
        assert timer.warnings_due(None, set()) == []


class TestRetake:
    def test_first_attempt_is_free_to_start(self) -> None:
        assert retake.check([], T0) == (True, None, None)

    def test_after_failing_there_is_a_thirty_day_gap(self) -> None:
        failed = retake.PastAttempt(started_at=T0 - timedelta(days=10), passed=False)
        ok, reason, available = retake.check([failed], T0)
        assert (ok, reason) == (False, "retake-cooldown")
        assert available == failed.started_at + timedelta(days=30)
        assert retake.check([failed], T0 + timedelta(days=21))[0]

    def test_at_most_three_attempts_in_twelve_months(self) -> None:
        past = [
            retake.PastAttempt(started_at=T0 - timedelta(days=d), passed=False)
            for d in (300, 200, 100)
        ]
        ok, reason, available = retake.check(past, T0)
        assert (ok, reason) == (False, "retake-cooldown")
        assert available == past[0].started_at + timedelta(days=365)

    def test_a_voided_attempt_never_counts_and_retake_is_immediate(self) -> None:
        voided = retake.PastAttempt(started_at=T0 - timedelta(days=1), passed=False, voided=True)
        assert retake.check([voided], T0) == (True, None, None)

    def test_a_holder_goes_for_a_higher_level_after_thirty_days(self) -> None:
        passed = retake.PastAttempt(started_at=T0 - timedelta(days=5), passed=True)
        assert retake.check([passed], T0)[0]  # a pass is not a cooldown by itself
        assert not retake.check([passed], T0, holds_badge_at_lower_level=True)[0]

    def test_prices(self) -> None:
        assert retake.price_for(1_490_000) == 1_490_000
        assert retake.price_for(1_490_000, retake=True) == 745_000  # 50 % off
        assert retake.price_for(1_490_000, renewal=True) == 1_043_000  # 30 % off
        assert retake.price_for(1_490_000, free=True) == 0


class TestQuietHours:
    def at(self, hour: int, minute: int = 0) -> datetime:
        return datetime(2026, 11, 1, hour, minute, tzinfo=UTC) - timedelta(
            hours=3, minutes=30
        )  # Tehran wall clock, as UTC

    def test_the_night_in_tehran_is_quiet(self) -> None:
        assert quiet_hours.in_quiet_hours(self.at(23))
        assert quiet_hours.in_quiet_hours(self.at(3))
        assert quiet_hours.in_quiet_hours(self.at(7, 59))
        assert not quiet_hours.in_quiet_hours(self.at(8))
        assert not quiet_hours.in_quiet_hours(self.at(21, 59))

    def test_a_reminder_in_the_day_is_left_alone_unless_the_deadline_passed(self) -> None:
        now = self.at(9)
        assert quiet_hours.schedule(
            self.at(15), deadline=self.at(15) + timedelta(days=1), now=now
        ) == self.at(15)
        assert quiet_hours.schedule(self.at(15), deadline=self.at(14), now=now) is None

    def test_a_reminder_at_night_moves_to_the_evening_before_or_the_morning(self) -> None:
        now = self.at(9)
        deadline = now + timedelta(days=3)
        moved = quiet_hours.schedule(self.at(23), deadline=deadline, now=now)
        assert moved is not None and not quiet_hours.in_quiet_hours(moved)

    def test_the_evening_before_is_used_when_the_deadline_leaves_room(self) -> None:
        now = self.at(9)
        sent = quiet_hours.schedule(self.at(23), deadline=self.at(23, 10), now=now)
        assert sent is not None and sent < self.at(22)  # one minute before the quiet period starts

    def test_a_reminder_with_no_time_left_is_dropped(self) -> None:
        now = self.at(9)
        assert quiet_hours.schedule(self.at(23), deadline=self.at(22, 20), now=now) is None


class TestPracticeQuota:
    def test_the_month_turns_at_tehran_midnight_of_the_jalali_month(self) -> None:
        start, end = quotas.month_window(datetime(2026, 12, 17, 12, tzinfo=UTC))  # 26 Azar 1405
        assert start == datetime(2026, 11, 21, 20, 30, tzinfo=UTC)  # 1 Azar 00:00 Tehran
        assert end == datetime(2026, 12, 21, 20, 30, tzinfo=UTC)  # 1 Dey 00:00 Tehran

    def test_allowances(self) -> None:
        assert quotas.allowance(False) == 5
        assert quotas.allowance(True) == 100

    @pytest.mark.parametrize(
        ("answered", "status", "counted"),
        [
            (0, "abandoned", False),
            (1, "abandoned", False),
            (2, "abandoned", True),
            (0, "scored", True),
        ],
    )
    def test_an_abandoned_attempt_with_under_two_answers_is_not_counted(
        self, answered: int, status: str, counted: bool
    ) -> None:
        assert quotas.counts(answered, status) is counted


class TestResume:
    def test_codes_are_six_digits_and_expire_after_ten_minutes(self) -> None:
        code = resume.new_code()
        assert len(code) == 6 and code.isdigit()
        assert not resume.expired(T0 + resume.CODE_TTL, T0)
        assert resume.expired(T0, T0 + resume.CODE_TTL + timedelta(seconds=1))
        assert resume.expired(None, T0)


def test_time_import_is_used() -> None:
    assert time(22, 0) == quiet_hours.DEFAULT_QUIET[0]
