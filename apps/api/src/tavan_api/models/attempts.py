"""Attempts, answers, code runs, devices and consents."""

from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, Index, Integer, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from tavan_api.db import Base, TenantMixin, TimestampMixin, VersionMixin


class Attempt(TenantMixin, TimestampMixin, VersionMixin, Base):
    __tablename__ = "attempts"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    mode: Mapped[str] = mapped_column(String(12))  # practice | employer | badge_exam | preview
    user_id: Mapped[str | None] = mapped_column(String(40), default=None, index=True)
    candidate_ref: Mapped[str] = mapped_column(String(80), index=True)  # user id or invitation id
    invitation_id: Mapped[str | None] = mapped_column(String(40), default=None)
    assessment_id: Mapped[str | None] = mapped_column(String(40), default=None, index=True)
    assessment_version: Mapped[int | None] = mapped_column(Integer, default=None)
    test_id: Mapped[str | None] = mapped_column(String(40), default=None, index=True)
    test_version: Mapped[int | None] = mapped_column(Integer, default=None)
    external_ref: Mapped[str | None] = mapped_column(String(120), default=None, index=True)
    # the exact questions of this attempt: [{section, n, item_id, item_version, seed}]
    plan: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    sections: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    seed: Mapped[int] = mapped_column(BigInteger, default=0)
    status: Mapped[str] = mapped_column(String(18), default="in_progress")
    completion: Mapped[str | None] = mapped_column(String(14), default=None)  # submitted | auto_…
    started_at: Mapped[datetime] = mapped_column()
    deadline_at: Mapped[datetime | None] = mapped_column(default=None)  # None = untimed practice
    base_duration_s: Mapped[int] = mapped_column(Integer, default=0)
    extra_time_pct: Mapped[int] = mapped_column(Integer, default=0)  # accommodation
    disconnect_credit_s: Mapped[int] = mapped_column(Integer, default=0)  # granted so far (≤ 600)
    sandbox_pause_s: Mapped[int] = mapped_column(Integer, default=0)  # coding-timer credit
    sandbox_down_since: Mapped[datetime | None] = mapped_column(default=None)
    summary: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict
    )  # answered counts, warnings sent
    last_heartbeat_at: Mapped[datetime | None] = mapped_column(default=None)
    submitted_at: Mapped[datetime | None] = mapped_column(default=None)
    paused_at: Mapped[datetime | None] = mapped_column(default=None)
    last_activity_at: Mapped[datetime] = mapped_column()
    run_count: Mapped[int] = mapped_column(Integer, default=0)
    locale: Mapped[str] = mapped_column(String(2), default="fa")
    low_bandwidth: Mapped[bool] = mapped_column(default=False)
    simulate: Mapped[bool] = mapped_column(default=False)  # practice with the exam timer
    feedback_mode: Mapped[str] = mapped_column(String(12), default="per_item")
    device_hash: Mapped[str | None] = mapped_column(String(64), default=None)
    retake_of: Mapped[str | None] = mapped_column(String(40), default=None)
    voided_reason: Mapped[str | None] = mapped_column(String(200), default=None)

    __table_args__ = (
        Index(
            "uq_attempt_invitation",
            "invitation_id",
            unique=True,
            postgresql_where=text("mode = 'employer' AND invitation_id IS NOT NULL"),
        ),
        Index(
            "ix_attempts_open_deadline",
            "deadline_at",
            postgresql_where=text("status = 'in_progress'"),
        ),
    )


class Response(TenantMixin, VersionMixin, Base):
    """One answer per question, versioned for ``If-Match`` (spec §6)."""

    __tablename__ = "responses"

    attempt_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    item_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    item_version: Mapped[int] = mapped_column(Integer)
    answer: Mapped[dict[str, Any] | None] = mapped_column(JSONB, default=None)
    code: Mapped[str | None] = mapped_column(Text, default=None)
    language: Mapped[str | None] = mapped_column(String(16), default=None)
    codes: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)  # language → code
    marked: Mapped[bool] = mapped_column(default=False)
    saved_at: Mapped[datetime] = mapped_column()
    client_saved_at: Mapped[datetime | None] = mapped_column(default=None)
    queued_offline: Mapped[bool] = mapped_column(default=False)
    history: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)  # last saves, timing


class DeviceSession(TenantMixin, TimestampMixin, Base):
    __tablename__ = "device_sessions"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    attempt_id: Mapped[str] = mapped_column(String(40), index=True)
    device_hash: Mapped[str] = mapped_column(String(64))
    started_at: Mapped[datetime] = mapped_column()
    locked_at: Mapped[datetime | None] = mapped_column(default=None)
    resume_code_hash: Mapped[str | None] = mapped_column(String(64), default=None)
    resume_code_expires_at: Mapped[datetime | None] = mapped_column(default=None)


