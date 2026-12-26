"""Run with Core's integration harness and the shared product launcher on dedicated test databases."""

import asyncio
import os
import secrets
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from harness import Core, authorize, new_org, sign_up
from shared_product import product, success

pytestmark = pytest.mark.integration


async def test_reviewed_assessment(core: Core) -> None:
    assert core.rt.settings.env == "test"
    for name in ("CORE_TEST_POSTGRES", "TAVAN_TEST_POSTGRES"):
        assert "test" in os.environ[name].rsplit("/", 1)[1]
    person = await sign_up(core, "Planner")
    org = await new_org(core, person, "Tavan " + secrets.token_hex(4))
    token = await authorize(
        core,
        person.browser,
        "tavan-web",
        "openid profile email tavan.assessments:write tavan.assessments:read",
    )
    headers = {"Authorization": "Bearer " + token, "X-Resana-Org": org}
    async with product("tavan", core, SANDBOX_MODE="off") as (client, _):
        root = Path(os.environ["TAVAN_TEST_ROOT"])
        env = {
            **os.environ,
            "TAVAN_ENV": "test",
            "TAVAN_DATABASE_URL": os.environ["TAVAN_TEST_POSTGRES"],
            "TAVAN_SECRET_KEY": secrets.token_urlsafe(48),
            "TAVAN_OIDC_ISSUER": core.base_url,
            "TAVAN_OIDC_JWKS_URL": core.base_url + "/.well-known/jwks.json",
        }
        seed = await asyncio.create_subprocess_exec(
            str(root / ".venv/bin/python"), "-m", "tavan_api.seed.run", cwd=root, env=env
        )
        assert await seed.wait() == 0
        me = success(await client.get("/v1/me", headers=headers))
        assert me["org_id"] == org and me["can"]["recruiter"]
        catalogue = success(await client.get("/v1/tests?limit=100", headers=headers))["items"]
        roles = success(await client.get("/v1/role-templates?limit=100", headers=headers))["items"]
        assert catalogue and roles
        print("Core PKCE, Tavan recruiter permissions, library and role templates passed")
        items = {t["id"]: t for t in catalogue}
        reference = next(r for r in roles if len(r["components"]) > 1)
        tests = [items[c["test_id"]] for c in reference["components"][:2]]

        async def save(selection: list[dict[str, Any]], title: str) -> dict[str, Any]:
            body = {
                "title": title,
                "test_ids": [t["id"] for t in selection],
                "reviewed_versions": {t["id"]: t["version"] for t in selection},
                "max_minutes": sum(t["duration_min"] for t in selection),
                "publish": False,
            }
            request = {**headers, "Idempotency-Key": str(uuid4())}
            first = success(await client.post("/v1/assessments", headers=request, json=body), 201)
            replay = success(await client.post("/v1/assessments", headers=request, json=body), 201)
            assert first["id"] == replay["id"]
            assert first["status"] == "draft" and first["total_minutes"] == body["max_minutes"]
            assert [c["test_id"] for c in first["components"]] == body["test_ids"]
            return first

        one = await save(tests, "Baseline role")
        two = await save(tests[:1], "Short variant")
        assert two["id"] != one["id"]
        rows = success(await client.get("/v1/assessments?limit=100", headers=headers))["items"]
        assert {a["id"] for a in rows} == {one["id"], two["id"]} and len(rows) == 2
        print(
            "Two independent Tavan drafts created, exact catalogue order preserved, duplicate saves replayed"
        )
    await person.browser.aclose()
