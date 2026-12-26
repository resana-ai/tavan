"""The library says how its cut scores and item values came about, and only claims what happened.

An expert panel, a reviewer and item parameters that nobody measured were once written by the seed and
told to the public: these tests hold every place that speaks about them to the real records."""

from typing import Any

import anyio
import asyncpg
import pytest
from alembic import command
from httpx import AsyncClient
from sqlalchemy import select

from tavan_api.db import system_session
from tavan_api.migrate import config
from tavan_api.models import content
from tavan_api.models.content import Item
from tavan_api.services.cut import cut_basis
from tavan_common.graderdb import Calibration, Score
from tavan_grader.jobs import calibrate
from tavan_grader.migrate import config as grader_config
from tests.integration.conftest import bearer, ok
from tests.integration.test_badges import take_exam

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def test_the_seed_claims_no_panel_no_calibration_and_no_reviewer(
    app: Any, anon: AsyncClient, library: dict[str, int]
) -> None:
    async with system_session(app.state.sessionmaker) as session:
        assert {v.cut_score for v in await session.scalars(select(content.TestVersion))} == {
            55,
            60,
            65,
        }
        assert not [v for v in await session.scalars(select(content.TestVersion)) if v.angoff]
        items = (await session.scalars(select(Item))).all()
    assert items and not [i for i in items if i.irt_a or i.irt_b or i.reviewed_by]
    assert {i.origin for i in items} == {"seed"}
    detail = await ok(await anon.get("/v1/tests/excel-basic"))
    assert (detail["cut_basis"], detail["cut_score"]) == ("start", 55)
    assert "مقدار اولیه" in detail["cut_note_fa"] and "starting value" in detail["cut_note_en"]
    assert "Angoff" not in str(detail)


async def test_a_panel_counts_for_the_version_it_judged(
    app: Any, client: AsyncClient, anon: AsyncClient, ops: Any, library: dict[str, int]
) -> None:
    ops()
    detail = await ok(await anon.get("/v1/tests/excel-basic"))
    path = f"/v1/ops/tests/{detail['id']}"
    panel = [{"expert_id": f"exp_{n}", "ratings": {"q1": 0.5, "q2": 0.7}} for n in range(6)]
    few = await client.post(f"{path}/cut-scores", json={"panel": panel[:4]})
    assert few.status_code == 422
    for invalid in (
        {"expert_id": " EXP_1 ", "ratings": panel[0]["ratings"]},
        {"expert_id": "  ", "ratings": panel[0]["ratings"]},
        {"expert_id": "exp_5", "ratings": {"q1": 0.8}},
        {"expert_id": "exp_5", "ratings": {"q1": 0.8, "q3": 0.4}},
    ):
        bad = await client.post(f"{path}/cut-scores", json={"panel": [*panel[:5], invalid]})
        assert bad.status_code == 422
    payload = {"panel": panel, "expected_version": detail["version"]}
    judged = await ok(await client.post(f"{path}/cut-scores", json=payload), 201)
    assert judged["cut_score"] == 60
    stale = await client.post(f"{path}/cut-scores", json=payload)
    assert stale.status_code == 409
    assert judged["angoff"]["panel_size"] == 6 and judged["cut_basis"] == "panel"
    shown = await ok(await anon.get("/v1/tests/excel-basic"))
    assert shown["cut_basis"] == "panel" and "۶ کارشناس" in shown["cut_note_fa"]
    # other questions, another version: that panel never saw it
    changed = await ok(await client.patch(path, json={"blueprint": judged["blueprint"]}))
    assert changed["current_version"] == judged["current_version"] + 1
    assert changed["angoff"] is None and changed["cut_score"] == judged["cut_score"]
    assert (await ok(await anon.get("/v1/tests/excel-basic")))["cut_basis"] == "start"
    async with system_session(app.state.sessionmaker) as session:
        kept = await session.get(content.TestVersion, (detail["id"], judged["current_version"]))
        assert kept is not None and kept.angoff is not None


async def test_result_badge_and_credential_say_the_same(
    client: AsyncClient,
    anon: AsyncClient,
    app: Any,
    as_user: Any,
    grading: Any,
    platform: Any,
    library: dict[str, int],
) -> None:
    attempt_id, token, test = await take_exam(client, anon, app, as_user, grading, platform)
    result = await ok(await anon.get(f"/v1/attempts/{attempt_id}/result", headers=bearer(token)))
    assert result["calibrated"] is False and result["cut_basis"] == "start"
    badge = (await ok(await client.get("/v1/me/badges")))["items"][0]
    credential = await ok(await anon.get(f"/v1/badges/{badge['id']}"))
    narrative = credential["credentialSubject"]["achievement"]["criteria"]["narrative"]
    page = await ok(await anon.get(f"/v1/badges/{badge['id']}/page"))
    assert page["cut_basis"] == "start"
    for text in (result["cut_note_en"], narrative, page["cut_note_en"]):
        assert "starting value" in text
    # a finished exam counts once towards "no longer new", also when the event comes again
    async with system_session(app.state.sessionmaker) as session:
        row = await session.get(content.Test, test["id"])
        assert row is not None and row.calibrated_attempts == 1


