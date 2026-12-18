"""Scoring one attempt: closed questions at once, code through the sandbox's hidden tests, essays
through a person (an AI suggestion is only a suggestion), a 0-100 score with its uncertainty, the
level, the integrity report and the ``tavan.attempt.scored`` event.

Nothing here lets a signal change a score: a flag only makes the result *provisional* until a person
decides (spec §3, §10). The same function re-scores after a human grade, a decision, an appeal or an
accepted question report and publishes the next ``revision``.
"""

import zlib
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import structlog
from sqlalchemy import select

from tavan_common import scoring
from tavan_common.answers import mark
from tavan_common.graderdb import Fingerprint, IntegrityReport, KnownSolution, Score, ScoreRevision
from tavan_grader.ai import EssayAi
from tavan_grader.api_client import Api, SandboxBusy
from tavan_grader.db import SessionMaker, system_session
from tavan_grader.evidence import EvidenceStore
from tavan_grader.integrity import signals as signal_rules
from tavan_grader.integrity import similarity
from tavan_grader.outbox import emit
from tavan_grader.settings import Settings

log = structlog.get_logger()
MODEL_VERSION = "tavan-score/1"
CODE_TYPES = {"code", "sql"}
CLOSED_TYPES = {"mcq_single", "mcq_multi", "numeric", "short"}
DEFAULT_THRESHOLD = 0.8


@dataclass
class Graded:
    score: Score
    changed: bool
    event_emitted: bool


def _effective_essay(grades: list[dict[str, Any]], item_id: str) -> tuple[float, float] | None:
    mine = [
        g for g in grades if g["item_id"] == item_id and g["source"] in {"human", "second", "third"}
    ]
    if not mine:
        return None
    third = [g for g in mine if g["source"] == "third"]
    if third:
        return third[-1]["total"], third[-1]["max_total"]
    first = [g for g in mine if g["source"] == "human"]
    second = [g for g in mine if g["source"] == "second"]
    if first and second:
        return (first[-1]["total"] + second[-1]["total"]) / 2, first[-1]["max_total"]
    return mine[-1]["total"], mine[-1]["max_total"]


def _when(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value.replace("Z", "+00:00")) if value else None


def _choice(item: dict[str, Any]) -> list[str] | None:
    answer = (item["response"] or {}).get("answer") or {}
    picked = answer.get("choice_ids")
    return sorted(picked) if picked else None


