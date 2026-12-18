"""The organisation's question bank: create and edit with versions, review by someone other than the
author, retire, bias lint, statistics, CSV import, and AI drafts that never reach an assessment
without a human's approval (spec §3, §7)."""

import hashlib
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from tavan_api import clock
from tavan_api.domain import bias, csvimport
from tavan_api.errors import Problem
from tavan_api.events.outbox import audit, emit
from tavan_api.ids import new_id
from tavan_api.models.content import CodingTask, CsvImport, Item
from tavan_api.models.hiring import Assessment, OrgSettings
from tavan_api.platform import Platform
from tavan_api.problems import not_found
from tavan_api.services.common import LIBRARY, open_secret, seal_secret
from tavan_common.graderdb import ItemStat

TYPES = {"mcq_single", "mcq_multi", "numeric", "short", "essay", "code", "sql"}
MIN_STAT_ANSWERS = 30


def validate_key(
    item_type: str, key: dict[str, Any] | None, options: list[dict[str, Any]]
) -> dict[str, Any] | None:
    """The answer key must be complete before a question can go to review."""
    key = dict(key or {})
    if item_type in {"mcq_single", "mcq_multi"}:
        ids = {o["id"] for o in options}
        right = key.get("correct") or []
        if len(options) < 2 or not right or any(r not in ids for r in right):
            raise Problem(
                422, "key-required", "A multiple-choice question needs options and a correct option"
            )
        if item_type == "mcq_single" and len(right) != 1:
            raise Problem(
                422, "key-required", "A single-answer question has exactly one correct option"
            )
    elif item_type == "numeric":
        if "value" not in key and "formula" not in key:
            raise Problem(422, "key-required", "A numeric question needs a value or a formula")
    elif item_type == "short":
        if not key.get("accepted"):
            raise Problem(
                422, "key-required", "A short-answer question needs at least one accepted answer"
            )
    elif item_type == "essay":
        return None
    return key


def public_view(
    item: Item, *, task: CodingTask | None = None, reveal: bool = False, tenant: str | None = None
) -> dict[str, Any]:
    """What authors and reviewers see. ``reveal`` adds the key and hidden tests (author/reviewer only)."""
    data: dict[str, Any] = {
        "id": item.id,
        "version": item.version,
        "type": item.type,
        "pool": item.pool,
        "skill_ids": item.skill_ids,
        "lang": item.lang,
        "title": item.title,
        "body_md": item.body_md,
        "options": [{"id": o["id"], "text_md": o["text_md"]} for o in item.options],
        "rubric": item.rubric,
        "params": item.params,
        "alt_text": item.alt_text,
        "attachments": item.attachments,
        "difficulty": item.difficulty,
        "points": item.points,
        "status": item.status,
        "origin": item.origin,
        "author_id": item.author_id,
        "reviewed_by": item.reviewed_by,
        "bias_flags": item.bias_flags,
        "calibrated": item.irt_a is not None,
        "created_at": item.created_at,
        "updated_at": item.updated_at,
        "explanation_md": item.explanation_md,
    }
    if task is not None:
        data["coding"] = {
            "languages": task.languages,
            "starter_code": task.starter_code,
            "sample_tests": task.sample_tests,
            "checker": task.checker,
            "limits": task.limits,
            "sql_schema": task.sql_schema,
        }
    if reveal:
        data["key"] = open_secret(item.tenant_id, item.answer_key_enc)
        if task is not None:
            data["coding"]["hidden_tests"] = open_secret(item.tenant_id, task.hidden_tests_enc)
    return data


