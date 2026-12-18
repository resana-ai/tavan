"""From a blueprint (library test) or an assessment (employer) to the exact paper of one attempt.

The plan is stored on the attempt (item id + version + seed per question), so what the candidate
sees, what is scored and what the employer reads later are always the same paper.
"""

import random
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import load_only

from tavan_api.models.content import Item, Test, TestVersion
from tavan_api.models.hiring import Assessment
from tavan_api.problems import not_found
from tavan_api.services import coding
from tavan_api.services.common import LIBRARY
from tavan_common import selection


@dataclass
class Built:
    plan: list[dict[str, Any]] = field(default_factory=list)
    sections: list[dict[str, Any]] = field(default_factory=list)
    duration_min: int = 0
    title: str = ""
    tools: dict[str, bool] = field(default_factory=dict)
    signals: list[str] = field(default_factory=list)
    ai_policy: str = "not_allowed"


def _section(
    section_id: str,
    index: int,
    title: str,
    count: int,
    *,
    minutes: int | None,
    calculator: bool,
    coding: bool,
    component: str | None,
    skill_id: str | None,
) -> dict[str, Any]:
    return {
        "id": section_id,
        "index": index,
        "title": title,
        "item_count": count,
        "minutes": minutes,
        "calculator": calculator,
        "coding": coding,
        "component": component,
        "skill_id": skill_id,
        "started_at": None,
        "closes_at": None,
        "closed_at": None,
    }


async def _pool(
    session: AsyncSession,
    *,
    tenant_ids: list[str],
    pool: str,
    skill_id: str | None,
    types: list[str] | None = None,
    allow_pilot: bool = False,
    difficulties: list[str] | None = None,
    metadata_only: bool = False,
) -> list[Item]:
    statuses = ["active", "pilot"] if allow_pilot else ["active"]
    stmt = select(Item).where(
        Item.tenant_id.in_(tenant_ids), Item.pool == pool, Item.status.in_(statuses)
    )
    if skill_id:
        stmt = stmt.where(Item.skill_ids.contains([skill_id]))
    if types:
        stmt = stmt.where(Item.type.in_(types))
    if difficulties:
        stmt = stmt.where(Item.difficulty.in_(difficulties))
    if metadata_only:
        stmt = stmt.options(
            load_only(
                Item.id,
                Item.version,
                Item.points,
                Item.type,
                Item.lang,
                Item.status,
                Item.author_id,
                Item.reviewed_by,
                Item.bias_flags,
                raiseload=True,
            )
        )
    rows = list((await session.scalars(stmt)).all())
    latest: dict[str, Item] = {}
    for row in rows:  # newest active version of each question
        if row.id not in latest or row.version > latest[row.id].version:
            latest[row.id] = row
    return list(latest.values())


async def section_items(
    session: AsyncSession,
    spec: dict[str, Any],
    *,
    pool: str,
    metadata_only: bool = False,
) -> list[Item]:
    """Use exactly the same item versions for a review and a paper draw."""
    return await _pool(
        session,
        tenant_ids=[LIBRARY],
        pool=pool,
        skill_id=spec.get("skill_id"),
        allow_pilot=bool(spec.get("allow_pilot")),
        types=spec.get("types") or ["mcq_single", "mcq_multi", "numeric", "short"],
        difficulties=None if pool == "practice" else spec.get("difficulties"),
        metadata_only=metadata_only,
    )


async def from_test(
    session: AsyncSession,
    test: Test,
    version: TestVersion,
    *,
    seed: int,
    pool: str = "library",
    lang: str = "fa",
    practice: bool = False,
) -> Built:
    """One library test → plan. Practice uses the ``practice`` pool and never the exam pool."""
    blueprint = version.blueprint
    built = Built(
        title=test.title_fa if lang == "fa" else test.title_en,
        duration_min=version.duration_min,
        tools={"calculator": bool(blueprint.get("tools", {}).get("calculator"))},
        signals=list(blueprint.get("signals") or test.signals or []),
        ai_policy=str(blueprint.get("ai_policy", "not_allowed")),
    )
    for number, spec in enumerate(blueprint["sections"]):
        if pool == "practice" and spec.get("coding") and coding.switched_off():
            continue  # practice goes on with the questions that can be answered here
        pool_items = await section_items(session, spec, pool=pool)
        chosen = selection.draw(
            [
                selection.PoolItem(
                    i.id, i.version, i.exposure_count, i.exposure_cap, i.status, i.difficulty
                )
                for i in pool_items
            ],
            int(spec["count"]),
            seed + number,
            allow_pilot=True,
        )
        section_id = spec["id"]
        built.sections.append(
            _section(
                section_id,
                number,
                spec.get(f"title_{lang}") or spec.get("title_fa", section_id),
                len(chosen),
                minutes=spec.get("minutes"),
                calculator=bool(spec.get("calculator")),
                coding=bool(spec.get("coding")),
                component=None,
                skill_id=spec.get("skill_id"),
            )
        )
        built.plan += [
            {
                "section": section_id,
                "n": n,
                "item_id": c.id,
                "item_version": c.version,
                "seed": seed + number,
            }
            for n, c in enumerate(chosen)
        ]
    return built


