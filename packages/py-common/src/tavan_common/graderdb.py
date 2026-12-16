"""The ``tavan_grader`` schema: scores, integrity reports, fingerprints, item statistics and
calibration proposals. ``tavan-grader`` owns and writes it; ``tavan-api`` maps the same tables
read-only (``GRANT SELECT``) to show results without a call per row (ADR 0003)."""

from datetime import UTC, datetime
from typing import Any, ClassVar

from sqlalchemy import DateTime, Float, Index, Integer, LargeBinary, MetaData, String, Text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

SCHEMA = "tavan_grader"


def utcnow() -> datetime:
    return datetime.now(UTC)


class GraderBase(DeclarativeBase):
    metadata = MetaData(schema=SCHEMA)
    type_annotation_map: ClassVar[dict[Any, Any]] = {datetime: DateTime(timezone=True)}


class Score(GraderBase):
    """The current result of an attempt; every change keeps the previous one in ``score_revisions``."""

    __tablename__ = "scores"

    attempt_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(80), index=True)
    mode: Mapped[str] = mapped_column(String(12))
    assessment_id: Mapped[str | None] = mapped_column(String(40), default=None, index=True)
    test_id: Mapped[str | None] = mapped_column(String(40), default=None)
    test_version: Mapped[int | None] = mapped_column(Integer, default=None)
    external_ref: Mapped[str | None] = mapped_column(String(120), default=None)
    revision: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(12), default="final")  # provisional | final
    scaled: Mapped[float] = mapped_column(Float, default=0.0)
    sem: Mapped[float] = mapped_column(Float, default=0.0)
    theta: Mapped[float | None] = mapped_column(Float, default=None)
    calibrated: Mapped[bool] = mapped_column(default=False)
    level: Mapped[str | None] = mapped_column(String(14), default=None)
    passed: Mapped[bool] = mapped_column(default=False)
    sections: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    items: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)  # per-question marks
    graded_by: Mapped[str] = mapped_column(String(14), default="auto")  # auto|ai_suggested|human
    human_confirmed: Mapped[bool] = mapped_column(default=False)
    human_review_pending: Mapped[bool] = mapped_column(default=False)
    pending_reasons: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    integrity_level: Mapped[str] = mapped_column(String(22), default="clear")
    model_version: Mapped[str | None] = mapped_column(String(80), default=None)
    excluded_items: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    completed_at: Mapped[datetime | None] = mapped_column(default=None)
    scored_at: Mapped[datetime] = mapped_column(default=utcnow)

    __table_args__ = (Index("ix_scores_assessment", "assessment_id", "scaled"),)


class ScoreRevision(GraderBase):
    __tablename__ = "score_revisions"

    attempt_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    revision: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(80))
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB)
    reason: Mapped[str] = mapped_column(String(200), default="")
    at: Mapped[datetime] = mapped_column(default=utcnow)


class IntegrityReport(GraderBase):
    """Signals and similarity matches. The automatic level is only ``clear`` or ``needs_review``:
    a person decides what a flag means (decisions live in tavan_api.integrity_decisions)."""

    __tablename__ = "integrity_reports"

    attempt_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(80), index=True)
    assessment_id: Mapped[str | None] = mapped_column(String(40), default=None)
    test_id: Mapped[str | None] = mapped_column(String(40), default=None)
    signals: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    similarity_matches: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    level: Mapped[str] = mapped_column(String(14), default="clear")
    reasons: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    computed_at: Mapped[datetime] = mapped_column(default=utcnow)


class Fingerprint(GraderBase):
    """Winnowed token-n-gram hashes of one submitted solution (spec §4: tavan-integrity)."""

    __tablename__ = "fingerprints"

    attempt_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    item_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(80))
    scope: Mapped[str] = mapped_column(String(80), index=True)  # assessment id or test id
    language: Mapped[str] = mapped_column(String(16))
    hashes: Mapped[list[int]] = mapped_column(JSONB)
    token_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class KnownSolution(GraderBase):
    """Published or reference solutions to compare against (never shown to anyone)."""

    __tablename__ = "known_solutions"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    item_id: Mapped[str] = mapped_column(String(40), index=True)
    language: Mapped[str] = mapped_column(String(16))
    label: Mapped[str] = mapped_column(String(80))
    hashes: Mapped[list[int]] = mapped_column(JSONB)
    tenant_id: Mapped[str] = mapped_column(String(80), default="library")


class ItemStat(GraderBase):
    """Aggregate statistics of a question: no user ids (spec §5)."""

    __tablename__ = "item_stats"

    item_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(80), index=True)
    n: Mapped[int] = mapped_column(Integer, default=0)
    p_value: Mapped[float | None] = mapped_column(Float, default=None)
    point_biserial: Mapped[float | None] = mapped_column(Float, default=None)
    option_dist: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    dif_flags: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    computed_at: Mapped[datetime] = mapped_column(default=utcnow)


class Calibration(GraderBase):
    """A 2PL proposal for the content team to apply or reject (activate, or retire a weak item)."""

    __tablename__ = "calibrations"

    item_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    n: Mapped[int] = mapped_column(Integer)
    a: Mapped[float] = mapped_column(Float)
    b: Mapped[float] = mapped_column(Float)
    proposal: Mapped[str] = mapped_column(String(10))  # activate | retire
    status: Mapped[str] = mapped_column(String(10), default="proposed")  # proposed|applied|rejected
    reason: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class GraderOutbox(GraderBase):
    __tablename__ = "outbox"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    topic: Mapped[str] = mapped_column(String(120))
    key: Mapped[str] = mapped_column(String(80))
    payload: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    published_at: Mapped[datetime | None] = mapped_column(default=None)


class GraderProcessed(GraderBase):
    __tablename__ = "processed_events"

    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    consumer: Mapped[str] = mapped_column(String(80), primary_key=True)
    processed_at: Mapped[datetime] = mapped_column(default=utcnow)


class GradingNote(GraderBase):
    __tablename__ = "grading_notes"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    attempt_id: Mapped[str] = mapped_column(String(40), index=True)
    tenant_id: Mapped[str] = mapped_column(String(80))
    note: Mapped[str] = mapped_column(Text)
    at: Mapped[datetime] = mapped_column(default=utcnow)