async def create(
    session: AsyncSession,
    platform: Platform,
    *,
    tenant_id: str,
    actor: str,
    data: dict[str, Any],
    origin: str = "human",
    pool: str = "org",
    status: str = "draft",
) -> Item:
    item_type = data["type"]
    if item_type not in TYPES:
        raise Problem(422, "validation-error", "Unknown question type")
    if tenant_id != LIBRARY:
        ent = await platform.entitlements(tenant_id)
        count = int(
            await session.scalar(
                select(func.count(func.distinct(Item.id))).where(Item.tenant_id == tenant_id)
            )
            or 0
        )
        cap = ent.limit("org_items")
        if cap >= 0 and count >= cap:
            raise Problem(
                402,
                "quota-exceeded",
                "The plan's quota is used up",
                quota="org_items",
                allowance=cap,
            )
    options = [
        {
            "id": str(o["id"]),
            "text_md": str(o["text_md"]),
            **({"pin_last": True} if o.get("pin_last") else {}),
        }
        for o in data.get("options") or []
    ]
    key = validate_key(item_type, data.get("key"), options) if item_type != "essay" else None
    if item_type in {"code", "sql"}:
        key = None
    if data.get("attachments") and not (data.get("alt_text") or "").strip():
        raise Problem(422, "alt-text-required", "Image questions need alt text")
    item = Item(
        id=new_id("itm"),
        version=1,
        tenant_id=tenant_id,
        type=item_type,
        pool=pool,
        skill_ids=list(data.get("skill_ids") or []),
        lang=data.get("lang", "fa"),
        title=data.get("title", ""),
        body_md=data["body_md"],
        options=options,
        answer_key_enc=seal_secret(tenant_id, key) if key is not None else None,
        rubric=data.get("rubric"),
        params=data.get("params"),
        explanation_md=data.get("explanation_md"),
        alt_text=data.get("alt_text"),
        attachments=data.get("attachments") or [],
        difficulty=data.get("difficulty", "medium"),
        points=float(data.get("points", 1.0)),
        status=status,
        origin=origin,
        author_id=actor,
        dedupe_key=hashlib.sha256(" ".join(data["body_md"].split()).encode()).hexdigest()[:32],
    )
    session.add(item)
    await session.flush()
    if item_type in {"code", "sql"}:
        await _write_task(session, item, data.get("coding") or {})
    return item


async def _write_task(session: AsyncSession, item: Item, coding: dict[str, Any]) -> CodingTask:
    languages = list(coding.get("languages") or (["sql"] if item.type == "sql" else []))
    if not languages:
        raise Problem(422, "validation-error", "A coding question needs at least one language")
    hidden = coding.get("hidden_tests") or []
    if not hidden:
        raise Problem(422, "key-required", "A coding question needs hidden tests")
    if item.type == "sql" and not coding.get("sql_schema"):
        raise Problem(422, "validation-error", "A SQL question needs its sample database")
    task = CodingTask(
        item_id=item.id,
        item_version=item.version,
        tenant_id=item.tenant_id,
        languages=languages,
        starter_code=coding.get("starter_code") or {},
        sample_tests=coding.get("sample_tests") or [],
        hidden_tests_enc=seal_secret(item.tenant_id, hidden),
        checker=coding.get("checker") or {},
        limits=coding.get("limits") or {},
        sql_schema=coding.get("sql_schema"),
        similarity_threshold=float(coding.get("similarity_threshold", 0.8)),
    )
    session.add(task)
    return task


async def latest(session: AsyncSession, item_id: str) -> Item:
    row = (
        await session.scalars(select(Item).where(Item.id == item_id).order_by(Item.version.desc()))
    ).first()
    if row is None:
        raise not_found("question")
    return row


async def only_a_private_draft(session: AsyncSession, item: Item, *, lock: bool = True) -> None:
    """Refuse a question that somebody else may have met: published once, in review, or in a test.
    With ``lock`` nobody can publish it before the change is saved."""
    versions = select(Item).where(Item.id == item.id).execution_options(populate_existing=True)
    rows = (await session.scalars(versions.with_for_update() if lock else versions)).all()
    used = await session.scalar(
        select(Assessment.id)
        .where(
            or_(
                Assessment.components.contains([{"item_ids": [item.id]}]),
                Assessment.components.contains([{"item_id": item.id}]),
            )
        )
        .limit(1)
    )
    if used is not None or any(row.status != "draft" for row in rows):
        raise Problem(
            409,
            "question-in-use",
            "The question was published, waits for review or is in a test",
            detail="This question was published, waits for review or is in a test. It is changed only "
            "after the person's yes",
        )


