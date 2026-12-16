"""Issued badges and the Bitstring Status Lists that revoke them (module ``tavan-badges``)."""

from datetime import datetime
from typing import Any

from sqlalchemy import Index, Integer, LargeBinary, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from tavan_api.db import Base, TenantMixin, TimestampMixin

STATUS_LIST_SIZE = 131_072  # bits: the W3C minimum list size, so no one can infer who is revoked


class StatusList(TenantMixin, TimestampMixin, Base):
    __tablename__ = "status_lists"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    purpose: Mapped[str] = mapped_column(String(12), default="revocation")
    bits: Mapped[bytes] = mapped_column(LargeBinary)  # the raw bitstring, size/8 bytes
    next_index: Mapped[int] = mapped_column(Integer, default=0)
    revision: Mapped[int] = mapped_column(Integer, default=1)
    credential_jws: Mapped[str | None] = mapped_column(
        Text, default=None
    )  # signed BitstringStatusListCredential
    published_at: Mapped[datetime | None] = mapped_column(default=None)


class Badge(TenantMixin, TimestampMixin, Base):
    __tablename__ = "badges"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(40), index=True)
    achievement_id: Mapped[str] = mapped_column(String(40))
    attempt_id: Mapped[str] = mapped_column(String(40), unique=True)
    test_id: Mapped[str] = mapped_column(String(40))
    test_version: Mapped[int] = mapped_column(Integer)
    level: Mapped[str] = mapped_column(String(14))
    issued_at: Mapped[datetime] = mapped_column()
    expires_at: Mapped[datetime] = mapped_column()
    status: Mapped[str] = mapped_column(String(10), default="active")  # active|expired|revoked
    status_list_id: Mapped[str] = mapped_column(String(40))
    status_list_index: Mapped[int] = mapped_column(Integer)
    credential_jws: Mapped[str | None] = mapped_column(Text, default=None)  # None after deletion
    credential: Mapped[dict[str, Any] | None] = mapped_column(JSONB, default=None)  # the VC payload
    visibility: Mapped[str] = mapped_column(String(8), default="link")  # public|link|private
    display_order: Mapped[int] = mapped_column(Integer, default=0)
    revoked_at: Mapped[datetime | None] = mapped_column(default=None)
    revocation_reason: Mapped[str | None] = mapped_column(String(20), default=None)
    revoked_by: Mapped[str | None] = mapped_column(String(40), default=None)
    renews_badge_id: Mapped[str | None] = mapped_column(String(40), default=None)
    reminders_sent: Mapped[int] = mapped_column(Integer, default=0)
    name_hint: Mapped[str | None] = mapped_column(
        String(200), default=None
    )  # recipient display name

    __table_args__ = (
        UniqueConstraint("status_list_id", "status_list_index", name="uq_badge_list_index"),
        Index("ix_badges_user_status", "user_id", "status"),
    )
