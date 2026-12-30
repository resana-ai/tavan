"""Scheduled work and paging across real, isolated PostgreSQL records."""

from datetime import datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import select

from tavan_api.db import system_session
from tavan_api.jobs import registry
from tavan_api.models.attempts import Attempt, Response, Run
from tavan_api.models.hiring import Assessment, Invitation, OrgSettings
from tavan_api.models.review import Appeal, CandidateStatement, ReviewTask
from tavan_api.pagination import paginate, paginate_ascending
from tavan_api.services.common import LIBRARY

pytestmark = [pytest.mark.anyio, pytest.mark.integration]
ORG = "org_acme"
PERSONAL = "personal:usr_learner"


def attempt(key: str, mode: str, when: datetime, owner: str = ORG) -> Attempt:
    return Attempt(
        id=key,
        tenant_id=owner,
        mode=mode,
        candidate_ref="usr_learner",
        status="submitted",
        started_at=when,
        submitted_at=when,
        last_activity_at=when,
    )


def run(key: str, owner: str, when: datetime, cpu: int = 1000) -> Run:
    return Run(
        id=key,
        tenant_id=owner,
        attempt_id=key,
        item_id="itm_total",
        kind="sample",
        language="python",
        source_hash="0" * 64,
        cpu_ms=cpu,
        status="done",
        created_at=when,
        finished_at=when,
        output={"stdout": "42"},
    )


async def test_previous_hour_usage_excludes_private_runs_and_is_idempotent(
    app: Any, platform: Any, frozen_clock: datetime
):
    maker = app.state.sessionmaker
    end = frozen_clock.replace(minute=0)
    start = end - timedelta(hours=1)
    async with system_session(maker) as db:
        db.add_all(
            [
                attempt("a", "employer", start),
                attempt("b", "employer", start + timedelta(seconds=1)),
                attempt("c", "employer", end),
                attempt("d", "employer", start - timedelta(seconds=1)),
                attempt("e", "preview", start),
                attempt("f", "practice", start, PERSONAL),
                run("a", ORG, start, 60_000),
                run("b", ORG, start, 1),
                run("c", ORG, end, 99_000),
                run("f", PERSONAL, start, 120_000),
            ]
        )
    for _ in range(2):
        assert await registry.meter_usage(maker, platform) == {"reported": 2}
        assert {u["metric"]: u["quantity"] for u in platform.usage} == {
            "attempt": 2,
            "sandbox_minute": 2,
        }
        assert len(platform.usage) == 2
        assert {u["org_id"] for u in platform.usage} == {ORG}
        assert all(u["key"].endswith(start.strftime("%Y%m%d%H")) for u in platform.usage)


async def test_preview_cleanup_and_retention_respect_each_cutoff(
    app: Any, platform: Any, frozen_clock: datetime
):
    maker = app.state.sessionmaker
    now = frozen_clock
    old = now - timedelta(days=732)
    async with system_session(maker) as db:
        db.add(OrgSettings(id=ORG, tenant_id=ORG, retention_months=6))
        data = [
            attempt("preview", "preview", now - timedelta(days=1)),
            attempt("open", "preview", now - timedelta(hours=23)),
            attempt("private", "practice", now - timedelta(days=366), PERSONAL),
            attempt("recent", "practice", now - timedelta(days=365), PERSONAL),
            attempt("prior", "employer", old),
            attempt("current", "employer", now),
            attempt("old_exam", "badge_exam", old, PERSONAL),
            attempt("exam", "badge_exam", now, PERSONAL),
        ]
        db.add_all(data)
        for row in data:
            db.add(
                Response(
                    tenant_id=row.tenant_id,
                    attempt_id=row.id,
                    item_id="itm_total",
                    item_version=1,
                    answer={"value": 42},
                    saved_at=row.started_at,
                )
            )
        db.add_all(
            [
                run("preview", ORG, now),
                run("old", ORG, old),
                run("last_month", ORG, now - timedelta(days=31)),
                run("last_week", ORG, now - timedelta(days=7)),
                Appeal(
                    id="apl_last",
                    tenant_id=ORG,
                    attempt_id="prior",
                    kind="grade",
                    statement_enc="opaque",
                    created_at=old,
                ),
                CandidateStatement(
                    id="stm_last",
                    tenant_id=ORG,
                    attempt_id="prior",
                    text_enc="opaque",
                    created_at=old,
                ),
            ]
        )
        for key, deadline in (("gone", old), ("kept", now)):
            db.add(
                Invitation(
                    tenant_id=ORG,
                    id=key,
                    assessment_id="asm_first",
                    contact_hmac=key,
                    token_hash=key,
                    contact_enc="contact",
                    name_enc="name",
                    channel="email",
                    deadline_at=deadline,
                )
            )
    assert await registry.purge_previews(maker, platform) == {"deleted": 1}
    assert await registry.purge_previews(maker, platform) == {"deleted": 0}
    assert await registry.retention(maker, platform) == {
        "employer": 1,
        "practice": 1,
        "badge_exam": 1,
        "runs": 2,
        "contacts": 1,
        "appeals": 1,
    }
    async with system_session(maker) as db:
        rows = {row.id: row.summary for row in await db.scalars(select(Attempt))}
        assert rows == {
            "open": {},
            "recent": {},
            "prior": {"erased": True},
            "current": {},
            "old_exam": {"erased": True},
            "exam": {},
        }
        assert set(await db.scalars(select(Response.attempt_id))) == {
            "open",
            "recent",
            "current",
            "exam",
        }
        assert {r.id: r.output for r in await db.scalars(select(Run))} == {
            "last_month": None,
            "last_week": {"stdout": "42"},
        }
        assert {r.id: r.contact_enc for r in await db.scalars(select(Invitation))} == {
            "gone": None,
            "kept": "contact",
        }
        assert await db.scalar(select(Appeal.statement_enc)) == ""
        assert await db.scalar(select(CandidateStatement.id)) is None