class Run(TenantMixin, TimestampMixin, Base):
    """One sandbox execution. Hidden-test runs keep verdicts only (never output)."""

    __tablename__ = "runs"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    attempt_id: Mapped[str] = mapped_column(String(40), index=True)
    item_id: Mapped[str] = mapped_column(String(40))
    item_version: Mapped[int] = mapped_column(Integer, default=1)
    kind: Mapped[str] = mapped_column(String(8))  # sample | hidden | custom
    language: Mapped[str] = mapped_column(String(16))
    source_hash: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(10), default="queued")  # queued|done|error
    verdict: Mapped[str | None] = mapped_column(String(4), default=None)
    verdicts: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    cpu_ms: Mapped[int] = mapped_column(Integer, default=0)
    mem_kb: Mapped[int] = mapped_column(Integer, default=0)
    passed_weight: Mapped[int] = mapped_column(Integer, default=0)
    total_weight: Mapped[int] = mapped_column(Integer, default=0)
    output: Mapped[dict[str, Any] | None] = mapped_column(JSONB, default=None)  # sample/custom only
    finished_at: Mapped[datetime | None] = mapped_column(default=None)


class AttemptSignal(TenantMixin, Base):
    """Integrity signals batched by the player: paste size, tab leaves, fullscreen exits. Never
    keystrokes, clipboard contents, screens or images (spec §10)."""

    __tablename__ = "attempt_signals"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    attempt_id: Mapped[str] = mapped_column(String(40), index=True)
    kind: Mapped[str] = mapped_column(String(20))  # paste | tab_hidden | fullscreen_exit | blur
    item_id: Mapped[str | None] = mapped_column(String(40), default=None)
    value: Mapped[int] = mapped_column(Integer, default=0)  # characters or milliseconds
    at: Mapped[datetime] = mapped_column()


class Consent(TenantMixin, TimestampMixin, Base):
    """The candidate agreed to share the result with this organisation (and only it)."""

    __tablename__ = "consents"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    invitation_id: Mapped[str] = mapped_column(String(40), index=True)
    subject: Mapped[str] = mapped_column(String(80))
    purpose: Mapped[str] = mapped_column(String(40), default="share_assessment_result")
    grant_id: Mapped[str | None] = mapped_column(String(80), default=None)
    revoked_at: Mapped[datetime | None] = mapped_column(default=None)


class Accommodation(TenantMixin, TimestampMixin, Base):
    """Extra time or breaks; the employer sees only "time per accessibility setting"."""

    __tablename__ = "accommodations"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    attempt_id: Mapped[str | None] = mapped_column(String(40), default=None, index=True)
    user_id: Mapped[str] = mapped_column(String(40), index=True)
    invitation_id: Mapped[str | None] = mapped_column(String(40), default=None)
    type: Mapped[str] = mapped_column(String(14))  # extra_time_25 | extra_time_50 | breaks
    status: Mapped[str] = mapped_column(String(10), default="pending")
    approved_by: Mapped[str | None] = mapped_column(String(40), default=None)
    decided_at: Mapped[datetime | None] = mapped_column(default=None)
    reason_enc: Mapped[str | None] = mapped_column(Text, default=None)  # never shown to employers


class ExamCredit(TenantMixin, TimestampMixin, Base):
    """A bought (or granted) badge-exam entry: valid 90 days, one use, refundable until started."""

    __tablename__ = "exam_credits"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(40), index=True)
    test_id: Mapped[str] = mapped_column(String(40))
    source: Mapped[str] = mapped_column(String(14))  # purchase | free_retake | renewal | grant
    amount_irr: Mapped[int] = mapped_column(Integer, default=0)
    external_payment_id: Mapped[str | None] = mapped_column(String(80), default=None)
    expires_at: Mapped[datetime] = mapped_column()
    used_attempt_id: Mapped[str | None] = mapped_column(String(40), default=None)
    refunded_at: Mapped[datetime | None] = mapped_column(default=None)


class UserSettings(TenantMixin, TimestampMixin, VersionMixin, Base):
    __tablename__ = "user_settings"

    user_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    practice_feedback_mode: Mapped[str] = mapped_column(String(12), default="per_item")
    badge_default_visibility: Mapped[str] = mapped_column(String(8), default="link")
    notification_channels: Mapped[list[str]] = mapped_column(
        JSONB, default=lambda: ["email", "in_app"]
    )
    locale: Mapped[str] = mapped_column(String(2), default="fa")
    plus: Mapped[bool] = mapped_column(default=False)
