import pytest
from httpx import AsyncClient

from tests.integration.conftest import ok

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def test_catalog_is_public_and_filterable(anon: AsyncClient, library: dict[str, int]) -> None:
    assert library["tests"] == 30
    page = await ok(await anon.get("/v1/tests?limit=100"))
    assert len(page["items"]) == 30
    python = await ok(await anon.get("/v1/tests?skill=python&level=basic"))
    assert [t["slug"] for t in python["items"]] == ["python-basic"]
    coding = await ok(await anon.get("/v1/tests?coding=true&limit=100"))
    assert coding["items"] and all(t["has_coding"] for t in coding["items"])
    fa = await ok(await anon.get("/v1/tests?q=" + "حسابداری" + "&limit=100"))
    assert any(t["slug"].startswith("accounting") for t in fa["items"])


async def test_test_page_shows_sections_signals_price_and_the_disclaimer(
    anon: AsyncClient, library: dict[str, int]
) -> None:
    detail = await ok(await anon.get("/v1/tests/backend-python-intermediate"))
    assert detail["duration_min"] == 75 and detail["price_irr"] == 1_990_000
    assert len(detail["sections"]) == 4 and "similarity" in detail["signals"]
    assert "گواهی‌نامه‌ی دولتی" in detail["not_official"]
    assert detail["is_new"] is True  # fewer than 200 calibrated attempts so far
    sample = await ok(await anon.get("/v1/tests/python-basic/sample"))
    assert sample and all("correct" not in str(q) and "key" not in q for q in sample)


async def test_role_templates_and_languages(anon: AsyncClient, library: dict[str, int]) -> None:
    templates = await ok(await anon.get("/v1/role-templates"))
    assert len(templates["items"]) == 10
    one = await ok(await anon.get("/v1/role-templates/rt_accountant"))
    assert len(one["components"]) == 3
    languages = await ok(await anon.get("/v1/languages"))
    assert {"python", "javascript", "typescript", "java", "go", "php", "cpp", "sql"} <= {
        lang["id"] for lang in languages
    }


async def test_unknown_test_is_a_problem_with_tavan_type(
    anon: AsyncClient, library: dict[str, int]
) -> None:
    response = await anon.get("/v1/tests/nope")
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["type"] == "https://tavan.resana.ai/problems/not-found"


async def test_whoami_tells_the_web_app_what_to_show(
    client: AsyncClient, as_user, library: dict[str, int]
) -> None:  # type: ignore[no-untyped-def]
    as_user("usr_admin")
    me = await ok(await client.get("/v1/me"))
    assert (
        me["org_id"] == "org_acme"
        and me["can"]["admin"] is True
        and me["can"]["author"] is True
        and me["ops"] is False
    )
    as_user("usr_viewer")
    viewer = await ok(await client.get("/v1/me"))
    assert viewer["can"] == {
        "admin": False,
        "recruiter": False,
        "results": False,
        "author": False,
        "reviewer": False,
    }
    as_user("usr_ali", org=None)
    candidate = await ok(await client.get("/v1/me"))
    assert candidate["org_id"] is None and candidate["orgs"] == [] and candidate["can"] == {}
