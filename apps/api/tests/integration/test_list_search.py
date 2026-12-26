"""The tests, assessments, questions and results are searched, filtered, sorted and counted over the whole stock, not over one page:
a record behind 130 others is found in every spelling, by its own organisation only."""

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient

from tavan_api.db import system_session
from tavan_api.models.attempts import Attempt
from tavan_api.models.content import Item
from tavan_api.models.hiring import Assessment, Invitation
from tavan_api.services.common import cipher
from tavan_common.graderdb import Score
from tests.integration.test_agent_actions import caller  # noqa: F401 - fixture
from tests.integration.test_employer_flow import make_assessment
from tests.integration.test_mcp import Mcp, data, mcp  # noqa: F401 - fixture

NAME = "آرش رضایی"

pytestmark = [pytest.mark.integration, pytest.mark.anyio]
OLD = datetime(2026, 1, 1, tzinfo=UTC)
# one record, typed as people type: half-space or none, Arabic letters, Persian digits, a part of a word
SPELLINGS = (
    "نرم‌افزار",
    "نرم افزار",
    "نرمافزار",
    "ارشد نرم",
    "react",
    "REACT 12",
    "ری‌اکت ۱۲",
    "كارشناس",
    "افزا",
    "رے‌اکت ١٢",
    "ک\u0670ار\u06d6شناس",
    "cv ۴۲",
)
TITLE = "کارشناس ارشد نرم‌افزار React ری‌اکت ۱۲ ＣＶ４２"


async def every_page(client: AsyncClient, path: str, **params: Any) -> list[dict[str, Any]]:
    """All rows by following the cursor; every page but the last is full."""
    rows: list[dict[str, Any]] = []
    cursor = None
    while True:
        query = {**params, "limit": 50} | ({"cursor": cursor} if cursor else {})
        response = await client.get(path, params=query)
        assert response.status_code == 200, response.text
        page = response.json()
        rows += page["items"]
        cursor = page["next_cursor"]
        if cursor is None:
            assert page["total"] == len(rows) == len({r["id"] for r in rows})
            return rows
        assert len(page["items"]) == 50


async def refused(client: AsyncClient, path: str) -> None:
    """Odd input is an empty result or a clear refusal, never a fault of the server."""
    for q in ("%", "_", "\\", "'; --", "\x00", "\u200c", "((", "😀", " "):
        assert (await client.get(path, params={"q": q})).status_code in (200, 400, 422), q
    for cursor in ("x", "W10", "WyJhIiwxLCJiIl0", "٣"):
        assert (await client.get(path, params={"cursor": cursor})).status_code == 400, cursor


async def test_tied_long_persian_titles_page_without_lost_rows(
    client: AsyncClient, app: Any, stock: str
) -> None:
    async with system_session(app.state.sessionmaker) as session:
        for key in ("asm_001", "asm_002"):
            row = await session.get(Assessment, key)
            assert row is not None
            row.title = "مدیریت محصول " * 7

    params = {"q": "مديريت محصول", "limit": "1", "sort": "title"}
    first = (await client.get("/v1/assessments", params=params)).json()
    assert first["total"] == 2
    assert [item["id"] for item in first["items"]] == ["asm_001"]
    second = (
        await client.get("/v1/assessments", params={**params, "cursor": first["next_cursor"]})
    ).json()
    assert second["total"] == 2 and second["next_cursor"] is None
    assert [item["id"] for item in second["items"]] == ["asm_002"]


@pytest.fixture
async def stock(app: Any, client: AsyncClient, as_user: Any, library: dict[str, int]) -> str:
    """131 assessments, questions and results of one organisation; the first of each is the one to find."""
    parent = await make_assessment(client, as_user, ["excel-basic"])
    now = datetime.now(UTC)
    async with system_session(app.state.sessionmaker) as session:
        mine = await session.get(Assessment, parent["id"])
        assert mine is not None
        org = mine.tenant_id
        for n in range(131):
            made = {"tenant_id": org, "created_at": OLD + timedelta(hours=n)}
            session.add(
                Assessment(
                    id=f"asm_{n:03d}",
                    title=TITLE if n == 0 else f"فروش {n:03d}",
                    total_minutes=10 + n % 4 * 10,
                    components=[{"id": "c", "has_coding": n % 2 == 0}],
                    **made,
                )
            )
            session.add(
                Item(
                    id=f"itm_{n:03d}",
                    version=1,
                    skill_ids=["sales"],
                    type="essay",
                    body_md=TITLE if n == 0 else f"پرسش {n:03d}",
                    **made,
                )
            )
            withdrawn = n == 1
            session.add(
                Invitation(
                    id=f"inv_{n:03d}",
                    assessment_id=parent["id"],
                    contact_hmac=f"c{n}",
                    contact_enc=cipher().encrypt(org, "{}"),
                    name_enc=cipher().encrypt(org, NAME if n < 2 else f"داوطلب {n:03d}"),
                    channel="link",
                    token_hash=f"t{n}",
                    status="withdrawn" if withdrawn else "completed",
                    consent_at=None if withdrawn else now,
                    deadline_at=now,
                    **made,
                )
            )
            session.add(
                Attempt(
                    id=f"att_{n:03d}",
                    mode="employer",
                    assessment_id=parent["id"],
                    invitation_id=f"inv_{n:03d}",
                    candidate_ref=f"inv_{n:03d}",
                    external_ref=f"KDR-{n:03d}",
                    status="scored",
                    started_at=now,
                    last_activity_at=now,
                    **made,
                )
            )
            session.add(
                Score(
                    attempt_id=f"att_{n:03d}", tenant_id=org, mode="employer", scaled=float(n % 90)
                )
            )
    return str(parent["id"])