async def _marks(
    bundle: dict[str, Any], api: Api, ai: EssayAi, attempt_id: str
) -> tuple[list[dict[str, Any]], set[str]]:
    """Per-question marks and the reasons a person still has to look (essay, judge)."""
    reasons: set[str] = set()
    out: list[dict[str, Any]] = []
    for item in bundle["items"]:
        entry: dict[str, Any] = {
            "item_id": item["item_id"],
            "item_version": item["item_version"],
            "section": item["section"],
            "component": item["component"],
            "type": item["type"],
            "points": item["points"],
            "excluded": bool(item["excluded"]),
            "pilot": item["status"] == "pilot",
            "choice": _choice(item),
            "own": item["own"],
            "needs_human": False,
        }
        response = item["response"] or {}
        kind = item["type"]
        if kind in CLOSED_TYPES:
            correct = mark(kind, item["key"] or {}, response.get("answer"))
            entry["correct"] = float(correct or 0.0)
        elif kind == "essay":
            answer = str((response.get("answer") or {}).get("text") or "")
            effective = _effective_essay(bundle["essay_grades"], item["item_id"])
            if not answer.strip():
                entry["correct"] = 0.0
            elif effective is not None:
                entry["correct"] = effective[0] / effective[1] if effective[1] else 0.0
            else:
                entry["needs_human"] = True
                reasons.add("essay")
                suggestion = await ai.suggest(
                    body=item.get("body_md") or "",
                    rubric=item["rubric"] or {},
                    answer=answer,
                    locale=bundle["attempt"]["locale"],
                    org_id=bundle["attempt"]["tenant_id"]
                    if bundle["attempt"]["mode"] == "employer"
                    else None,
                )
                if suggestion:
                    entry["ai_suggestion"] = suggestion
                else:
                    entry["waiting"] = True  # unread is not wrong: it counts once a person marks it
                entry["correct"] = (
                    (suggestion["total"] / suggestion["max"])
                    if suggestion and suggestion["max"]
                    else 0.0
                )
        elif kind in CODE_TYPES:
            code = (
                (response.get("codes") or {}).get(response.get("language") or "")
                or response.get("code")
                or ""
            )
            if not code.strip():
                entry["correct"] = 0.0
            else:
                try:
                    verdict = await api.judge(attempt_id, item["item_id"])
                except SandboxBusy:
                    reasons.add("judge")
                    # not run yet is not wrong: it counts once the judge has answered
                    entry["correct"], entry["judge_pending"], entry["waiting"] = 0.0, True, True
                else:
                    total = verdict["total_weight"] or 0
                    entry["correct"] = verdict["passed_weight"] / total if total else 0.0
                    entry["judge"] = {
                        "verdict": verdict["verdict"],
                        "cases": verdict["cases"],
                        "passed_weight": verdict["passed_weight"],
                        "total_weight": total,
                        "language": verdict.get("language"),
                    }
                    entry["similarity_threshold"] = verdict.get(
                        "similarity_threshold", DEFAULT_THRESHOLD
                    )
        else:
            entry["correct"] = 0.0
        out.append(entry)
    return out, reasons


def _scored(entries: list[dict[str, Any]], bundle: dict[str, Any]) -> list[scoring.Scored]:
    by_id = {i["item_id"]: i for i in bundle["items"]}
    return [
        scoring.Scored(
            e["item_id"],
            e["correct"],
            e["points"],
            e["section"],
            by_id[e["item_id"]]["a"],
            by_id[e["item_id"]]["b"],
            excluded=e["excluded"] or e["pilot"] or bool(e.get("waiting")),
        )
        for e in entries
    ]


def _sections(
    entries: list[dict[str, Any]], bundle: dict[str, Any], mode: str
) -> tuple[list[dict[str, Any]], scoring.Result]:
    """Per-section (library test) or per-component (employer) scores and the overall one."""
    scored = _scored(entries, bundle)
    if mode != "employer" or not bundle.get("assessment"):
        overall = scoring.score(scored)
        titles = {s["id"]: s["title"] for s in bundle["sections"]}
        by_section: list[dict[str, Any]] = [
            {"id": sid, "component": None, "title": titles.get(sid, sid), "scaled": round(value, 1)}
            for sid, value in overall.sections.items()
        ]
        return by_section, overall
    weights = {c["id"]: float(c.get("weight") or 1.0) for c in bundle["assessment"]["components"]}
    titles = {c["id"]: c.get("title") or c["id"] for c in bundle["assessment"]["components"]}
    rows: list[dict[str, Any]] = []
    parts: list[tuple[float, scoring.Result]] = []
    for component, weight in weights.items():
        subset = [s for s, e in zip(scored, entries, strict=True) if e["component"] == component]
        if not subset:
            continue
        result = scoring.score(subset)
        if all(s.excluded for s in subset):  # nothing of this part can be marked (yet)
            rows.append(
                {
                    "id": component,
                    "component": component,
                    "title": titles[component],
                    "scaled": None,
                    "sem": None,
                    "calibrated": False,
                }
            )
            continue
        parts.append((weight, result))
        rows.append(
            {
                "id": component,
                "component": component,
                "title": titles[component],
                "scaled": result.scaled,
                "sem": result.sem,
                "calibrated": result.calibrated,
            }
        )
    total_weight = sum(w for w, _ in parts) or 1.0
    scaled = sum(w * r.scaled for w, r in parts) / total_weight
    sem = (sum((w * r.sem) ** 2 for w, r in parts) ** 0.5) / total_weight
    overall = scoring.Result(
        round(scaled, 1),
        round(sem, 1),
        None,
        all(r.calibrated for _, r in parts) and bool(parts),
        {},
        sum(r.raw for _, r in parts),
        sum(r.max_raw for _, r in parts),
    )
    return rows, overall


