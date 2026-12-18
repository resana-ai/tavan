"""Shapes shared by several endpoints."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Quota(BaseModel):
    employer_attempts_remaining: int | None = None


class Section(BaseModel):
    index: int
    id: str
    title: str
    item_count: int
    minutes: int | None = None
    timed: bool = False
    calculator: bool = False
    coding: bool = False
    closed: bool = False
    closes_at: datetime | None = None


class AttemptView(BaseModel):
    id: str
    mode: str
    status: str
    title: str
    locale: str
    started_at: datetime
    submitted_at: datetime | None = None
    deadline_at: datetime | None
    server_time: datetime
    time_remaining_s: int | None
    disconnect_credit_s: int = 0
    extra_time_pct: int = 0
    sections: list[Section]
    tools: dict[str, bool] = Field(default_factory=dict)
    ai_policy: str = "not_allowed"
    signals: list[str] = Field(default_factory=list)  # what is recorded, shown on the rules page
    answered: int = 0
    total_items: int = 0
    marked: list[str] = Field(default_factory=list)
    feedback_mode: str = "per_item"
    simulate: bool = False
    low_bandwidth: bool = False
    version: int
    run_limit: int = 60
    runs_used: int = 0


class SectionItem(BaseModel):
    id: str
    version: int
    n: int
    type: str
    body_md: str
    options: list[dict[str, Any]] = Field(default_factory=list)
    attachments: list[dict[str, Any]] = Field(default_factory=list)
    alt_text: str | None = None
    points: float = 1.0
    title: str = ""
    coding: dict[str, Any] | None = None
    calculator: bool = False


class SavedAnswer(BaseModel):
    answer: dict[str, Any] | None = None
    code: str | None = None
    language: str | None = None
    codes: dict[str, Any] = Field(default_factory=dict)
    version: int = 0
    marked: bool = False


class SectionBundle(BaseModel):
    section: Section
    items: list[SectionItem]
    saved: dict[str, SavedAnswer]
    bundle_bytes: int = 0
    version: int


class AnswerIn(BaseModel):
    answer: dict[str, Any] | None = None
    code: str | None = Field(default=None, max_length=100_000)
    language: str | None = Field(default=None, max_length=16)
    codes: dict[str, str] | None = None
    client_saved_at: datetime | None = None
    queued_offline: bool = False


class AnswerSaved(BaseModel):
    item_id: str
    version: int
    saved_at: datetime
    time_remaining_s: int | None


class Heartbeat(BaseModel):
    time_remaining_s: int | None
    disconnect_credit_s: int
    server_time: datetime
    status: str
    warnings: list[int] = Field(default_factory=list)
    sandbox_available: bool = True
    code_runs_off: bool = False  # never on in this deployment: the time goes on