async def test_assessments_and_questions_are_searched_over_all_pages(
    client: AsyncClient, stock: str, as_user: Any
) -> None:
    as_user("usr_admin")  # the questions are for those who write or review them
    for path, wanted in (("/v1/assessments", "asm_000"), ("/v1/items", "itm_000")):
        for q in SPELLINGS:
            found = (await client.get(path, params={"q": q})).json()
            assert [r["id"] for r in found["items"]] == [wanted] and found["total"] == 1, (path, q)
        await refused(client, path)
    result = (
        await client.get("/v1/assessments", params={"status": "draft", "q": "فروش 120"})
    ).json()
    assert [r["id"] for r in result["items"]] == ["asm_120"]
    assert result["total"] == 1
    some = await every_page(
        client, "/v1/assessments", coding="true", max_minutes=20, sort="-minutes", q="فروش"
    )
    assert some and all(r["total_minutes"] <= 20 for r in some)
    assert [r["total_minutes"] for r in some] == sorted(
        (r["total_minutes"] for r in some), reverse=True
    )


async def test_results_are_searched_by_name_and_reference_and_never_count_who_withdrew(
    client: AsyncClient, stock: str
) -> None:
    path = f"/v1/assessments/{stock}/results"
    everybody = (await client.get(path, params={"limit": 50})).json()
    assert everybody["total"] == 130 and len(everybody["items"]) == 50
    for q in ("ارش", "آرش رضايي", "رضایی", "kdr-000", "KDR-۰۰۰"):
        found = (await client.get(path, params={"q": q})).json()
        assert [r["attempt_id"] for r in found["items"]] == ["att_000"] and found["total"] == 1, q
    assert (await client.get(path, params={"q": "KDR-001"})).json()["total"] == 0


async def test_the_public_catalogue_filters_before_it_pages(
    anon: AsyncClient, library: dict[str, int]
) -> None:
    everything = (await anon.get("/v1/tests", params={"limit": 100})).json()
    short = [t for t in everything["items"] if t["duration_min"] <= 20]
    first = (await anon.get("/v1/tests", params={"max_minutes": 20, "limit": 2})).json()
    assert first["total"] == len(short) and len(first["items"]) == min(2, len(short))
    cheap = (await anon.get("/v1/tests", params={"sort": "price", "limit": 100})).json()["items"]
    assert [t["price_irr"] for t in cheap] == sorted(t["price_irr"] for t in cheap)
    for test in everything["items"][
        :5
    ]:  # as the title is stored, and with its half-spaces typed as spaces
        for q in (
            test["title_fa"],
            test["title_fa"].replace("\u200c", " "),
            test["title_en"].upper(),
        ):
            hits = (await anon.get("/v1/tests", params={"q": q, "limit": 100})).json()["items"]
            assert test["slug"] in [t["slug"] for t in hits], q
    await refused(anon, "/v1/tests")


async def test_the_search_over_all_products_finds_what_this_person_may_open(
    client: AsyncClient,
    stock: str,
    mcp: Mcp,  # noqa: F811
    as_user: Any,
) -> None:
    async def search(q: str, **more: Any) -> dict[str, Any]:
        return data(await mcp.call("search_records", q=q, **more))

    mcp.act("usr_recruiter", agent="resana.search", scope="tavan.assessments:read")
    for q in SPELLINGS:
        found = await search(q)
        ours = [i["id"] for i in found["items"] if i["kind"] == "assessment"]
        assert ours == ["asm_000"] and found["items"][0]["id"] == "asm_000", q
    item = found["items"][0]
    assert item["kind"] == "assessment" and item["title"] == TITLE
    assert item["url"].endswith("/org/assessments/asm_000")
    many = await search("فروش", limit=5)
    assert many["total"] == 130 and len(many["items"]) == 5
    tests = [i for i in (await search("excel"))["items"] if i["kind"] == "test"]
    assert all("excel" in f"{i['title']} {i['note']}".lower() for i in tests)
    assert [i for i in tests if i["url"].endswith("/tests/excel-basic")]
    nothing = {"total": 0, "items": []}
    assert await search(NAME) == nothing  # a candidate is not a kind of this search
    assert await search("فروش قناری") == nothing and await search("\u200c\u200c") == nothing
    mcp.act("usr_recruiter", agent="resana.search", scope="tavan.badges:read")
    assert await search("react") == nothing
    mcp.act("usr_stranger", agent="resana.search", scope="tavan.assessments:read")
    assert await search("react") == nothing  # no role in the company (any more)
    mcp.act("usr_recruiter", agent="resana.search", scope="tavan.assessments:read", org="org_other")
    assert await search("react") == nothing  # another company
