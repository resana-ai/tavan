"""Employer assessments: build from library tests, a role template, a job text or from nothing;
add own questions; publish (which locks the content); duplicate to change content (spec §3)."""

import hashlib
import json
import re
from typing import Any, Literal

from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession

from tavan_api import clock
from tavan_api.errors import Problem
from tavan_api.events.outbox import audit
from tavan_api.ids import new_id
from tavan_api.listing import Listed, contains, folded, listing
from tavan_api.models.content import Item, RoleTemplate, Test, TestVersion
from tavan_api.models.hiring import Assessment
from tavan_api.platform import Platform
from tavan_api.problems import not_found
from tavan_api.services import coding
from tavan_api.services.common import LIBRARY, get
from tavan_api.services.invitations import org_defaults
from tavan_common.persian import search_key

MAX_COMPONENTS = 10
MAX_MINUTES = 180
CONTENT_FIELDS = {"components", "title"}
EDITABLE_AFTER_PUBLISH = {"deadline_days", "reminders"}


Sort = Literal["-created", "created", "title", "minutes", "-minutes"]


async def listed(
    session: AsyncSession,
    *,
    status: str | None = None,
    q: str | None = None,
    coding: bool | None = None,
    max_minutes: int | None = None,
    sort: str = "-created",
    limit: int = 20,
    cursor: str | None = None,
) -> Listed[Assessment]:
    """The organisation's assessments, searched in the database: for the page, the API and the assistant."""
    skills = func.array_to_string(Assessment.skills, "|")
    stmt = select(Assessment).where(*contains(q, Assessment.title, skills))
    if status:
        stmt = stmt.where(Assessment.status == status)
    if max_minutes:
        stmt = stmt.where(Assessment.total_minutes <= max_minutes)
    if coding is not None:
        with_code = or_(
            Assessment.components.contains([{"has_coding": True}]),
            Assessment.components.contains([{"kind": "coding"}]),
        )
        stmt = stmt.where(with_code if coding else ~with_code)
    sorts = {
        "created": Assessment.created_at,
        "title": folded(Assessment.title),
        "minutes": Assessment.total_minutes,
    }
    return await listing(
        session, stmt, sorts=sorts, sort=sort, id_=Assessment.id, limit=limit, cursor=cursor
    )


def view(assessment: Assessment) -> dict[str, Any]:
    return {
        "id": assessment.id,
        "title": assessment.title,
        "status": assessment.status,
        "components": assessment.components,
        "settings": assessment.settings,
        "total_minutes": assessment.total_minutes,
        "skills": assessment.skills,
        "published_at": assessment.published_at,
        "parent_id": assessment.parent_id,
        "version": assessment.version,
        "created_at": assessment.created_at,
        "updated_at": assessment.updated_at,
        "edit_url": f"/org/assessments/{assessment.id}",
        # the page says it before the button: this test has code and nobody can run it here
        "code_off": coding.switched_off()
        and any(c.get("has_coding") for c in assessment.components),
    }


async def library_component(
    session: AsyncSession, test: Test, index: int, *, weight: float = 1.0
) -> dict[str, Any]:
    version = await session.get(TestVersion, (test.id, test.current_version))
    assert version is not None  # noqa: S101
    return {
        "id": f"c{index + 1}",
        "kind": "library",
        "test_id": test.id,
        "test_version": version.version,
        "title": test.title_fa,
        "title_en": test.title_en,
        "minutes": version.duration_min,
        "weight": weight,
        "expectation": None,
        "skill_id": test.skill_id,
        "has_coding": test.has_coding,
    }


async def normalize_skills(platform: Platform, names: list[str]) -> list[str]:
    """Core's skills taxonomy when it answers; otherwise the library's own skill ids and titles."""
    normalized = await platform.skills_normalize(names)
    return normalized if normalized else [search_key(n).replace(" ", "-") for n in names]


async def tests_for_skills(session: AsyncSession, skills: list[str]) -> list[Test]:
    found: list[Test] = []
    tests = (
        await session.scalars(
            select(Test).where(Test.status == "active", Test.tenant_id == LIBRARY)
        )
    ).all()
    for skill in skills:
        needle = search_key(skill).replace(" ", "-")
        for test in tests:
            haystack = search_key(
                f"{test.skill_id} {test.slug} {test.title_fa} {test.title_en} {test.category}"
            ).replace(" ", "-")
            if needle and needle in haystack and test not in found:
                found.append(test)
                break
    return found


