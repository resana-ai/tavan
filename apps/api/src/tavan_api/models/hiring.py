"""Employer side: assessments, invitations, public links, settings and webhook mappings."""

from datetime import datetime
from typing import Any

from sqlalchemy import Index, Integer, String, Text, text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from tavan_api.db import Base, TenantMixin, TimestampMixin, VersionMixin


class Assessment(TenantMixin, TimestampMixin, VersionMixin, Base):
    """An employer's assessment: library tests and own questions in a fixed order (spec §3)."""

    __tablename__ = "assessments"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(10), default="draft")  # draft | active | archived
    components: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    settings: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    total_minutes: Mapped[int] = mapped_column(Integer, default=0)
    skills: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    parent_id: Mapped[str | None] = mapped_column(String(40), default=None)
    created_by: Mapped[str | None] = mapped_column(String(40), default=None)
    published_at: Mapped[datetime | None] = mapped_column(default=None)
    # frozen at publish: the item versions of every library component (the invitation pins this)
    snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSONB, default=None)


class OrgSettings(TenantMixin, TimestampMixin, VersionMixin, Base):
    __tablename__ = "org_settings"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # = tenant_id
    default_deadline_days: Mapped[int] = mapped_column(Integer, default=7)
    reminders: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=lambda: {"before_deadline_hours": 24, "after_invite_hours": None}
    )
    quiet_hours: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=lambda: {"start": "22:00", "end": "08:00"}
    )
    ai_policy_default: Mapped[str] = mapped_column(String(30), default="not_allowed")
    accept_badges_default: Mapped[bool] = mapped_column(default=False)
    candidate_feedback: Mapped[str] = mapped_column(String(24), default="level_and_sections")
    essay_review_sla_days: Mapped[int] = mapped_column(Integer, default=5)
    results_visible_to: Mapped[list[str]] = mapped_column(
        ARRAY(String), default=lambda: ["recruiter", "hiring_manager"]
    )
    retention_months: Mapped[int] = mapped_column(Integer, default=12)
    self_review_allowed: Mapped[bool] = mapped_column(default=False)


class Invitation(TenantMixin, TimestampMixin, Base):
    """One candidate invited to one assessment. Contact details are encrypted; ``contact_hmac``
    finds duplicates without ever storing or exposing the raw value."""

    __tablename__ = "invitations"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    assessment_id: Mapped[str] = mapped_column(String(40), index=True)
    assessment_version: Mapped[int] = mapped_column(Integer, default=1)
    contact_hmac: Mapped[str] = mapped_column(String(64))
    contact_enc: Mapped[str | None] = mapped_column(Text, default=None)
    name_enc: Mapped[str | None] = mapped_column(Text, default=None)
    channel: Mapped[str] = mapped_column(String(10))  # email | sms | telegram | bale | link
    user_id: Mapped[str | None] = mapped_column(String(40), default=None)
    external_ref: Mapped[str | None] = mapped_column(String(120), default=None, index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    status: Mapped[str] = mapped_column(String(12), default="created")
    deadline_at: Mapped[datetime] = mapped_column()
    original_deadline_at: Mapped[datetime | None] = mapped_column(default=None)
    sent_at: Mapped[datetime | None] = mapped_column(default=None)
    opened_at: Mapped[datetime | None] = mapped_column(default=None)
    started_at: Mapped[datetime | None] = mapped_column(default=None)
    completed_at: Mapped[datetime | None] = mapped_column(default=None)
    resend_count: Mapped[int] = mapped_column(Integer, default=0)
    reminders_sent: Mapped[int] = mapped_column(Integer, default=0)
    last_reminder_at: Mapped[datetime | None] = mapped_column(default=None)
    consent_at: Mapped[datetime | None] = mapped_column(default=None)  # result sharing (spec §3)
    consent_grant_id: Mapped[str | None] = mapped_column(String(80), default=None)
    message: Mapped[str | None] = mapped_column(String(500), default=None)
    locale: Mapped[str] = mapped_column(String(2), default="fa")
    public_link_id: Mapped[str | None] = mapped_column(String(40), default=None)
    history: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)  # sends, status

    __table_args__ = (
        # one active invitation per person per assessment
        Index(
            "uq_invitation_active",
            "assessment_id",
            "contact_hmac",
            unique=True,
            postgresql_where=text("status NOT IN ('cancelled', 'expired', 'withdrawn')"),
        ),
    )


class PublicLink(TenantMixin, TimestampMixin, Base):
    __tablename__ = "public_links"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    assessment_id: Mapped[str] = mapped_column(String(40), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    max_attempts: Mapped[int | None] = mapped_column(Integer, default=None)
    used_count: Mapped[int] = mapped_column(Integer, default=0)
    expires_at: Mapped[datetime | None] = mapped_column(default=None)
    require_otp: Mapped[bool] = mapped_column(default=True)
    status: Mapped[str] = mapped_column(String(8), default="active")  # active | closed
    label: Mapped[str | None] = mapped_column(String(120), default=None)


class ExtensionRequest(TenantMixin, TimestampMixin, Base):
    __tablename__ = "extension_requests"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    invitation_id: Mapped[str] = mapped_column(String(40), index=True)
    reason: Mapped[str] = mapped_column(String(500))
    requested_days: Mapped[int] = mapped_column(Integer, default=3)
    status: Mapped[str] = mapped_column(String(10), default="pending")
    decided_by: Mapped[str | None] = mapped_column(String(40), default=None)
    decided_at: Mapped[datetime | None] = mapped_column(default=None)


class Webhook(TenantMixin, TimestampMixin, Base):
    """Maps Tavan's events to a subscription in Core's ``integrations`` (URL and secret live there)."""

    __tablename__ = "webhooks"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    subscription_id: Mapped[str] = mapped_column(String(80))
    events: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    status: Mapped[str] = mapped_column(String(10), default="active")
    url_host: Mapped[str | None] = mapped_column(String(200), default=None)  # for display only


class OrgMemberRole(TenantMixin, TimestampMixin, Base):
    """Tavan's two product roles that the organisation's admin gives to members (spec §3)."""

    __tablename__ = "member_roles"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(40), index=True)
    role: Mapped[str] = mapped_column(String(10))  # author | reviewer
    granted_by: Mapped[str | None] = mapped_column(String(40), default=None)

    __table_args__ = (Index("uq_member_role", "tenant_id", "user_id", "role", unique=True),)