async def task_of(session: AsyncSession, item: Item) -> CodingTask | None:
    return await session.get(CodingTask, (item.id, item.version))


async def edit(
    session: AsyncSession, platform: Platform, item: Item, patch: dict[str, Any], actor: str
) -> Item:
    """Editing a question that is or was in use (``active``, ``pilot``, ``retired``) makes
    version + 1 (answers stay pinned to the old one); a draft is edited in place."""
    target = item
    key_now = open_secret(item.tenant_id, item.answer_key_enc)
    if item.status in {"active", "pilot", "retired"}:
        target = Item(
            id=item.id,
            version=item.version + 1,
            tenant_id=item.tenant_id,
            type=item.type,
            pool=item.pool,
            skill_ids=list(item.skill_ids),
            lang=item.lang,
            title=item.title,
            body_md=item.body_md,
            options=list(item.options),
            answer_key_enc=item.answer_key_enc,
            rubric=item.rubric,
            params=item.params,
            explanation_md=item.explanation_md,
            alt_text=item.alt_text,
            attachments=list(item.attachments),
            difficulty=item.difficulty,
            points=item.points,
            status="draft",
            origin=item.origin,
            author_id=actor,
            dedupe_key=item.dedupe_key,
        )
        session.add(target)
        old_task = await task_of(session, item)
        if old_task is not None:
            session.add(
                CodingTask(
                    item_id=item.id,
                    item_version=target.version,
                    tenant_id=item.tenant_id,
                    languages=old_task.languages,
                    starter_code=old_task.starter_code,
                    sample_tests=old_task.sample_tests,
                    hidden_tests_enc=old_task.hidden_tests_enc,
                    checker=old_task.checker,
                    limits=old_task.limits,
                    sql_schema=old_task.sql_schema,
                    similarity_threshold=old_task.similarity_threshold,
                )
            )
        await session.flush()
    for field in (
        "title",
        "body_md",
        "skill_ids",
        "lang",
        "rubric",
        "params",
        "explanation_md",
        "alt_text",
        "difficulty",
        "points",
    ):
        if field in patch:
            setattr(target, field, patch[field])
    if "options" in patch:
        target.options = [
            {"id": str(o["id"]), "text_md": str(o["text_md"])} for o in patch["options"]
        ]
    if "key" in patch and target.type != "essay":
        key = validate_key(target.type, patch["key"], target.options)
        target.answer_key_enc = seal_secret(target.tenant_id, key)
    elif "options" in patch and key_now is not None and target.type in {"mcq_single", "mcq_multi"}:
        validate_key(target.type, key_now, target.options)
    if "coding" in patch and target.type in {"code", "sql"}:
        task = await task_of(session, target)
        coding = patch["coding"]
        if task is None:
            await _write_task(session, target, coding)
        else:
            if "hidden_tests" in coding:
                task.hidden_tests_enc = seal_secret(target.tenant_id, coding["hidden_tests"])
            for field in (
                "languages",
                "starter_code",
                "sample_tests",
                "checker",
                "limits",
                "sql_schema",
                "similarity_threshold",
            ):
                if field in coding:
                    setattr(task, field, coding[field])
    if target.attachments and not (target.alt_text or "").strip():
        raise Problem(422, "alt-text-required", "Image questions need alt text")
    target.status = "draft" if target.status == "draft" else target.status
    target.reviewed_by = None if target.status == "draft" else target.reviewed_by
    target.bias_flags = []
    return target