async def create(
    session: AsyncSession,
    platform: Platform,
    *,
    tenant_id: str,
    actor: str,
    title: str,
    test_ids: list[str] | None,
    role_template_id: str | None,
    skills: list[str] | None,
    max_minutes: int | None,
    ai_policy: str | None,
    publish: bool,
    reviewed_versions: dict[str, int] | None = None,
) -> Assessment:
    if reviewed_versions is not None and (
        publish
        or role_template_id
        or skills
        or not test_ids
        or not max_minutes
        or len(test_ids) != len(reviewed_versions)
        or set(test_ids) != set(reviewed_versions)
    ):
        raise Problem(
            422, "invalid-plan", "Select each reviewed test once and set a time limit for the draft"
        )
    ent = await platform.entitlements(tenant_id)
    active = int(
        await session.scalar(
            select(func.count()).select_from(Assessment).where(Assessment.status == "active")
        )
        or 0
    )
    cap = ent.limit("active_assessments")
    if publish and cap >= 0 and active >= cap:
        raise Problem(
            402,
            "quota-exceeded",
            "The plan's quota is used up",
            quota="active_assessments",
            allowance=cap,
        )
    defaults = await org_defaults(session, tenant_id)
    tests: list[Test] = []
    resolved_skills: list[str] = list(skills or [])
    if role_template_id:
        template = await session.get(RoleTemplate, role_template_id)
        if template is None:
            raise not_found("role template")
        for component in template.components:
            tid = component.get("test_id")
            test = await session.get(Test, tid) if tid else None
            if test is None and component.get("skill_id"):
                tests += (await tests_for_skills(session, [component["skill_id"]]))[:1]
            elif test is not None:
                tests.append(test)
        resolved_skills += template.skill_ids
    for tid in test_ids or []:
        test = await session.get(Test, tid)
        if test is None or test.status != "active":
            raise Problem(
                422, "invalid-component", "A library test is missing or retired", test_id=tid
            )
        if reviewed_versions is not None and reviewed_versions[tid] != test.current_version:
            raise Problem(
                422, "stale-plan", "The catalogue changed. Review the updated tests before saving."
            )
        tests.append(test)
    if skills:
        tests += await tests_for_skills(session, await normalize_skills(platform, skills))
    unique: list[Test] = []
    for test in tests:
        if test not in unique:
            unique.append(test)
    if len(unique) > MAX_COMPONENTS:
        raise Problem(422, "invalid-component", "An assessment has at most 10 components")
    components = [await library_component(session, t, i) for i, t in enumerate(unique)]
    total = sum(int(c["minutes"]) for c in components)
    if reviewed_versions is not None and max_minutes and total > max_minutes:
        raise Problem(
            422, "plan-over-budget", "The reviewed tests exceed the time limit", minutes=total
        )
    if max_minutes and total > max_minutes:  # keep the most relevant tests that fit
        kept: list[dict[str, Any]] = []
        used = 0
        for component in components:
            if used + int(component["minutes"]) <= max_minutes:
                kept.append(component)
                used += int(component["minutes"])
        components, total = kept, used
    if total > MAX_MINUTES:
        raise Problem(
            422, "invalid-component", "An assessment is at most 180 minutes", minutes=total
        )
    assessment = Assessment(
        id=new_id("asm"),
        tenant_id=tenant_id,
        title=title,
        status="draft",
        components=components,
        total_minutes=total,
        skills=sorted({t.skill_id for t in unique} | set(resolved_skills)),
        settings={
            "deadline_days": defaults.default_deadline_days,
            "randomize": True,
            "ai_policy": ai_policy or defaults.ai_policy_default,
            "accept_badges": [],
            "reminders": defaults.reminders,
        },
        created_by=actor,
    )
    session.add(assessment)
    await session.flush()
    if publish:
        await do_publish(session, platform, assessment, actor)
    return assessment