async def test_review_nudges_count_only_the_right_open_tasks(
    app: Any, platform: Any, frozen_clock: datetime
):
    maker = app.state.sessionmaker
    async with system_session(maker) as db:
        for key, tenant, hours, status in [
            ("late", ORG, -1, "claimed"),
            ("done", ORG, -1, "done"),
            ("later", ORG, 25, "open"),
            ("one", ORG, 23, "claimed"),
            ("two", ORG, 24, "open"),
            ("own", PERSONAL, 3, "open"),
            ("library", LIBRARY, 4, "open"),
        ]:
            db.add(
                ReviewTask(
                    id=key,
                    tenant_id=tenant,
                    kind="essay_grade",
                    subject_id=key,
                    status=status,
                    due_at=frozen_clock + timedelta(hours=hours),
                )
            )
    outcome = await registry.review_deadlines(maker, platform)
    assert outcome == {"escalated": 1, "notified": 1}
    (message,) = platform.notifications
    assert (message.org_id, message.recipient.user_id, message.template, message.data) == (
        ORG,
        "usr_admin",
        "tavan.review_due",
        {"count": 2},
    )
    async with system_session(maker) as db:
        assert list(
            await db.scalars(select(ReviewTask.id).where(ReviewTask.status == "escalated"))
        ) == ["late"]


async def test_paging_tied_dates_and_names_under_new_inserts(app: Any, frozen_clock: datetime):
    async with system_session(app.state.sessionmaker) as db:

        def insert(key: str, title: str, when: datetime):
            db.add(Assessment(id=key, tenant_id=ORG, title=title, created_at=when))

        for key, title in [("a", "Data"), ("b", "Data"), ("c", "Research")]:
            insert(key, title, frozen_clock)
        insert("z", "Testing", frozen_clock - timedelta(minutes=5))
        await db.flush()
        stmt = select(Assessment).where(Assessment.tenant_id == ORG)

        async def recent(cursor: str | None):
            return await paginate(
                db,
                stmt,
                created_at=Assessment.created_at,
                id_=Assessment.id,
                limit=2,
                cursor=cursor,
            )

        async def alphabetic(cursor: str | None):
            return await paginate_ascending(
                db, stmt, key=Assessment.title, id_=Assessment.id, limit=1, cursor=cursor
            )

        first, token = await recent(None)
        by_name, name_token = await alphabetic(None)
        assert token and name_token and [r.id for r in first] == ["c", "b"]
        assert [r.id for r in by_name] == ["a"]
        insert("d", "Accounting", frozen_clock + timedelta(minutes=1))
        await db.flush()
        last, token = await recent(token)
        assert [r.id for r in last] == ["a", "z"] and token is None
        for wanted in ("b", "c", "z"):
            batch, name_token = await alphabetic(name_token)
            assert [r.id for r in batch] == [wanted]
        assert name_token is None


async def test_service_liveness_is_independent_from_accepting_new_work(
    client: Any, app: Any, monkeypatch: pytest.MonkeyPatch
):
    for path in ("/livez", "/readyz"):
        assert (await client.get(path)).json() == {"status": "ok"}

    def unavailable():
        raise ConnectionError

    monkeypatch.setattr(app.state, "sessionmaker", unavailable)
    response = await client.get("/readyz")
    assert response.status_code == 503 and response.json() == {"status": "unavailable"}
    monkeypatch.setattr(app.state, "shutting_down", True, raising=False)
    response = await client.get("/readyz")
    assert response.status_code == 503 and response.json() == {"status": "draining"}
    assert (await client.get("/livez")).status_code == 200