async def submit_review(session: AsyncSession, item: Item) -> Item:
    if item.status != "draft":
        raise Problem(
            409,
            "invalid-transition",
            "Only a draft can be submitted for review",
            current=item.status,
            target="in_review",
        )
    if item.type in {"mcq_single", "mcq_multi", "numeric", "short"}:
        validate_key(item.type, open_secret(item.tenant_id, item.answer_key_enc), item.options)
    if item.attachments and not (item.alt_text or "").strip():
        raise Problem(422, "alt-text-required", "Image questions need alt text")
    item.status = "in_review"
    return item


async def decide(
    session: AsyncSession,
    platform: Platform,
    item: Item,
    *,
    approve: bool,
    reviewer: str,
    self_review: bool,
    settings: OrgSettings | None,
    reason: str | None,
) -> Item:
    """A reviewer other than the author decides. A one-person organisation's admin may review their
    own question when the organisation setting allows it, and that is recorded in the audit log."""
    if item.status != "in_review":
        raise Problem(
            409,
            "invalid-transition",
            "Only a question in review can be decided",
            current=item.status,
            target="active",
        )
    if item.author_id == reviewer:
        if not (self_review and settings is not None and settings.self_review_allowed):
            raise Problem(403, "reviewer-is-author", "The reviewer cannot be the author")
        audit(
            session,
            tenant_id=item.tenant_id,
            actor=reviewer,
            action="item.self_review",
            target=item.id,
            details={"version": item.version},
        )
    if approve:
        item.status, item.reviewed_by = "active", reviewer
    else:
        item.status = "draft"
        item.bias_flags = [*item.bias_flags, {"code": "rejected", "message": (reason or "")[:300]}]
    audit(
        session,
        tenant_id=item.tenant_id,
        actor=reviewer,
        action="item.approved" if approve else "item.rejected",
        target=item.id,
        details={"version": item.version},
    )
    return item


async def retire(session: AsyncSession, item: Item, actor: str) -> Item:
    if item.status == "retired":
        return item
    item.status = "retired"
    audit(
        session,
        tenant_id=item.tenant_id,
        actor=actor,
        action="item.retired",
        target=item.id,
        details={"version": item.version},
    )
    return item


async def bias_lint(
    session: AsyncSession, platform: Platform, item: Item, locale: str, org_id: str | None
) -> dict[str, Any]:
    """Rule-based checks always; a model's findings added when one answers (a person still decides)."""
    text = " ".join([item.body_md, *[o["text_md"] for o in item.options]])
    findings = [
        f.__dict__
        for f in bias.lint(text, has_image=bool(item.attachments), alt_text=item.alt_text)
    ]
    ai = await platform.ai_chat(
        prompt_id="prompts/tavan/bias-lint",
        input={"text": text[:4000]},
        locale=locale,
        org_id=org_id,
    )
    method = "rules"
    if ai and isinstance(ai.get("findings"), list):
        method = "rules+model"
        findings += [
            {
                "code": str(f.get("code", "model")),
                "message_fa": str(f.get("message", "")),
                "message_en": str(f.get("message", "")),
                "excerpt": str(f.get("excerpt", ""))[:40],
                "source": "model",
            }
            for f in ai["findings"]
            if isinstance(f, dict)
        ]
    item.bias_flags = findings
    return {
        "item_id": item.id,
        "version": item.version,
        "method": method,
        "findings": findings,
        "ai_available": ai is not None,
    }


async def stats(session: AsyncSession, item: Item) -> dict[str, Any]:
    row = await session.get(ItemStat, (item.id, item.version))
    if row is None or row.n < MIN_STAT_ANSWERS:
        return {
            "item_id": item.id,
            "version": item.version,
            "available": False,
            "answers": row.n if row else 0,
            "needed": MIN_STAT_ANSWERS,
            "label": "بدون کالیبراسیون: نمره‌ی خام",
        }
    return {
        "item_id": item.id,
        "version": item.version,
        "available": True,
        "answers": row.n,
        "p_value": row.p_value,
        "point_biserial": row.point_biserial,
        "option_distribution": row.option_dist,
        "dif_flags": row.dif_flags,
        "label": "بدون کالیبراسیون: نمره‌ی خام",
    }