async def from_assessment(
    session: AsyncSession, assessment: Assessment, *, seed: int, lang: str = "fa"
) -> Built:
    """An employer assessment → plan: each component is one or more sections, in the given order."""
    built = Built(
        title=assessment.title,
        duration_min=assessment.total_minutes,
        ai_policy=str(assessment.settings.get("ai_policy", "not_allowed")),
    )
    randomize = bool(assessment.settings.get("randomize", True))
    snapshot = assessment.snapshot or {}
    index = 0
    signals: set[str] = set()
    for number, component in enumerate(assessment.components):
        kind = component["kind"]
        cid = component["id"]
        if kind == "library":
            test = await session.get(Test, component["test_id"])
            if test is None:
                raise not_found("library test")
            version = await session.get(
                TestVersion,
                (
                    test.id,
                    int(
                        snapshot.get(cid, {}).get("test_version")
                        or component.get("test_version")
                        or test.current_version
                    ),
                ),
            )
            if version is None:
                raise not_found("test version")
            sub = await from_test(session, test, version, seed=seed + number * 101, lang=lang)
            for section in sub.sections:
                section = {
                    **section,
                    "id": f"{cid}:{section['id']}",
                    "index": index,
                    "component": cid,
                }
                built.sections.append(section)
                index += 1
            for entry in sub.plan:
                built.plan.append({**entry, "section": f"{cid}:{entry['section']}"})
            built.tools["calculator"] = built.tools.get("calculator", False) or sub.tools.get(
                "calculator", False
            )
            signals |= set(sub.signals)
        else:
            ids = component.get("item_ids") or (
                [component["item_id"]] if component.get("item_id") else []
            )
            pins = snapshot.get(cid, {}).get("pins") or component.get("pins") or {}
            rows = []
            for item_id in ids:
                version_no = int(pins.get(item_id) or 0)
                stmt = select(Item).where(Item.id == item_id, Item.status.in_(["active", "pilot"]))
                if version_no:
                    stmt = stmt.where(Item.version == version_no)
                found = list((await session.scalars(stmt.order_by(Item.version.desc()))).all())
                if found:
                    rows.append(found[0])
            if not rows:
                raise not_found("component questions")
            if randomize:
                random.Random(seed + number).shuffle(rows)  # noqa: S311 — fairness shuffle
            with_code = any(r.type in coding.CODE_TYPES for r in rows)
            built.sections.append(
                _section(
                    f"{cid}:own",
                    index,
                    component.get("title") or "",
                    len(rows),
                    minutes=component.get("minutes"),
                    calculator=bool(component.get("calculator")),
                    coding=with_code,
                    component=cid,
                    skill_id=None,
                )
            )
            built.plan += [
                {
                    "section": f"{cid}:own",
                    "n": n,
                    "item_id": r.id,
                    "item_version": r.version,
                    "seed": seed + number,
                }
                for n, r in enumerate(rows)
            ]
            index += 1
            signals |= {"paste", "tab_hidden"} | ({"similarity"} if with_code else set())
    built.signals = sorted(signals or {"paste", "tab_hidden", "fullscreen_exit"})
    return built


async def items_of(
    session: AsyncSession, plan: list[dict[str, Any]]
) -> dict[tuple[str, int], Item]:
    """The exact item versions of a plan (library and the attempt's own organisation)."""
    if not plan:
        return {}
    keys = {(p["item_id"], int(p["item_version"])) for p in plan}
    rows = (
        await session.scalars(
            select(Item).where(or_(*[(Item.id == i) & (Item.version == v) for i, v in keys]))
        )
    ).all()
    return {(r.id, r.version): r for r in rows}
