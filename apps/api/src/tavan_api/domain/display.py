"""Persian display strings for messages, ad texts and API ``display`` fields.

Storage and the wire stay machine-readable (UTC instants, ISO dates, integer Rials); people see
Jalali dates with the weekday, 24-hour times and Toman, all in Persian digits (spec §3 "apply").
"""

from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from tavan_common.jalali import MONTHS_FA, to_jalali
from tavan_common.persian import to_persian_digits

TEHRAN = ZoneInfo("Asia/Tehran")
WEEKDAYS_FA = ("شنبه", "یکشنبه", "دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه")


def weekday_iran(python_weekday: int) -> int:
    """Python's Monday=0 → Iranian Saturday=0."""
    return (python_weekday + 2) % 7


def fa(value: object) -> str:
    return to_persian_digits(str(value))


def local(at: datetime) -> datetime:
    return at.astimezone(TEHRAN)


def day_month(value: date) -> str:
    """``2027-03-04`` → ``۱۳ اسفند``."""
    j = to_jalali(value)
    return f"{fa(j.day)} {MONTHS_FA[j.month - 1]}"


def full_date(value: date, *, with_year: bool = False) -> str:
    """``یکشنبه ۹ اسفند`` (optionally ``… ۱۴۰۵``)."""
    j = to_jalali(value)
    text = f"{WEEKDAYS_FA[weekday_iran(value.weekday())]} {fa(j.day)} {MONTHS_FA[j.month - 1]}"
    return f"{text} {fa(j.year)}" if with_year else text


def clock(value: time) -> str:
    return fa(f"{value.hour:02d}:{value.minute:02d}")


def slot_display(starts_at: datetime, *, with_year: bool = False) -> str:
    """UTC instant → ``یکشنبه ۹ اسفند، ساعت ۱۰:۰۰`` in Tehran time (deadlines, issue dates)."""
    at = local(starts_at)
    return f"{full_date(at.date(), with_year=with_year)}، ساعت {clock(at.time())}"


def toman(rials: int) -> str:
    """``7_900_000`` Rials → ``۷۹۰٬۰۰۰ تومان`` (Persian thousands separator U+066C)."""
    grouped = f"{rials // 10:,}".replace(",", "٬")
    return f"{fa(grouped)} تومان"
