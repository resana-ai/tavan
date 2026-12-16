"""Payloads (``data``) of every event Tavan publishes: ids, statuses and times only, never a name,
a contact, an answer or a score (spec §9, README §7). The grader publishes ``attempt.scored``, the
API the rest; both build their payloads from these models so the JSON Schemas in
``contracts/events/`` and the code cannot drift apart."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

IntegrityLevel = Literal["clear", "needs_review", "cleared", "confirmed_violation"]


class EventData(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class AttemptCompleted(EventData):
    """An attempt was submitted or auto-submitted; the score is not ready yet."""

    attempt_id: str
    mode: Literal["practice", "employer", "badge_exam"]
    assessment_id: str | None = None
    invitation_id: str | None = None
    tenant_id: str | None = None
    external_ref: str | None = None
    completion: Literal["submitted", "auto_submitted"]
    completed_at: datetime


class AttemptScored(EventData):
    """A final score, a provisional one, or a correction (``revision`` + 1). No score in the event."""

    attempt_id: str
    mode: Literal["practice", "employer", "badge_exam"]
    tenant_id: str | None = None
    external_ref: str | None = None
    integrity_level: IntegrityLevel
    human_review_pending: bool
    revision: int
    report_url: str


class BadgeIssued(EventData):
    """A badge was issued to a person (personal: never sent to an organisation's webhook)."""

    badge_id: str
    user_id: str
    achievement_id: str
    level: Literal["basic", "intermediate", "advanced"]
    visibility: Literal["public", "link", "private"]
    verify_url: str


class BadgeRevoked(EventData):
    badge_id: str
    user_id: str
    reason_code: Literal["integrity", "key_error", "holder_request", "account_deleted"]
    revoked_at: datetime


class InvitationStatusChanged(EventData):
    """Opened, started, expired, withdrawn or cancelled: the ATS moves the candidate's stage."""

    invitation_id: str
    assessment_id: str
    tenant_id: str
    external_ref: str | None = None
    status: Literal["opened", "started", "expired", "withdrawn", "cancelled"]
    changed_at: datetime


EVENTS: dict[str, type[EventData]] = {
    "tavan.attempt.completed": AttemptCompleted,
    "tavan.attempt.scored": AttemptScored,
    "tavan.badge.issued": BadgeIssued,
    "tavan.badge.revoked": BadgeRevoked,
    "tavan.invitation.status_changed": InvitationStatusChanged,
}