async def _validate_components(session: AsyncSession, components: list[dict[str, Any]]) -> int:
    if len(components) > MAX_COMPONENTS:
        raise Problem(422, "invalid-component", "An assessment has at most 10 components")
    seen: set[str] = set()
    total = 0
    for component in components:
        cid = str(component.get("id") or "")
        if not cid or cid in seen:
            raise Problem(422, "invalid-component", "Every component needs a unique id")
        seen.add(cid)
        if component.get("kind") == "library":
            test = await session.get(Test, component.get("test_id"))
            if test is None or test.status != "active":
                raise Problem(
                    422, "invalid-component", "A library test is missing or retired", component=cid
                )
            version = await session.get(TestVersion, (test.id, test.current_version))
            if version is None:
                raise Problem(
                    422, "invalid-component", "A library test version is unavailable", component=cid
                )
            component["minutes"] = int(component.get("minutes") or 0) or version.duration_min
            component["has_coding"] = test.has_coding
        elif component.get("kind") in {"items", "code"}:
            ids = component.get("item_ids") or (
                [component["item_id"]] if component.get("item_id") else []
            )
            if not ids:
                raise Problem(
                    422,
                    "invalid-component",
                    "An own-questions component needs questions",
                    component=cid,
                )
            component["has_coding"] = False
            for item_id in ids:
                row = (
                    await session.scalars(
                        select(Item).where(Item.id == item_id).order_by(Item.version.desc())
                    )
                ).first()
                if row is None:
                    raise Problem(
                        422,
                        "invalid-component",
                        "A question does not exist",
                        component=cid,
                        item_id=item_id,
                    )
                component["has_coding"] |= row.type in coding.CODE_TYPES
            component["minutes"] = int(component.get("minutes") or max(2, 2 * len(ids)))
        else:
            raise Problem(422, "invalid-component", "Unknown component kind", component=cid)
        total += int(component["minutes"])
    if total > MAX_MINUTES:
        raise Problem(
            422, "invalid-component", "An assessment is at most 180 minutes", minutes=total
        )
    return total


async def update(
    session: AsyncSession, platform: Platform, assessment: Assessment, patch: dict[str, Any]
) -> Assessment:
    """Draft: everything is editable. Active: only the default deadline and reminders (spec §3)."""
    if assessment.status == "archived":
        raise Problem(409, "assessment-locked", "An archived assessment cannot change")
    changing_content = bool(CONTENT_FIELDS & patch.keys()) or any(
        k in patch.get("settings", {}) for k in ("randomize", "ai_policy", "accept_badges")
    )
    if assessment.status == "active" and changing_content:
        raise Problem(
            409,
            "assessment-locked",
            "A published assessment cannot change; duplicate it",
            assessment_id=assessment.id,
        )
    if "title" in patch:
        assessment.title = str(patch["title"])
    if "components" in patch:
        components = [dict(c) for c in patch["components"]]
        assessment.total_minutes = await _validate_components(session, components)
        assessment.components = components
        assessment.skills = sorted({c["skill_id"] for c in components if c.get("skill_id")})
    if "settings" in patch:
        merged = {
            **assessment.settings,
            **{k: v for k, v in patch["settings"].items() if v is not None},
        }
        if merged.get("ai_policy") not in {"not_allowed", "allowed_with_disclosure"}:
            raise Problem(
                422, "validation-error", "ai_policy must be not_allowed or allowed_with_disclosure"
            )
        assessment.settings = merged
    assessment.version += 1
    return assessment


def _review_key(assessment: Assessment, snapshot: dict[str, Any]) -> str:
    encoded = json.dumps([assessment.id, assessment.version, snapshot], sort_keys=True)
    return hashlib.sha256(encoded.encode()).hexdigest()