def _hash_wrong(entry: dict[str, Any]) -> int:
    return zlib.crc32(f"{entry['item_id']}:{','.join(entry['choice'] or [])}".encode())


async def _integrity(
    session: Any,
    bundle: dict[str, Any],
    entries: list[dict[str, Any]],
    settings: Settings,
    evidence: EvidenceStore,
) -> tuple[IntegrityReport, list[dict[str, Any]]]:
    attempt = bundle["attempt"]
    attempt_id = attempt["id"]
    scope = attempt["assessment_id"] or attempt["test_id"] or "none"
    signals = [
        {"kind": s["kind"], "value": s["value"], "at": s["at"], "item_id": s.get("item_id")}
        for s in bundle["signals"]
    ]
    flags, reasons = signal_rules.evaluate(signals)
    matches: list[dict[str, Any]] = []
    for item in bundle["items"]:
        if item["type"] not in CODE_TYPES:
            continue
        response = item["response"] or {}
        language = response.get("language") or ""
        code = (response.get("codes") or {}).get(language) or response.get("code") or ""
        if not code.strip():
            continue
        fp = similarity.fingerprint(code, starter="")
        threshold = next(
            (
                e.get("similarity_threshold", DEFAULT_THRESHOLD)
                for e in entries
                if e["item_id"] == item["item_id"]
            ),
            DEFAULT_THRESHOLD,
        )
        existing = await session.get(Fingerprint, (attempt_id, item["item_id"]))
        if existing is None:
            session.add(
                Fingerprint(
                    attempt_id=attempt_id,
                    item_id=item["item_id"],
                    tenant_id=attempt["tenant_id"],
                    scope=scope,
                    language=language,
                    hashes=sorted(fp.hashes),
                    token_count=fp.token_count,
                )
            )
        else:
            existing.hashes, existing.token_count, existing.language = (
                sorted(fp.hashes),
                fp.token_count,
                language,
            )
        others = (
            await session.scalars(
                select(Fingerprint).where(
                    Fingerprint.scope == scope,
                    Fingerprint.item_id == item["item_id"],
                    Fingerprint.attempt_id != attempt_id,
                )
            )
        ).all()
        for other in others:
            other_fp = similarity.Fingerprint(
                frozenset(other.hashes), {h: [] for h in other.hashes}, {}, other.token_count
            )
            score = similarity.similarity(fp, other_fp)
            if score >= threshold:
                matches.append(
                    {
                        "item_id": item["item_id"],
                        "kind": "peer",
                        "similarity": round(score, 3),
                        "other_attempt_id": other.attempt_id,
                        "own_scope": True,
                        "lines_self": similarity._ranges(
                            {ln for h in fp.hashes & other_fp.hashes for ln in fp.lines.get(h, [])}
                        ),
                    }
                )
        for known in (
            await session.scalars(
                select(KnownSolution).where(
                    KnownSolution.item_id == item["item_id"], KnownSolution.language == language
                )
            )
        ).all():
            known_fp = similarity.Fingerprint(
                frozenset(known.hashes), {}, {}, max(len(known.hashes), similarity.MIN_TOKENS)
            )
            score = similarity.similarity(fp, known_fp)
            if score >= threshold:
                matches.append(
                    {
                        "item_id": item["item_id"],
                        "kind": "known_solution",
                        "similarity": round(score, 3),
                        "label": known.label,
                        "own_scope": False,
                    }
                )
    wrong = [
        e
        for e in entries
        if e["type"] in {"mcq_single", "mcq_multi"}
        and e["choice"]
        and e["correct"] < 1.0
        and not e["excluded"]
    ]
    if len(wrong) >= signal_rules.WRONG_ANSWER_MIN:
        mine = {_hash_wrong(e) for e in wrong}
        stored = await session.get(Fingerprint, (attempt_id, "__wrong__"))
        if stored is None:
            session.add(
                Fingerprint(
                    attempt_id=attempt_id,
                    item_id="__wrong__",
                    tenant_id=attempt["tenant_id"],
                    scope=scope,
                    language="",
                    hashes=sorted(mine),
                    token_count=len(mine),
                )
            )
        else:
            stored.hashes, stored.token_count = sorted(mine), len(mine)
        for other in (
            await session.scalars(
                select(Fingerprint).where(
                    Fingerprint.scope == scope,
                    Fingerprint.item_id == "__wrong__",
                    Fingerprint.attempt_id != attempt_id,
                )
            )
        ).all():
            shared = mine & set(other.hashes)
            if (
                len(shared) >= signal_rules.WRONG_ANSWER_MIN
                and len(shared) / len(mine) >= signal_rules.WRONG_ANSWER_SHARE
            ):
                matches.append(
                    {
                        "item_id": None,
                        "kind": "identical_wrong_answers",
                        "similarity": round(len(shared) / len(mine), 3),
                        "shared": len(shared),
                        "other_attempt_id": other.attempt_id,
                        "own_scope": True,
                    }
                )
    if matches:
        reasons.append("similarity")
    level = "needs_review" if reasons else "clear"
    report = await session.get(IntegrityReport, attempt_id)
    if report is None:
        report = IntegrityReport(attempt_id=attempt_id, tenant_id=attempt["tenant_id"])
        session.add(report)
    key = f"integrity/{attempt_id}.json"
    for flag in flags:
        flag["evidence_key"] = key
    report.assessment_id, report.test_id = attempt["assessment_id"], attempt["test_id"]
    report.signals, report.similarity_matches, report.reasons, report.level = (
        flags,
        matches,
        sorted(set(reasons)),
        level,
    )
    report.computed_at = datetime.now(UTC)
    if level == "needs_review":
        await evidence.put(
            key,
            {
                "attempt_id": attempt_id,
                "signals": signals,
                "flags": flags,
                "similarity_matches": matches,
                "summary": signal_rules.summary(signals),
                "computed_at": report.computed_at.isoformat(),
            },
        )
    return report, matches


