"""The question bank, the library tests and the achievements they award (spec §5).

``tenant_id`` is ``library`` for Tavan's own content (readable by every tenant, written only by the
content team's system session) and an organisation id for an employer's own questions.
Answer keys and hidden tests are encrypted with their own key and never serialised into a response
a candidate or an employer can read (``tests/integration/test_no_secrets.py`` proves it).
"""

from datetime import datetime
from typing import Any

from sqlalchemy import Float, ForeignKeyConstraint, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from tavan_api.db import Base, TenantMixin, TimestampMixin

ITEM_TYPES = ("mcq_single", "mcq_multi", "numeric", "short", "essay", "code", "sql")
ITEM_STATUSES = ("draft", "in_review", "pilot", "active", "retired")


class Item(TenantMixin, TimestampMixin, Base):
    """A versioned question. Editing an ``active`` item makes version + 1 (spec §3)."""

    __tablename__ = "items"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    version: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    type: Mapped[str] = mapped_column(String(16))
    pool: Mapped[str] = mapped_column(String(12), default="org")  # library | practice | org
    skill_ids: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    lang: Mapped[str] = mapped_column(String(2), default="fa")
    title: Mapped[str] = mapped_column(String(200), default="")
    body_md: Mapped[str] = mapped_column(Text)
    options: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    answer_key_enc: Mapped[str | None] = mapped_column(Text, default=None)  # secret
    rubric: Mapped[dict[str, Any] | None] = mapped_column(JSONB, default=None)  # essay criteria
    params: Mapped[dict[str, Any] | None] = mapped_column(JSONB, default=None)  # parametric item
    explanation_md: Mapped[str | None] = mapped_column(Text, default=None)  # practice pool only
    alt_text: Mapped[str | None] = mapped_column(String(500), default=None)
    attachments: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    difficulty: Mapped[str] = mapped_column(String(12), default="medium")
    points: Mapped[float] = mapped_column(Float, default=1.0)
    irt_a: Mapped[float | None] = mapped_column(Float, default=None)
    irt_b: Mapped[float | None] = mapped_column(Float, default=None)
    exposure_count: Mapped[int] = mapped_column(Integer, default=0)
    exposure_cap: Mapped[int] = mapped_column(Integer, default=5000)
    status: Mapped[str] = mapped_column(String(12), default="draft")
    origin: Mapped[str] = mapped_column(String(12), default="human")  # human | ai_drafted | seed
    author_id: Mapped[str | None] = mapped_column(String(40), default=None)
    reviewed_by: Mapped[str | None] = mapped_column(String(40), default=None)
    bias_flags: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    dedupe_key: Mapped[str | None] = mapped_column(String(64), default=None)

    __table_args__ = (
        Index("ix_items_skills", "skill_ids", postgresql_using="gin"),
        Index("ix_items_tenant_status", "tenant_id", "status", "pool"),
    )


class CodingTask(TenantMixin, TimestampMixin, Base):
    """The programming half of a ``code`` or ``sql`` item."""

    __tablename__ = "coding_tasks"

    item_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    item_version: Mapped[int] = mapped_column(Integer, primary_key=True)
    languages: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    starter_code: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)  # language → code
    sample_tests: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)  # visible
    hidden_tests_enc: Mapped[str | None] = mapped_column(Text, default=None)  # secret
    checker: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    limits: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    sql_schema: Mapped[str | None] = mapped_column(Text, default=None)  # sample database script
    similarity_threshold: Mapped[float] = mapped_column(Float, default=0.8)

    __table_args__ = (
        ForeignKeyConstraint(
            ["item_id", "item_version"], ["tavan_api.items.id", "tavan_api.items.version"]
        ),
    )