async def publication_review(session: AsyncSession, assessment: Assessment) -> dict[str, Any]:
    """Compare an organisation's draft to its source without exposing prompts, keys or rubrics."""
    parent = await session.get(Assessment, assessment.parent_id) if assessment.parent_id else None
    previous = (parent.snapshot or {}) if parent else {}
    snapshot: dict[str, Any] = {}
    rows: list[dict[str, Any]] = []
    tests = {
        c["test_id"]
        for c in assessment.components
        if c.get("kind") == "library" and c.get("test_id")
    }
    ids = {i for c in assessment.components for i in (c.get("item_ids") or [c.get("item_id")]) if i}
    library = (
        {t.id: t for t in await session.scalars(select(Test).where(Test.id.in_(tests)))}
        if tests
        else {}
    )
    latest = (
        {
            r.id: r
            for r in (
                await session.execute(
                    select(Item.id, Item.version, Item.status, Item.origin, Item.reviewed_by)
                    .where(Item.id.in_(ids))
                    .ext(distinct_on(Item.id))
                    .order_by(Item.id, Item.version.desc())
                )
            ).all()
        }
        if ids
        else {}
    )
    before: dict[tuple[str, str], int] = {}
    for cid, block in previous.items():
        if block.get("test_id") and block.get("test_version"):
            before[(cid, block["test_id"])] = block["test_version"]
        for item_id, version in block.get("pins", {}).items():
            before[(cid, item_id)] = version

    for c in assessment.components:
        cid = c["id"]
        if c.get("kind") == "library" and c.get("test_id"):
            tid = c["test_id"]
            test = library.get(tid)
            version = test.current_version if test else None
            snapshot[cid] = {"test_id": tid, "test_version": version}
            rows.append(
                {
                    "component_id": cid,
                    "id": tid,
                    "kind": "library",
                    "previous": before.pop((cid, tid), None if previous else c.get("test_version")),
                    "version": version,
                    "ready": test is not None and test.status == "active",
                }
            )
        elif c.get("kind") in ("items", "code"):
            pins: dict[str, int] = {}
            for item_id in c.get("item_ids") or [c.get("item_id")]:
                row = latest.get(item_id)
                if row:
                    pins[item_id] = row.version
                rows.append(
                    {
                        "component_id": cid,
                        "id": item_id,
                        "kind": "item",
                        "previous": before.pop((cid, item_id), None),
                        "version": row.version if row else None,
                        "ready": bool(
                            row
                            and row.status == "active"
                            and (row.origin != "ai_drafted" or row.reviewed_by)
                        ),
                    }
                )
            snapshot[cid] = {"pins": pins}
    for (cid, source), old in before.items():
        rows.append(
            {
                "component_id": cid,
                "id": source,
                "kind": "removed",
                "previous": old,
                "version": None,
                "ready": True,
            }
        )
    return {
        "rows": rows,
        "key": _review_key(assessment, snapshot),
        "ready": bool(snapshot) and all(row["ready"] for row in rows),
    }


async def do_publish(
    session: AsyncSession,
    platform: Platform,
    assessment: Assessment,
    actor: str,
    *,
    review_key: str | None = None,
) -> Assessment:
    if assessment.status != "draft":
        raise Problem(
            409,
            "invalid-transition",
            "Only a draft can be published",
            current=assessment.status,
            target="active",
        )
    if not assessment.components:
        raise Problem(422, "invalid-component", "An assessment needs at least one component")
    await coding.require_answerable(session, assessment)
    ent = await platform.entitlements(assessment.tenant_id)
    cap = ent.limit("active_assessments")
    active = int(
        await session.scalar(
            select(func.count()).select_from(Assessment).where(Assessment.status == "active")
        )
        or 0
    )
    if cap >= 0 and active >= cap:
        raise Problem(
            402,
            "quota-exceeded",
            "The plan's quota is used up",
            quota="active_assessments",
            allowance=cap,
        )
    snapshot: dict[str, Any] = {}
    # JSONB changes must use fresh dictionaries. In-place edits can leave only
    # the snapshot persisted and old invitations resolving to newly edited items.
    components = [dict(c) for c in assessment.components]
    for component in components:
        if component["kind"] == "library":
            test = await session.get(Test, component["test_id"])
            if test is None or test.status != "active":
                raise Problem(422, "invalid-component", "The library test is no longer active")
            snapshot[component["id"]] = {
                "test_id": component["test_id"],
                "test_version": test.current_version,
            }
            component["test_version"] = snapshot[component["id"]]["test_version"]
        else:
            ids = component.get("item_ids") or [component["item_id"]]
            pins: dict[str, int] = {}
            for item_id in ids:
                row = (
                    await session.scalars(
                        select(Item).where(Item.id == item_id).order_by(Item.version.desc())
                    )
                ).first()
                if (
                    row is None
                    or row.status != "active"
                    or (row.origin == "ai_drafted" and not row.reviewed_by)
                ):
                    raise Problem(
                        422,
                        "invalid-component",
                        "Only approved, active questions can be published",
                        item_id=item_id,
                        item_status=row.status if row else None,
                    )
                pins[item_id] = row.version
            component["pins"] = pins
            snapshot[component["id"]] = {"pins": pins}
    if review_key is not None and review_key != _review_key(assessment, snapshot):
        raise Problem(412, "version-conflict", "Question versions changed. Review the draft again.")
    assessment.components = components
    assessment.snapshot = snapshot
    assessment.status, assessment.published_at = "active", clock.now()
    assessment.version += 1
    audit(
        session,
        tenant_id=assessment.tenant_id,
        actor=actor,
        action="assessment.published",
        target=assessment.id,
        details={"components": len(assessment.components)},
    )
    return assessment