async def import_csv(
    session: AsyncSession, platform: Platform, *, tenant_id: str, actor: str, text: str
) -> CsvImport:
    parsed = csvimport.parse_items(text)
    if parsed.fatal:
        raise Problem(422, "validation-error", parsed.fatal)
    rows: list[dict[str, Any]] = []
    accepted = 0
    for row in parsed.rows:
        if not row.ok or row.data is None:
            rows.append({"row": row.row, "ok": False, "error": row.error})
            continue
        try:
            item = await create(session, platform, tenant_id=tenant_id, actor=actor, data=row.data)
        except Problem as exc:
            rows.append({"row": row.row, "ok": False, "error": exc.title})
            continue
        accepted += 1
        rows.append({"row": row.row, "ok": True, "item_id": item.id})
    record = CsvImport(
        id=new_id("imp"),
        tenant_id=tenant_id,
        kind="items",
        status="done",
        total=len(parsed.rows),
        accepted=accepted,
        rows=rows,
        created_by=actor,
    )
    session.add(record)
    return record


async def ai_drafts(
    session: AsyncSession,
    platform: Platform,
    *,
    tenant_id: str,
    actor: str,
    skill: str,
    level: str,
    kind: str,
    count: int,
    locale: str,
    samples: list[str],
) -> list[Item]:
    """Ask the model for draft questions. Each becomes a ``draft`` with ``origin=ai_drafted`` and a
    bias lint: nothing enters an assessment until a reviewer approves it. No model → 503."""
    ent = await platform.entitlements(tenant_id)
    month_start = clock.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    used = int(
        await session.scalar(
            select(func.count())
            .select_from(Item)
            .where(
                Item.tenant_id == tenant_id,
                Item.origin == "ai_drafted",
                Item.created_at >= month_start,
            )
        )
        or 0
    )
    cap = ent.limit("ai_drafts")
    if cap >= 0 and used + count > cap:
        raise Problem(
            402,
            "quota-exceeded",
            "The plan's quota is used up",
            quota="ai_drafts",
            allowance=cap,
            used=used,
        )
    answer = await platform.ai_chat(
        prompt_id="prompts/tavan/draft-item",
        input={
            "skill": skill,
            "level": level,
            "type": kind,
            "count": count,
            "samples": samples[:5],
        },
        locale=locale,
        org_id=tenant_id,
    )
    if not answer or not isinstance(answer.get("items"), list):
        raise Problem(503, "ai-unavailable", "AI is unavailable right now")
    out: list[Item] = []
    for raw in answer["items"][:count]:
        if not isinstance(raw, dict) or raw.get("type", kind) != kind:
            continue
        try:
            options = (
                [{"id": o["id"], "text_md": o["text"]} for o in raw.get("options", [])]
                if kind in {"mcq_single", "mcq_multi"}
                else []
            )
            if len({o["id"] for o in options}) != len(options):
                continue
            if kind == "numeric":
                key = {"value": raw["value"]}
            elif kind == "short":
                key = {"accepted": raw.get("accepted", [])}
            else:
                key = {"correct": raw.get("correct", [])}
            data = {
                "type": kind,
                "lang": locale,
                "body_md": raw["body"],
                "options": options,
                "skill_ids": [skill],
                "difficulty": level,
                "key": key,
                "explanation_md": raw.get("explanation"),
            }
            item = await create(
                session, platform, tenant_id=tenant_id, actor=actor, data=data, origin="ai_drafted"
            )
        except Problem, KeyError, TypeError:
            continue
        findings = [f.__dict__ for f in bias.lint(item.body_md)]
        item.bias_flags = findings
        out.append(item)
    emit(
        session,
        type="tavan.item.drafted",
        subject=tenant_id,
        tenant_id=tenant_id,
        data={"count": len(out)},
        private=True,
    )
    return out
