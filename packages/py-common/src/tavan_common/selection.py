"""Building one attempt from a blueprint (spec §3 "تصادفی‌سازی", §10 "امنیت بانک سؤال").

Every attempt gets its own question set: items are drawn from each section's pool with a seeded
shuffle (so the same attempt always reconstructs the same paper), items past their exposure cap
are skipped while others remain, parametric questions get per-attempt numbers (so a leaked answer
is traceable to one variant), and the options are shuffled per attempt.
"""

import random
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class PoolItem:
    id: str
    version: int
    exposure: int = 0
    cap: int = 5000
    status: str = "active"
    difficulty: str = "medium"


def draw(
    pool: list[PoolItem], count: int, seed: int, *, allow_pilot: bool = False
) -> list[PoolItem]:
    """``count`` items, in a seeded order, preferring items under their exposure cap and with a
    balanced difficulty spread (easy, medium, hard in rotation)."""
    rng = random.Random(seed)  # noqa: S311 — fairness shuffle, not a secret
    live = [p for p in pool if p.status == "active" or (allow_pilot and p.status == "pilot")]
    fresh = [p for p in live if p.exposure < p.cap]
    candidates = (
        fresh
        if len(fresh) >= count
        else sorted(live, key=lambda p: p.exposure)[: max(count, len(fresh))]
    )
    by_level: dict[str, list[PoolItem]] = {"easy": [], "medium": [], "hard": []}
    for item in candidates:
        by_level.setdefault(item.difficulty, by_level["medium"]).append(item)
    for group in by_level.values():
        rng.shuffle(group)
    picked: list[PoolItem] = []
    order = ("medium", "easy", "hard")
    cursor = 0
    while len(picked) < min(count, len(candidates)):
        group = by_level[order[cursor % 3]]
        if group:
            picked.append(group.pop())
        cursor += 1
        if cursor > 3 * (count + 3) and not any(by_level.values()):
            break
    rng.shuffle(picked)
    return picked[:count]


def shuffle_options(
    options: list[dict[str, Any]], seed: int, item_id: str, *, pinned_last: bool = True
) -> list[dict[str, Any]]:
    """A stable per-attempt order; an option like "همه‌ی موارد" stays last."""
    rng = random.Random(f"{seed}:{item_id}")  # noqa: S311
    movable = [o for o in options if not (pinned_last and o.get("pin_last"))]
    fixed = [o for o in options if pinned_last and o.get("pin_last")]
    rng.shuffle(movable)
    return [*movable, *fixed]


_SLOT = re.compile(r"\{\{(\w+)\}\}")


def instantiate(params: dict[str, Any] | None, seed: int, item_id: str) -> dict[str, Any]:
    """Per-attempt values of a parametric item: ``{"vars": {"a": {"min": 10, "max": 99, "step": 1}},
    "formula": "a * b / 100"}`` → ``{"a": 37, "b": 12}`` (deterministic in the seed)."""
    if not params:
        return {}
    rng = random.Random(f"{seed}:{item_id}:params")  # noqa: S311
    values: dict[str, Any] = {}
    for name, spec in (params.get("vars") or {}).items():
        if "choices" in spec:
            values[name] = rng.choice(spec["choices"])
            continue
        step = spec.get("step", 1)
        steps = int((spec["max"] - spec["min"]) // step)
        values[name] = spec["min"] + step * rng.randint(0, steps)
    return values


def fill(text: str, values: dict[str, Any]) -> str:
    return _SLOT.sub(lambda m: str(values.get(m.group(1), m.group(0))), text)


SAFE_NAMES: dict[str, Callable[..., Any]] = {
    "min": min,
    "max": max,
    "round": round,
    "abs": abs,
    "int": int,
    "float": float,
}


def evaluate(expression: str, values: dict[str, Any]) -> float:
    """Evaluate a formula over the instantiated variables without ``eval`` on arbitrary code:
    only numbers, names, ``+ - * / // % **``, parentheses and a few functions are allowed."""
    import ast
    import operator

    ops: dict[type[ast.AST], Callable[..., Any]] = {
        ast.Add: operator.add,
        ast.Sub: operator.sub,
        ast.Mult: operator.mul,
        ast.Div: operator.truediv,
        ast.FloorDiv: operator.floordiv,
        ast.Mod: operator.mod,
        ast.Pow: operator.pow,
        ast.USub: operator.neg,
    }

    def walk(node: ast.AST) -> float:
        if isinstance(node, ast.Expression):
            return walk(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, int | float):
            return float(node.value)
        if isinstance(node, ast.Name) and node.id in values:
            return float(values[node.id])
        if isinstance(node, ast.BinOp) and type(node.op) in ops:
            return float(ops[type(node.op)](walk(node.left), walk(node.right)))
        if isinstance(node, ast.UnaryOp) and type(node.op) in ops:
            return float(ops[type(node.op)](walk(node.operand)))
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in SAFE_NAMES
            and not node.keywords
        ):
            return float(SAFE_NAMES[node.func.id](*[walk(a) for a in node.args]))
        raise ValueError(f"unsupported expression: {expression!r}")

    return walk(ast.parse(expression, mode="eval"))
