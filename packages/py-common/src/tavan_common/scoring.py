"""Turning marks into the 0–100 scaled score, its uncertainty and the level (spec §3, §7).

Calibrated library tests use a 2PL IRT model (expected-a-posteriori ability on a fixed grid);
organisation questions, pilot items and uncalibrated tests use the raw percentage and say so
(``calibrated = False``). Nothing here depends on a language model.
"""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

GRID = [x / 10 for x in range(-40, 41)]  # ability −4 … +4
NEAR_CUT = 5.0  # ±5 scaled points around the cut score always get a human look (spec §3)


@dataclass(frozen=True)
class Scored:
    item_id: str
    correct: float  # 0..1 (partial credit allowed)
    points: float = 1.0
    section: str = ""
    a: float | None = None
    b: float | None = None
    excluded: bool = False  # removed after an accepted item report, or a pilot item


@dataclass(frozen=True)
class Result:
    scaled: float
    sem: float
    theta: float | None
    calibrated: bool
    sections: dict[str, float] = field(default_factory=dict)
    raw: float = 0.0
    max_raw: float = 0.0


def p_correct(theta: float, a: float, b: float) -> float:
    return 1.0 / (1.0 + math.exp(-1.7 * a * (theta - b)))


def eap(responses: list[tuple[float, float, float]]) -> tuple[float, float]:
    """Expected-a-posteriori ability and its posterior standard deviation.

    ``responses`` are ``(a, b, correct)``; a standard-normal prior keeps one-item tests sane.
    """
    posterior = []
    for theta in GRID:
        log_l = -0.5 * theta * theta
        for a, b, correct in responses:
            p = min(max(p_correct(theta, a, b), 1e-9), 1 - 1e-9)
            log_l += correct * math.log(p) + (1 - correct) * math.log(1 - p)
        posterior.append(log_l)
    top = max(posterior)
    weights = [math.exp(v - top) for v in posterior]
    total = sum(weights)
    mean = sum(t * w for t, w in zip(GRID, weights, strict=True)) / total
    var = sum(((t - mean) ** 2) * w for t, w in zip(GRID, weights, strict=True)) / total
    return mean, math.sqrt(var)


def to_scaled(theta: float) -> float:
    """Ability → 0–100 through the normal CDF, so 50 is the average candidate."""
    return 100.0 * 0.5 * (1.0 + math.erf(theta / math.sqrt(2.0)))


def score(items: list[Scored]) -> Result:
    live = [i for i in items if not i.excluded]
    sections: dict[str, tuple[float, float]] = {}
    raw = max_raw = 0.0
    for item in live:
        got, top = sections.get(item.section, (0.0, 0.0))
        sections[item.section] = (got + item.correct * item.points, top + item.points)
        raw += item.correct * item.points
        max_raw += item.points
    percent = {s: (100.0 * g / t if t else 0.0) for s, (g, t) in sections.items()}
    calibrated = bool(live) and all(i.a is not None and i.b is not None for i in live)
    if not live:
        return Result(0.0, 0.0, None, False, percent, 0.0, 0.0)
    if calibrated:
        theta, sd = eap([(i.a or 1.0, i.b or 0.0, i.correct) for i in live])
        scaled = to_scaled(theta)
        # propagate the posterior sd through the (locally linear) CDF
        density = math.exp(-0.5 * theta * theta) / math.sqrt(2 * math.pi)
        return Result(
            round(scaled, 1),
            round(100.0 * density * sd, 1),
            round(theta, 3),
            True,
            percent,
            raw,
            max_raw,
        )
    pct = 100.0 * raw / max_raw if max_raw else 0.0
    # binomial standard error of a raw percentage: an honest "uncertainty interval" without IRT
    n = max(len(live), 1)
    sem = 100.0 * math.sqrt(max(pct / 100 * (1 - pct / 100), 0.0) / n)
    return Result(round(pct, 1), round(sem, 1), None, False, percent, raw, max_raw)


def level_for(scaled: float, levels: Sequence[Mapping[str, Any]]) -> str | None:
    """``levels = [{"level": "basic", "min": 40}, ...]`` → the highest level reached."""
    reached = [
        str(row["level"])
        for row in sorted(levels, key=lambda r: float(r["min"]))
        if scaled >= float(row["min"])
    ]
    return reached[-1] if reached else None


def near_cut(scaled: float, cut: float) -> bool:
    return abs(scaled - cut) <= NEAR_CUT


def interval(scaled: float, sem: float) -> tuple[float, float]:
    """A 95 % band, clipped to the scale."""
    return max(0.0, round(scaled - 1.96 * sem, 1)), min(100.0, round(scaled + 1.96 * sem, 1))
