"""The human review queue: essay grades, integrity decisions, appeals (spec §3)."""

from datetime import datetime
from typing import Any

from sqlalchemy import Float, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from tavan_api.db import Base, TenantMixin, TimestampMixin


class ReviewTask(TenantMixin, TimestampMixin, Base):
    __tablename__ = "review_tasks"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    kind: Mapped[str] = mapped_column(String(14))  # essay_grade|integrity|appeal|item_review|…
    subject_id: Mapped[str] = mapped_column(String(100), index=True)  # attempt, item, report …
    attempt_id: Mapped[str | None] = mapped_column(String(40), default=None, index=True)
    assignee_id: Mapped[str | None] = mapped_column(String(40), default=None)
    due_at: Mapped[datetime] = mapped_column()
    status: Mapped[str] = mapped_column(String(10), default="open")  # open|claimed|done|escalated
    outcome: Mapped[str | None] = mapped_column(String(40), default=None)
    scope: Mapped[str] = mapped_column(String(8), default="org")  # org | ops (Tavan's own team)
    meta: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    done_at: Mapped[datetime | None] = mapped_column(default=None)

    __table_args__ = (Index("ix_review_open", "tenant_id", "status", "kind", "due_at"),)


class EssayGrade(TenantMixin, TimestampMixin, Base):
    """A reviewer's (or the AI's suggested) rubric score for one essay answer. Revisions are kept."""

    __tablename__ = "essay_grades"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    attempt_id: Mapped[str] = mapped_column(String(40), index=True)
    item_id: Mapped[str] = mapped_column(String(40))
    source: Mapped[str] = mapped_column(String(14))  # ai_suggested | human | second | third
    criteria: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, default=list
    )  # [{id,score,quote}]
    total: Mapped[float] = mapped_column(Float)
    max_total: Mapped[float] = mapped_column(Float)
    reviewer_id: Mapped[str | None] = mapped_column(String(40), default=None)
    reason: Mapped[str | None] = mapped_column(String(1000), default=None)  # needed for corrections
    supersedes: Mapped[str | None] = mapped_column(String(40), default=None)
    model_version: Mapped[str | None] = mapped_column(String(80), default=None)


class IntegrityDecision(TenantMixin, TimestampMixin, Base):
    """A reviewer's decision on an integrity flag. Only a person ever writes this table."""

    __tablename__ = "integrity_decisions"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    attempt_id: Mapped[str] = mapped_column(String(40), index=True)
    decision: Mapped[str] = mapped_column(String(22))  # cleared | confirmed_violation | voided
    reviewer_id: Mapped[str] = mapped_column(String(40))
    reason: Mapped[str] = mapped_column(String(1000))
    appeal_id: Mapped[str | None] = mapped_column(String(40), default=None)
    final: Mapped[bool] = mapped_column(default=False)  # the second reviewer's word is final


class CandidateStatement(TenantMixin, TimestampMixin, Base):
    __tablename__ = "candidate_statements"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    attempt_id: Mapped[str] = mapped_column(String(40), index=True)
    text_enc: Mapped[str] = mapped_column(Text)


class Appeal(TenantMixin, TimestampMixin, Base):
    __tablename__ = "appeals"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    attempt_id: Mapped[str] = mapped_column(String(40), index=True)
    kind: Mapped[str] = mapped_column(String(10))  # grade | integrity
    statement_enc: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(10), default="open")  # open|upheld|overturned
    decided_by: Mapped[str | None] = mapped_column(String(40), default=None)
    decided_at: Mapped[datetime | None] = mapped_column(default=None)
    first_reviewer_id: Mapped[str | None] = mapped_column(String(40), default=None)
    decision_reason: Mapped[str | None] = mapped_column(String(1000), default=None)


class BadgeIssueBlock(TenantMixin, Base):
    """Marks attempts that must not become badges until a human decides (open appeal …)."""

    __tablename__ = "badge_blocks"

    attempt_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    reason: Mapped[str] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column()
    count: Mapped[int] = mapped_column(Integer, default=1)