async def archive(session: AsyncSession, assessment: Assessment, actor: str) -> Assessment:
    if assessment.status == "archived":
        return assessment
    assessment.status = "archived"
    assessment.version += 1
    from tavan_api.models.hiring import Invitation, PublicLink

    for link in (
        await session.scalars(
            select(PublicLink).where(
                PublicLink.assessment_id == assessment.id, PublicLink.status == "active"
            )
        )
    ).all():
        link.status = "closed"
    del Invitation
    audit(
        session,
        tenant_id=assessment.tenant_id,
        actor=actor,
        action="assessment.archived",
        target=assessment.id,
        details={},
    )
    return assessment


async def duplicate(session: AsyncSession, assessment: Assessment, actor: str) -> Assessment:
    """A content change = a copy to a new version; invitations already sent stay on the old one."""
    copy = Assessment(
        id=new_id("asm"),
        tenant_id=assessment.tenant_id,
        title=assessment.title,
        status="draft",
        components=[{k: v for k, v in c.items() if k != "pins"} for c in assessment.components],
        settings=dict(assessment.settings),
        total_minutes=assessment.total_minutes,
        skills=list(assessment.skills),
        parent_id=assessment.id,
        created_by=actor,
    )
    session.add(copy)
    await session.flush()
    return copy


async def delete_draft(session: AsyncSession, assessment: Assessment) -> None:
    if assessment.status != "draft":
        raise Problem(
            409, "assessment-locked", "Only a draft can be deleted; archive an active assessment"
        )
    await session.delete(assessment)


async def suggest_from_job(
    session: AsyncSession, platform: Platform, text: str, locale: str, org_id: str
) -> dict[str, Any]:
    """Suggest components from a job ad: Core's skill extraction and a model when they answer,
    the library's own keyword match otherwise. The employer always edits and confirms."""
    skills = await platform.skills_extract(text, locale)
    method = "core_skills"
    if not skills:
        method = "keywords"
        lowered = search_key(text)
        skills = sorted({w for w in re.findall(r"[\w\-+#.]+", lowered) if len(w) > 2})[:80]
    tests = await tests_for_skills(session, skills)
    ai = await platform.ai_chat(
        prompt_id="prompts/tavan/suggest-components",
        input={
            "job_text": text[:4000],
            "skills": skills[:30],
            "tests": [{"id": t.id, "title": t.title_en, "skill": t.skill_id} for t in tests],
        },
        locale=locale,
        org_id=org_id,
    )
    reasons: dict[str, str] = {}
    if ai and isinstance(ai.get("components"), list):
        wanted = {
            str(c.get("test_id")): str(c.get("reason", ""))
            for c in ai["components"]
            if isinstance(c, dict)
        }
        # a model that names none of these tests chose nothing: then the matched ones stay as they are
        if picked := [t for t in tests if t.id in wanted]:
            method, tests, reasons = "model", picked, wanted
    components = [
        await library_component(session, t, i) for i, t in enumerate(tests[:MAX_COMPONENTS])
    ]
    for component in components:
        component["reason"] = reasons.get(component["test_id"]) or "مهارت در متن آگهی دیده شد"
    return {
        "method": method,
        "skills": skills[:30],
        "components": components,
        "ai_available": ai is not None,
        "note": "پیشنهاد است؛ شما ویرایش و تأیید می‌کنید.",
    }


async def get_active(session: AsyncSession, assessment_id: str) -> Assessment:
    assessment = await get(session, Assessment, assessment_id)
    if assessment.status != "active":
        raise Problem(409, "assessment-not-active", "The assessment is not active")
    return assessment
