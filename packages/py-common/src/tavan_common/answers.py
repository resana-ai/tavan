"""Automatic marking of closed questions (spec §3 "scoring", §11 "ي/ی، ك/ک، نیم‌فاصله و ارقام").

A short answer «کیفیت» typed with an Arabic ك or ي, with a space instead of a half-space, or with
Latin digits instead of Persian ones must score the same as the key: both sides go through
:func:`canonical` before they are compared. Pure functions, no I/O.
"""

import re
import unicodedata
from typing import Any

from tavan_common.persian import normalize_text, to_latin_digits

_PUNCT = re.compile(r"[\s‌‏‎.,;:!?\"'«»“”‘’()\[\]{}،؛؟٫٬_\-–—]+")
_THOUSANDS = re.compile(r"[٬,   ]")
_DECIMAL_SLASH = re.compile(r"^(-?\d+)[٫/](\d+)$")
_AR_COMMON = str.maketrans({"ـ": "", "ٔ": "", "ٰ": ""})


def canonical(text: str) -> str:
    """The one spelling every equivalent typing of a Persian/English phrase collapses to.

    ي→ی ك→ک ة→ه, Persian/Arabic/Latin digits → Latin, half-spaces, spaces and punctuation are
    removed (so «می‌خواهم» = «می خواهم» = «میخواهم»), diacritics and tatweel dropped, case folded.
    """
    text = unicodedata.normalize("NFKC", text).translate(_AR_COMMON)
    text = normalize_text(text)
    return _PUNCT.sub("", text).casefold()


def parse_number(raw: str) -> float | None:
    """A number typed in any Iranian way: ۱٬۲۵۰٫۵ · 1,250.5 · ۱۲۵۰/۵ · −3 · 12%."""
    text = to_latin_digits(unicodedata.normalize("NFKC", raw)).strip().replace("−", "-")
    text = text.rstrip("%").strip()
    text = _THOUSANDS.sub("", text) if not _DECIMAL_SLASH.match(text) else text
    slash = _DECIMAL_SLASH.match(text)
    if slash:
        text = f"{slash.group(1)}.{slash.group(2)}"
    try:
        value = float(text)
    except ValueError:
        return None
    return value if value == value and abs(value) != float("inf") else None


def short_answer_correct(answer: str, key: dict[str, Any]) -> bool:
    """``key = {"accepted": [...], "numeric": bool?}``; any accepted spelling scores."""
    given = canonical(answer)
    if not given:
        return False
    for accepted in key.get("accepted", []):
        if given == canonical(str(accepted)):
            return True
        # an accepted number matches any way of writing it
        if (
            (a := parse_number(str(accepted))) is not None
            and (b := parse_number(answer)) is not None
            and a == b
        ):
            return True
    return False


def numeric_correct(answer: str, key: dict[str, Any]) -> bool:
    """``key = {"value": x, "tolerance": t, "relative": bool}``."""
    given = parse_number(answer)
    if given is None:
        return False
    target = float(key["value"])
    tolerance = float(key.get("tolerance", 0.0))
    allowed = abs(target) * tolerance if key.get("relative") else tolerance
    return abs(given - target) <= allowed + 1e-12


def mark(item_type: str, key: dict[str, Any], answer: dict[str, Any] | None) -> float | None:
    """Score in [0, 1] for a closed question, ``None`` when the type needs a human or the sandbox.

    - ``mcq_single``: the one right option → 1 else 0.
    - ``mcq_multi``: right options picked minus wrong ones picked, over the number of right options
      (never below 0); picking every option scores 0.
    """
    answer = answer or {}
    if item_type == "mcq_single":
        picked = answer.get("choice_ids") or []
        return 1.0 if len(picked) == 1 and picked[0] == key.get("correct", [None])[0] else 0.0
    if item_type == "mcq_multi":
        right = set(key.get("correct", []))
        picked = set(answer.get("choice_ids") or [])
        if not right:
            return 0.0
        return max(0.0, (len(picked & right) - len(picked - right)) / len(right))
    if item_type == "numeric":
        return 1.0 if numeric_correct(str(answer.get("value", "")), key) else 0.0
    if item_type == "short":
        return 1.0 if short_answer_correct(str(answer.get("text", "")), key) else 0.0
    return None