def _decision(bundle: dict[str, Any]) -> str | None:
    decisions = bundle["integrity_decisions"]
    return decisions[-1]["decision"] if decisions else None


async def grade_attempt(
    sessionmaker: SessionMaker,
    api: Api,
    ai: EssayAi,
    evidence: EvidenceStore,
    settings: Settings,
    attempt_id: str,
) -> Graded | None:
    """Score (or re-score) one submitted attempt and queue the event when something changed."""
    bundle = await api.bundle(attempt_id)
    attempt = bundle["attempt"]
    if attempt["status"] not in {"submitted", "scored", "scored_provisional", "voided"} or attempt[
        "mode"
    ] not in {"employer", "badge_exam"}:
        return None
    entries, reasons = await _marks(bundle, api, ai, attempt_id)
    rows, overall = _sections(entries, bundle, attempt["mode"])
    test = bundle.get("test")
    passed, level = False, None
    if test is not None:
        # while an answer waits, the marked part alone says nothing about passing
        waiting = any(e.get("waiting") for e in entries)
        passed = not waiting and overall.scaled >= float(test["cut_score"])
        level = (
            (scoring.level_for(overall.scaled, test["levels"]) or test["level"]) if passed else None
        )
        if not passed:
            level = None
        # a clearly passing score in a multi-level table still names its level; a level needs the cut first
    async with system_session(sessionmaker) as session:
        report, _matches = await _integrity(session, bundle, entries, settings, evidence)
        decision = _decision(bundle)
        integrity_level = decision if decision else report.level
        if report.level == "needs_review" and decision is None:
            reasons.add("integrity")
        if (
            test is not None
            and attempt["mode"] == "badge_exam"
            and not waiting
            and scoring.near_cut(overall.scaled, float(test["cut_score"]))
            and not bundle.get("near_cut_confirmed")
            and decision is None
        ):
            reasons.add("near_cut")
        pending = sorted(reasons)
        status = "provisional" if pending else "final"
        current = await session.get(Score, attempt_id)
        wire_integrity = "cleared" if integrity_level == "voided" else integrity_level
        values: dict[str, Any] = {
            "tenant_id": attempt["tenant_id"],
            "mode": attempt["mode"],
            "assessment_id": attempt["assessment_id"],
            "test_id": attempt["test_id"],
            "test_version": attempt["test_version"],
            "external_ref": attempt["external_ref"],
            "status": status,
            "scaled": overall.scaled,
            "sem": overall.sem,
            "theta": overall.theta,
            "calibrated": overall.calibrated,
            "level": level,
            "passed": passed,
            "sections": rows,
            "items": entries,
            "graded_by": "human"
            if any(g["source"] in {"human", "second", "third"} for g in bundle["essay_grades"])
            else ("ai_suggested" if any(e.get("ai_suggestion") for e in entries) else "auto"),
            "human_confirmed": bool(
                bundle["essay_grades"] or decision or bundle.get("near_cut_confirmed")
            ),
            "human_review_pending": bool(pending),
            "pending_reasons": pending,
            "integrity_level": wire_integrity,
            "model_version": MODEL_VERSION,
            "excluded_items": sorted(e["item_id"] for e in entries if e["excluded"]),
            "completed_at": _when(attempt["submitted_at"]),
        }
        fingerprint = {
            k: values[k]
            for k in (
                "status",
                "scaled",
                "level",
                "passed",
                "human_review_pending",
                "integrity_level",
                "excluded_items",
                "graded_by",
            )
        }
        changed = True
        if current is None:
            revision = 1
            current = Score(
                attempt_id=attempt_id, revision=1, scored_at=datetime.now(UTC), **values
            )
            session.add(current)
        else:
            before = {k: getattr(current, k) for k in fingerprint}
            changed = before != fingerprint
            if changed:
                session.add(
                    ScoreRevision(
                        attempt_id=attempt_id,
                        revision=current.revision,
                        tenant_id=current.tenant_id,
                        snapshot={
                            "scaled": current.scaled,
                            "level": current.level,
                            "status": current.status,
                            "integrity_level": current.integrity_level,
                            "passed": current.passed,
                            "pending": current.pending_reasons,
                        },
                        reason="regrade",
                    )
                )
                revision = current.revision + 1
            else:
                revision = current.revision
            for key, value in values.items():
                setattr(current, key, value)
            current.revision, current.scored_at = revision, datetime.now(UTC)
        emitted = False
        if changed:
            base = str(settings.public_url).rstrip("/")
            emit(
                session,
                source=base,
                type="tavan.attempt.scored",
                subject=attempt_id,
                tenant_id=attempt["tenant_id"] if attempt["mode"] == "employer" else None,
                data={
                    "attempt_id": attempt_id,
                    "mode": attempt["mode"],
                    "tenant_id": attempt["tenant_id"] if attempt["mode"] == "employer" else None,
                    "external_ref": attempt["external_ref"],
                    "integrity_level": wire_integrity,
                    "human_review_pending": bool(pending),
                    "revision": revision,
                    "report_url": f"{base}/org/attempts/{attempt_id}"
                    if attempt["mode"] == "employer"
                    else f"{base}/me/attempts/{attempt_id}",
                },
            )
            emitted = True
        await session.flush()
    log.info(
        "attempt_graded",
        attempt_id=attempt_id,
        scaled=overall.scaled,
        status=status,
        pending=pending,
        changed=changed,
    )
    return Graded(current, changed, emitted)
