"""From the raw signals the player batched to the flags a person reviews (spec §3 "سیگنال‌ها")."""

from collections import Counter
from typing import Any

PASTE_CHARS = 200  # one paste larger than this in the editor
TAB_LEAVE_MS = 30_000  # one absence longer than this
TAB_LEAVE_COUNT = 5  # or more absences than this
WRONG_ANSWER_MIN = 6  # identical wrong answers between two people
WRONG_ANSWER_SHARE = 0.8


def evaluate(signals: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[str]]:
    """``(flags, reasons)``: a flag is a signal that crossed its threshold, with its time and size."""
    flags: list[dict[str, Any]] = []
    reasons: list[str] = []
    for signal in signals:
        if signal["kind"] == "paste" and signal["value"] > PASTE_CHARS:
            flags.append(
                {
                    "type": "paste_large",
                    "value": signal["value"],
                    "at": signal["at"],
                    "item_id": signal.get("item_id"),
                }
            )
    away = [s for s in signals if s["kind"] in {"tab_hidden", "blur"}]
    long_ones = [s for s in away if s["kind"] == "tab_hidden" and s["value"] > TAB_LEAVE_MS]
    for signal in long_ones:
        flags.append(
            {
                "type": "tab_away_long",
                "value": signal["value"],
                "at": signal["at"],
                "item_id": signal.get("item_id"),
            }
        )
    if len([s for s in away if s["kind"] == "tab_hidden"]) > TAB_LEAVE_COUNT:
        flags.append(
            {"type": "tab_away_often", "value": len(away), "at": away[-1]["at"], "item_id": None}
        )
    if any(f["type"] == "paste_large" for f in flags):
        reasons.append("paste_large")
    if any(f["type"].startswith("tab_away") for f in flags):
        reasons.append("tab_away")
    return flags, reasons


def summary(signals: list[dict[str, Any]]) -> dict[str, int]:
    """Counts for the report (every signal is recorded, only some become flags)."""
    return dict(Counter(s["kind"] for s in signals))
