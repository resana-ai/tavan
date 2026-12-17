"""Official Iranian holidays as Tavan-owned, versioned reference data (spec §3 "holidays").

Solar holidays are fixed Jalali dates. Lunar holidays move every year; until ops publish the
official list for a year (``PUT /v1/ops/holidays/{year}``, two-person rule), they are computed
with the tabular Islamic calendar, which can be a day off from the moon-sighting dates — hence
``calendar_version`` ends in ``p`` (provisional).
"""

from dataclasses import dataclass
from datetime import date, timedelta

from tavan_common.jalali import to_gregorian, to_jalali

# The years a person may enter: deadlines, slots and holiday lookups counted from them stay far from
# the ends of Python's calendar (and of the Jalali algorithm), where date arithmetic fails.
FIRST_YEAR, LAST_YEAR = 1900, 2100


def plausible(day: date) -> bool:
    return FIRST_YEAR <= day.year <= LAST_YEAR


SOLAR: tuple[tuple[int, int, str], ...] = (
    (1, 1, "نوروز"),
    (1, 2, "نوروز"),
    (1, 3, "نوروز"),
    (1, 4, "نوروز"),
    (1, 12, "روز جمهوری اسلامی"),
    (1, 13, "روز طبیعت"),
    (3, 14, "رحلت امام خمینی"),
    (3, 15, "قیام ۱۵ خرداد"),
    (11, 22, "پیروزی انقلاب اسلامی"),
    (12, 29, "ملی شدن صنعت نفت"),
)

# (Hijri month, day, name) — Iran's official lunar holidays
LUNAR: tuple[tuple[int, int, str], ...] = (
    (1, 9, "تاسوعای حسینی"),
    (1, 10, "عاشورای حسینی"),
    (2, 20, "اربعین حسینی"),
    (2, 28, "رحلت پیامبر و شهادت امام حسن"),
    (2, 29, "شهادت امام رضا"),
    (3, 8, "شهادت امام حسن عسکری"),
    (3, 17, "میلاد پیامبر و امام صادق"),
    (6, 3, "شهادت حضرت فاطمه"),
    (7, 13, "ولادت امام علی"),
    (7, 27, "مبعث"),
    (8, 15, "ولادت حضرت قائم"),
    (9, 21, "شهادت امام علی"),
    (10, 1, "عید فطر"),
    (10, 2, "عید فطر"),
    (10, 25, "شهادت امام صادق"),
    (12, 10, "عید قربان"),
    (12, 18, "عید غدیر"),
)

_ISLAMIC_EPOCH = 1948439  # Julian day number of 1 Muharram 1 AH (civil)


@dataclass(frozen=True, slots=True)
class Holiday:
    day: date
    name: str
    kind: str  # official_holiday


def _jdn(value: date) -> int:
    return value.toordinal() + 1721425


def islamic_to_gregorian(year: int, month: int, day: int) -> date:
    """Tabular (arithmetical) Islamic calendar → Gregorian."""
    jdn = (
        day
        + int((29.5 * (month - 1)) + 0.99)
        + (year - 1) * 354
        + (3 + 11 * year) // 30
        + _ISLAMIC_EPOCH
        - 1
    )
    return date.fromordinal(jdn - 1721425)


def gregorian_to_islamic_year(value: date) -> int:
    return (30 * (_jdn(value) - _ISLAMIC_EPOCH) + 10646) // 10631


def holidays(jalali_year: int) -> list[Holiday]:
    """All official holidays of a Jalali year, sorted by date."""
    start = to_gregorian(jalali_year, 1, 1)
    end = to_gregorian(jalali_year + 1, 1, 1) - timedelta(days=1)
    found = [
        Holiday(to_gregorian(jalali_year, m, d), name, "official_holiday") for m, d, name in SOLAR
    ]
    first_hijri = gregorian_to_islamic_year(start)
    for hijri_year in (first_hijri, first_hijri + 1):
        for month, day, name in LUNAR:
            when = islamic_to_gregorian(hijri_year, month, day)
            if start <= when <= end:
                found.append(Holiday(when, name, "official_holiday"))
    unique = {(h.day, h.name): h for h in found}
    return sorted(unique.values(), key=lambda h: (h.day, h.name))


def calendar_version(jalali_year: int) -> str:
    return f"{jalali_year}.p1"


def holiday_dates(start: date, end: date) -> set[date]:
    years = range(to_jalali(start).year, to_jalali(end).year + 1)
    return {h.day for y in years for h in holidays(y) if start <= h.day <= end}
