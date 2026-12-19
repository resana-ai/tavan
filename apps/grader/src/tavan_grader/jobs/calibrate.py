"""Nightly: IRT calibration of the library's questions and statistics of questions with 30+ answers.

Library questions with 200 or more responses and no proposal yet get a 2PL estimate and a proposal (activate, or retire a
weak one) for the content team; every question with 30 or more answers gets its percent correct,
point-biserial and option distribution (no user ids). Spec §4 "کارهای پس‌زمینه".
"""

import asyncio
from collections import defaultdict
from datetime import UTC, datetime
from typing import Any

import numpy as np
import structlog
from sqlalchemy import select

from tavan_common.graderdb import Calibration, ItemStat, Score
from tavan_common.logs import configure_logging
from tavan_grader import calibration as irt
from tavan_grader.db import SessionMaker, create_sessionmaker, system_session
from tavan_grader.settings import get_settings

log = structlog.get_logger()
A_NIGHT = 60  # questions fitted in one run: the rest wait for the next night


def collect(
    rows: list[list[dict[str, Any]]],
) -> dict[tuple[str, int], list[tuple[int, float, list[str] | None]]]:
    """``(item, version) → [(person index, correct, choice)]`` from per-attempt item marks."""
    out: dict[tuple[str, int], list[tuple[int, float, list[str] | None]]] = defaultdict(list)
    for person, items in enumerate(rows):
        for entry in items:
            if entry.get("excluded") or entry["type"] not in {
                "mcq_single",
                "mcq_multi",
                "numeric",
                "short",
            }:
                continue
            out[(entry["item_id"], int(entry["item_version"]))].append(
                (person, float(entry["correct"]), entry.get("choice"))
            )
    return out


async def run(sessionmaker: SessionMaker) -> dict[str, int]:
    async with system_session(sessionmaker) as session:
        scores = (await session.scalars(select(Score).where(Score.status == "final"))).all()
        rows = [list(s.items) for s in scores]
        tenant_of: dict[tuple[str, int], str] = {}
        for score in scores:
            for entry in score.items:
                tenant_of.setdefault(
                    (entry["item_id"], int(entry["item_version"])),
                    "library" if not entry.get("own") else score.tenant_id,
                )
        data = collect(rows)
        totals = np.array(
            [
                sum(e["correct"] * e["points"] for e in items if not e.get("excluded"))
                for items in rows
            ],
            dtype=float,
        )
        stats = proposals = 0
        for (item_id, version), observed in data.items():
            if len(observed) < irt.MIN_STAT_RESPONSES:
                continue
            people = np.array([p for p, _, _ in observed])
            correct = np.array([c for _, c, _ in observed])
            r = irt.point_biserial(correct, totals[people])
            options: dict[str, int] = defaultdict(int)
            for _, _, choice in observed:
                for c in choice or []:
                    options[c] += 1
            row = await session.get(ItemStat, (item_id, version))
            if row is None:
                row = ItemStat(
                    item_id=item_id, version=version, tenant_id=tenant_of[(item_id, version)]
                )
                session.add(row)
            row.n, row.p_value, row.point_biserial, row.option_dist, row.computed_at = (
                len(observed),
                float(correct.mean()),
                r,
                dict(options),
                datetime.now(UTC),
            )
            stats += 1
        # every library question starts without parameters: each gets its proposal once it has enough
        # answers, and a person decides (POST /ops/calibration/{id}/apply)
        library = {
            (e["item_id"], int(e["item_version"]))
            for items in rows
            for e in items
            if e.get("pilot") or not e.get("own")
        }
        proposed = {
            (c.item_id, c.version) for c in (await session.scalars(select(Calibration))).all()
        }
        enough = sorted(k for k in data if len(data[k]) >= irt.MIN_RESPONSES)
        eligible = [k for k in enough if k in library and k not in proposed][:A_NIGHT]
        if eligible:
            anchors = [k for k in enough if k not in eligible][:40]
            columns = eligible + anchors
            matrix = np.full((len(rows), len(columns)), np.nan)
            index = {k: j for j, k in enumerate(columns)}
            for key, observed in data.items():
                if key in index:
                    for person, value, _ in observed:
                        matrix[person, index[key]] = 1.0 if value >= 0.5 else 0.0
            fitted = irt.fit_2pl(matrix)
            for key in eligible:
                params = fitted[index[key]]
                r = next(
                    (s.point_biserial for s in [await session.get(ItemStat, key)] if s is not None),
                    None,
                )
                action, reason = irt.propose(params, r)
                session.add(
                    Calibration(
                        item_id=key[0],
                        version=key[1],
                        n=params.n,
                        a=params.a,
                        b=params.b,
                        proposal=action,
                        reason=reason,
                    )
                )
                proposals += 1
        return {"stats": stats, "proposals": proposals}


async def main() -> None:  # pragma: no cover
    settings = get_settings()
    configure_logging(settings.log_level)
    engine, sessionmaker = create_sessionmaker(str(settings.database_url))
    log.info("calibration_done", **await run(sessionmaker))
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