class Test(TenantMixin, TimestampMixin, Base):
    """A library test for one skill and level (also the badge exam of that skill)."""

    __tablename__ = "tests"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    slug: Mapped[str] = mapped_column(String(80), unique=True)
    skill_id: Mapped[str] = mapped_column(String(80), index=True)
    level: Mapped[str] = mapped_column(String(14))  # basic | intermediate | advanced
    title_fa: Mapped[str] = mapped_column(String(200))
    title_en: Mapped[str] = mapped_column(String(200))
    summary_fa: Mapped[str] = mapped_column(Text, default="")
    summary_en: Mapped[str] = mapped_column(Text, default="")
    languages: Mapped[list[str]] = mapped_column(ARRAY(String), default=lambda: ["fa"])
    category: Mapped[str] = mapped_column(String(40), default="general")
    has_coding: Mapped[bool] = mapped_column(default=False)
    status: Mapped[str] = mapped_column(String(12), default="draft")  # draft|active|retired
    current_version: Mapped[int] = mapped_column(Integer, default=1)
    price_irr: Mapped[int] = mapped_column(Integer, default=0)
    validity_months: Mapped[int] = mapped_column(Integer, default=24)
    calibrated_attempts: Mapped[int] = mapped_column(Integer, default=0)
    achievement_id: Mapped[str | None] = mapped_column(String(40), default=None)
    signals: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)


class TestVersion(TenantMixin, TimestampMixin, Base):
    """An immutable snapshot of a blueprint; every attempt is pinned to one (spec §3)."""

    __tablename__ = "test_versions"

    test_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    blueprint: Mapped[dict[str, Any]] = mapped_column(JSONB)  # sections, pools, counts, tools
    duration_min: Mapped[int] = mapped_column(Integer)
    cut_score: Mapped[float] = mapped_column(Float, default=60.0)
    levels: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)  # level → min scaled
    angoff: Mapped[dict[str, Any] | None] = mapped_column(JSONB, default=None)
    notes: Mapped[str | None] = mapped_column(String(500), default=None)


class Achievement(TenantMixin, TimestampMixin, Base):
    __tablename__ = "achievements"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    name_fa: Mapped[str] = mapped_column(String(200))
    name_en: Mapped[str] = mapped_column(String(200))
    criteria_md: Mapped[str] = mapped_column(Text)
    skill_ids: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    alignment: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)  # ESCO
    image: Mapped[str | None] = mapped_column(String(200), default=None)
    validity_months: Mapped[int] = mapped_column(Integer, default=24)
    test_id: Mapped[str | None] = mapped_column(String(40), default=None)


class RoleTemplate(TenantMixin, TimestampMixin, Base):
    __tablename__ = "role_templates"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    title_fa: Mapped[str] = mapped_column(String(160))
    title_en: Mapped[str] = mapped_column(String(160))
    skill_ids: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    components: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    weights: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)


class CsvImport(TenantMixin, TimestampMixin, Base):
    """Bulk question or invitation import with a per-row report (spec §3)."""

    __tablename__ = "imports"
    __table_args__ = (UniqueConstraint("id"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    kind: Mapped[str] = mapped_column(String(12))  # items | invitations
    status: Mapped[str] = mapped_column(String(12), default="done")
    total: Mapped[int] = mapped_column(Integer, default=0)
    accepted: Mapped[int] = mapped_column(Integer, default=0)
    rows: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)  # error per row
    created_by: Mapped[str | None] = mapped_column(String(40), default=None)


class ItemReport(TenantMixin, TimestampMixin, Base):
    """A candidate says "this question has a problem" without stopping their timer."""

    __tablename__ = "item_reports"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    attempt_id: Mapped[str] = mapped_column(String(40), index=True)
    item_id: Mapped[str] = mapped_column(String(40))
    item_version: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(String(16))
    note: Mapped[str | None] = mapped_column(String(1000), default=None)
    status: Mapped[str] = mapped_column(String(10), default="open")  # open | accepted | rejected
    resolution: Mapped[str | None] = mapped_column(String(500), default=None)
    resolved_by: Mapped[str | None] = mapped_column(String(40), default=None)
    resolved_at: Mapped[datetime | None] = mapped_column(default=None)
