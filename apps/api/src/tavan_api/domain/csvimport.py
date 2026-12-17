"""CSV import of questions and invitations with a report for every row (spec §3)."""

import csv
import io
from dataclasses import dataclass, field
from typing import Any

from tavan_common.persian import normalize_text, to_latin_digits
from tavan_common.phone import normalize_phone

MAX_ITEM_ROWS = 500
MAX_INVITE_ROWS = 1000
ITEM_COLUMNS = (
    "type",
    "body",
    "option_a",
    "option_b",
    "option_c",
    "option_d",
    "correct",
    "skill",
    "difficulty",
    "explanation",
    "tolerance",
)


@dataclass
class RowResult:
    row: int
    ok: bool
    data: dict[str, Any] | None = None
    error: str | None = None


@dataclass
class ParsedCsv:
    rows: list[RowResult] = field(default_factory=list)
    fatal: str | None = None


def _reader(text: str) -> csv.DictReader[str]:
    return csv.DictReader(io.StringIO(text.lstrip("﻿")))


def parse_items(text: str) -> ParsedCsv:
    out = ParsedCsv()
    reader = _reader(text)
    missing = {"type", "body", "correct"} - set(reader.fieldnames or [])
    if missing:
        out.fatal = f"missing columns: {', '.join(sorted(missing))}"
        return out
    for number, row in enumerate(reader, start=2):
        if number - 1 > MAX_ITEM_ROWS:
            out.fatal = f"more than {MAX_ITEM_ROWS} rows"
            break
        out.rows.append(_item_row(number, row))
    return out


def _item_row(number: int, row: dict[str, str]) -> RowResult:
    kind = (row.get("type") or "").strip().lower()
    body = normalize_text(row.get("body") or "")
    if kind not in {"mcq_single", "mcq_multi", "numeric", "short"}:
        return RowResult(
            number, False, error="type must be mcq_single, mcq_multi, numeric or short"
        )
    if len(body) < 8:
        return RowResult(number, False, error="body is too short")
    data: dict[str, Any] = {
        "type": kind,
        "body_md": body,
        "skill_ids": [s.strip() for s in (row.get("skill") or "").split(";") if s.strip()],
        "difficulty": (row.get("difficulty") or "medium").strip() or "medium",
        "explanation_md": (row.get("explanation") or None),
    }
    correct = (row.get("correct") or "").strip()
    if kind in {"mcq_single", "mcq_multi"}:
        options = [(k, (row.get(f"option_{k}") or "").strip()) for k in "abcd"]
        options = [(k, t) for k, t in options if t]
        if len(options) < 2:
            return RowResult(
                number, False, error="a multiple-choice question needs at least two options"
            )
        right = [c.strip().lower() for c in correct.replace(",", ";").split(";") if c.strip()]
        if not right or any(c not in {k for k, _ in options} for c in right):
            return RowResult(number, False, error="correct must name existing options (a;c)")
        if kind == "mcq_single" and len(right) != 1:
            return RowResult(
                number, False, error="a single-answer question has exactly one correct option"
            )
        data["options"] = [{"id": k, "text_md": t} for k, t in options]
        data["key"] = {"correct": right}
    elif kind == "numeric":
        from tavan_common.answers import parse_number

        value = parse_number(correct)
        if value is None:
            return RowResult(number, False, error="correct must be a number")
        tolerance = parse_number(to_latin_digits(row.get("tolerance") or "0")) or 0.0
        data["key"] = {"value": value, "tolerance": tolerance}
    else:
        accepted = [a.strip() for a in correct.split(";") if a.strip()]
        if not accepted:
            return RowResult(number, False, error="correct needs at least one accepted answer")
        data["key"] = {"accepted": accepted}
    return RowResult(number, True, data)


def parse_invitations(text: str) -> ParsedCsv:
    out = ParsedCsv()
    reader = _reader(text)
    names = set(reader.fieldnames or [])
    if not ({"email", "phone"} & names):
        out.fatal = "the file needs an email or a phone column"
        return out
    seen: set[str] = set()
    for number, row in enumerate(reader, start=2):
        if number - 1 > MAX_INVITE_ROWS:
            out.fatal = f"more than {MAX_INVITE_ROWS} rows"
            break
        email = (row.get("email") or "").strip().lower()
        phone_raw = (row.get("phone") or "").strip()
        phone = normalize_phone(phone_raw) if phone_raw else None
        if phone_raw and phone is None:
            out.rows.append(RowResult(number, False, error="invalid phone number"))
            continue
        if email and ("@" not in email or "." not in email.split("@")[-1]):
            out.rows.append(RowResult(number, False, error="invalid email"))
            continue
        if not email and not phone:
            out.rows.append(RowResult(number, False, error="no email or phone"))
            continue
        key = phone or email
        if key in seen:
            out.rows.append(RowResult(number, False, error="duplicate in this file"))
            continue
        seen.add(key)
        out.rows.append(
            RowResult(
                number,
                True,
                {
                    "name": normalize_text(row.get("name") or ""),
                    "email": email or None,
                    "phone": phone,
                    "external_ref": (row.get("external_ref") or "").strip() or None,
                },
            )
        )
    return out