async def test_a_question_is_calibrated_only_after_enough_answers_and_a_persons_yes(
    app: Any, client: AsyncClient, ops: Any, library: dict[str, int]
) -> None:
    maker = app.state.sessionmaker
    async with system_session(maker) as session:
        easy, hard = (
            await session.scalars(
                select(Item).where(Item.pool == "library", Item.status == "active").limit(2)
            )
        ).all()

        def mark(item: Item, right: bool) -> dict[str, Any]:
            return {
                "item_id": item.id,
                "item_version": 1,
                "type": "mcq_single",
                "correct": float(right),
                "points": 1.0,
                "own": False,
                "pilot": False,
            }

        def score(n: int) -> Score:
            return Score(
                attempt_id=f"att_{n:04d}",
                tenant_id=f"personal:p{n}",
                mode="badge_exam",
                status="final",
                items=[mark(easy, n % 5 != 0), mark(hard, n % 2 == 0)],
            )

        session.add_all([score(n) for n in range(199)])
    assert (await calibrate.run(maker))["proposals"] == 0  # 199 answers are not enough
    async with system_session(maker) as session:
        session.add(score(199))
    assert (await calibrate.run(maker))["proposals"] == 2
    assert (await calibrate.run(maker))["proposals"] == 0  # one proposal per question
    async with system_session(maker) as session:
        row = await session.get(Item, (easy.id, 1))
        assert row is not None and row.irt_a is None  # nothing changes by itself
    ops()
    waiting = {p["item_id"]: p for p in await ok(await client.get("/v1/ops/calibration"))}
    assert set(waiting) == {easy.id, hard.id} and waiting[easy.id]["n"] == 200
    await ok(await client.post(f"/v1/ops/calibration/{easy.id}/apply", json={"action": "apply"}))
    async with system_session(maker) as session:
        done = await session.get(Item, (easy.id, 1))
        other = await session.get(Item, (hard.id, 1))
        assert done is not None and done.irt_a == waiting[easy.id]["a"]
        assert other is not None and other.irt_a is None


async def test_the_migration_corrects_seeded_rows_and_leaves_real_ones(
    app: Any, database_urls: tuple[str, str], library: dict[str, int]
) -> None:
    """The invented panel and values go; a panel and a calibration that people entered stay."""

    async def move(step: Any, settings: Any, target: str) -> None:
        await anyio.to_thread.run_sync(step, settings(database_urls[0]), target)

    async with system_session(app.state.sessionmaker) as session:
        fake, real = (await session.scalars(select(content.TestVersion).limit(2))).all()
        guessed, fitted, written = (
            await session.scalars(select(Item).where(Item.pool == "library").limit(3))
        ).all()
        fake.angoff = {"panel_size": 5, "note": "seed panel"}
        real.angoff = {"panel_size": 7, "experts": ["exp_1"]}
        for item in (guessed, fitted, written):
            item.author_id, item.reviewed_by, item.origin = (
                "tavan-content",
                "tavan-content-2",
                "human",
            )
        guessed.irt_a, guessed.irt_b = 1.1, 0.0
        fitted.irt_a, fitted.irt_b = 0.93, -0.41
        written.author_id, written.reviewed_by = "usr_writer", "usr_reader"

        def score(name: str, item: Item) -> Score:
            entry = {"item_id": item.id, "item_version": 1}
            part = {"id": "s", "scaled": 70, "calibrated": True}
            return Score(
                attempt_id=name,
                tenant_id="org_acme",
                mode="employer",
                calibrated=True,
                scaled=70,
                items=[entry],
                sections=[part],
            )

        session.add_all([score("att_guess", guessed), score("att_real", fitted)])
        session.add(
            Calibration(
                item_id=fitted.id,
                version=1,
                n=240,
                a=0.93,
                b=-0.41,
                proposal="activate",
                status="applied",
            )
        )
        ids = ((fake.test_id, fake.version), (real.test_id, real.version))
        names = (guessed.id, fitted.id, written.id)
    await move(command.downgrade, config, "0002")
    await move(command.downgrade, grader_config, "0001")
    await move(command.upgrade, config, "head")
    await move(command.upgrade, grader_config, "head")
    async with system_session(app.state.sessionmaker) as session:
        panels = [(await session.get(content.TestVersion, key)).angoff for key in ids]  # type: ignore[union-attr]
        assert panels[0] is None
        assert panels[1] is not None
        assert panels[1]["panel_size"] == 7
        # Preserve the historical row, but one name cannot support a seven-person claim.
        assert cut_basis(await session.get(content.TestVersion, ids[1]))["cut_basis"] == "start"
        rows = [await session.get(Item, (name, 1)) for name in names]
        assert [r.irt_a for r in rows if r] == [None, 0.93, None]
        assert [r.reviewed_by for r in rows if r] == [None, None, "usr_reader"]
        guess, kept = (
            await session.get(Score, "att_guess"),
            await session.get(Score, "att_real"),
        )
        assert guess is not None and guess.calibrated is False and guess.scaled == 70
        assert guess.sections == [{"id": "s", "scaled": 70, "calibrated": False}]
        assert kept is not None and kept.calibrated is True
    owner = await asyncpg.connect(database_urls[0].replace("+asyncpg", ""))
    try:
        assert await owner.fetchval("SELECT version_num FROM tavan_api.alembic_version") == "0003"
    finally:
        await owner.close()


async def test_studio_search_reaches_tests_after_the_first_page(
    client: AsyncClient, ops: Any, library: dict[str, int]
) -> None:
    ops()
    first = await ok(await client.get("/v1/ops/tests", params={"limit": 1}))
    assert first["total"] > 1 and first["next_cursor"]
    second = await ok(
        await client.get("/v1/ops/tests", params={"cursor": first["next_cursor"], "limit": 1})
    )
    item = second["items"][0]
    assert item["id"] != first["items"][0]["id"]
    found = await ok(
        await client.get(
            "/v1/ops/tests", params={"q": item["slug"].upper(), "status": item["status"]}
        )
    )
    assert item["id"] in {row["id"] for row in found["items"]}
    assert found["total"] <= first["total"]
