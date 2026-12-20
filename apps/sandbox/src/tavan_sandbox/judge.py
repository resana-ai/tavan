"""Output checkers (spec §4 "tavan-sandbox": exact, float tolerance, custom). Pure functions."""

import math

from tavan_common.runs import Checker


def _lines(text: str) -> list[str]:
    rows = [line.rstrip() for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    while rows and not rows[-1]:
        rows.pop()
    return rows


def _number(token: str) -> float | None:
    try:
        value = float(token)
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def _close(a: str, b: str, tolerance: float) -> bool:
    if a == b:
        return True
    x, y = _number(a), _number(b)
    if x is None or y is None:
        return False
    return abs(x - y) <= tolerance * max(1.0, abs(y))


def matches(checker: Checker, actual: str, expected: str) -> bool:
    kind = checker.kind
    if kind == "exact":
        return _lines(actual) == _lines(expected)
    if kind == "tokens":
        return actual.split() == expected.split()
    if kind == "float":
        a, e = actual.split(), expected.split()
        return len(a) == len(e) and all(
            _close(x, y, checker.tolerance) for x, y in zip(a, e, strict=True)
        )
    rows_a, rows_e = _lines(actual), _lines(expected)
    if kind == "sql_unordered":
        # the header stays first; the rows below it may come in any order
        return rows_a[:1] == rows_e[:1] and sorted(rows_a[1:]) == sorted(rows_e[1:])
    return rows_a == rows_e  # sql_ordered
