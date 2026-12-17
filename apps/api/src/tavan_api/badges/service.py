"""Issuing, revoking, verifying and presenting badges."""

import io
import secrets
import struct
import zlib
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import quote, urlencode

import jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tavan_api import clock
from tavan_api.badges import credential as vc
from tavan_api.badges import status_list as bitstring
from tavan_api.badges.keys import issuer_key
from tavan_api.domain.display import slot_display
from tavan_api.errors import Problem
from tavan_api.events.outbox import audit, emit
from tavan_api.ids import new_id
from tavan_api.models.attempts import Attempt
from tavan_api.models.badges import STATUS_LIST_SIZE, Badge, StatusList
from tavan_api.models.content import Achievement, Test, TestVersion
from tavan_api.models.review import BadgeIssueBlock
from tavan_api.platform import Platform
from tavan_api.platform.models import Notification, Recipient
from tavan_api.problems import not_found
from tavan_api.services.common import LIBRARY, find_across_tenants, system_scope
from tavan_api.services.cut import cut_basis
from tavan_api.settings import get_settings
from tavan_common.graderdb import Score

NOT_OFFICIAL_FA = "نشان توان گواهی‌نامه‌ی دولتی (مثل گواهی سازمان آموزش فنی و حرفه‌ای) نیست و هم‌ترازی با CEFR یا مدرک رسمی ندارد."
NOT_OFFICIAL_EN = (
    "A Tavan badge is not a government certificate and makes no CEFR or official equivalence claim."
)


def urls() -> tuple[str, str]:
    """(web base for ``/b/…``, API base)."""
    settings = get_settings()
    base = str(settings.public_url).rstrip("/")
    return base, base + settings.root_path.rstrip("/") if settings.root_path else f"{base}/api"


# --- status lists ------------------------------------------------------------------------------------


async def current_list(session: AsyncSession) -> StatusList:
    """The list new badges are allocated from (a fresh one when the current is more than half used)."""
    async with system_scope(session):
        rows = (
            await session.scalars(
                select(StatusList)
                .where(StatusList.purpose == "revocation")
                .order_by(StatusList.created_at.desc())
                .with_for_update()
            )
        ).all()
        if rows and rows[0].next_index < STATUS_LIST_SIZE // 2:
            return rows[0]
        row = StatusList(
            id=new_id("sl"),
            tenant_id=LIBRARY,
            purpose="revocation",
            bits=bitstring.new_bits(),
            next_index=0,
        )
        session.add(row)
        await session.flush()
        await publish_list(session, row)
        return row


async def publish_list(session: AsyncSession, row: StatusList) -> None:
    """Rebuild and sign the BitstringStatusListCredential (after a revocation and every 5 minutes)."""
    key = issuer_key()
    _base, api = urls()
    now = clock.now()
    document = {
        "@context": [vc.VC_CONTEXT],
        "id": f"{api}/v1/status-lists/{row.id}",
        "type": ["VerifiableCredential", "BitstringStatusListCredential"],
        "issuer": key.did,
        "validFrom": vc.iso(now),
        "validUntil": vc.iso(now + timedelta(days=1)),
        "credentialSubject": {
            "id": f"{api}/v1/status-lists/{row.id}#list",
            "type": "BitstringStatusList",
            "statusPurpose": "revocation",
            "encodedList": bitstring.encode(row.bits),
        },
    }
    row.credential_jws = vc.sign(key, document)
    row.revision += 1
    row.published_at = now


async def status_list_document(
    session: AsyncSession, list_id: str
) -> tuple[dict[str, Any], str, int]:
    """(JSON-LD with a JwtProof2020, compact JWS, revision)."""
    async with system_scope(session):
        row = await session.get(StatusList, list_id)
        if row is None:
            raise not_found("status list")
        jws = row.credential_jws
        if (
            jws is None
            or row.published_at is None
            or clock.now() - row.published_at
            > timedelta(seconds=get_settings().badge_status_ttl_seconds)
        ):
            await publish_list(session, row)
            jws = row.credential_jws
    assert jws is not None  # noqa: S101
    claims = jwt.decode(jws, options={"verify_signature": False})
    return vc.with_proof(claims["vc"], jws), jws, row.revision


# --- issuing -----------------------------------------------------------------------------------------


def level_for_score(scaled: float, levels: list[dict[str, Any]]) -> str | None:
    from tavan_common import scoring

    return scoring.level_for(scaled, levels)


async def can_issue(session: AsyncSession, attempt: Attempt, score: Score) -> tuple[bool, str]:
    """The three conditions of the spec: at or above the cut score, integrity clear (or cleared after
    review) and no open appeal; a provisional result never issues anything."""
    if attempt.mode != "badge_exam":
        return False, "not a badge exam"
    if score.status != "final" or score.human_review_pending:
        return False, "result is provisional"
    if not score.passed or not score.level:
        return False, "below the cut score"
    if score.integrity_level not in {"clear", "cleared"}:
        return False, f"integrity is {score.integrity_level}"
    from tavan_api.models.review import Appeal

    open_appeal = (
        await session.scalars(
            select(Appeal.id).where(Appeal.attempt_id == attempt.id, Appeal.status == "open")
        )
    ).first()
    if open_appeal is not None:
        return False, "an appeal is open"
    block = await session.get(BadgeIssueBlock, attempt.id)
    if block is not None:
        return False, block.reason
    return True, "ok"


async def issue(
    session: AsyncSession,
    platform: Platform,
    attempt: Attempt,
    score: Score,
    *,
    renews: str | None = None,
) -> Badge | None:
    """Issue the badge of a passed badge exam (idempotent per attempt)."""
    existing = (await session.scalars(select(Badge).where(Badge.attempt_id == attempt.id))).first()
    if existing is not None:
        return existing
    ok, _reason = await can_issue(session, attempt, score)
    if not ok or attempt.user_id is None or attempt.test_id is None or score.level is None:
        return None
    test = await session.get(Test, attempt.test_id)
    achievement = (
        await session.get(Achievement, test.achievement_id)
        if test and test.achievement_id
        else None
    )
    if test is None or achievement is None:
        return None
    key = issuer_key()
    base, api = urls()
    settings = get_settings()
    now = clock.now()
    validity = test.validity_months or settings.badge_validity_months
    expires = now + timedelta(days=round(validity * 30.4375))
    status_list = await current_list(session)
    async with system_scope(session):
        index = await _free_index(session, status_list)
    badge_id = new_id("bdg")
    user = await platform.get_user(attempt.user_id)
    salt = secrets.token_hex(8)
    async with system_scope(session):
        basis = cut_basis(await session.get(TestVersion, (test.id, attempt.test_version or 1)))
    document = vc.build(
        key=key,
        base_url=base,
        api_url=api,
        badge_id=badge_id,
        achievement={
            "id": achievement.id,
            "name_en": achievement.name_en,
            "name_fa": achievement.name_fa,
            "criteria_md": f"{achievement.criteria_md} {basis['cut_note_en']}",
            "alignment": achievement.alignment,
        },
        level=score.level,
        test_version=attempt.test_version or 1,
        issued_at=now,
        expires_at=expires,
        status_list_id=status_list.id,
        status_index=index,
        holder_email=user.email,
        salt=salt,
        renews=renews,
    )
    jws = vc.sign(key, document)
    default = None
    from tavan_api.models.attempts import UserSettings

    prefs = await session.get(UserSettings, attempt.user_id)
    default = prefs.badge_default_visibility if prefs else "link"
    badge = Badge(
        id=badge_id,
        tenant_id=f"personal:{attempt.user_id}",
        user_id=attempt.user_id,
        achievement_id=achievement.id,
        attempt_id=attempt.id,
        test_id=test.id,
        test_version=attempt.test_version or 1,
        level=score.level,
        issued_at=now,
        expires_at=expires,
        status="active",
        status_list_id=status_list.id,
        status_list_index=index,
        credential_jws=jws,
        credential=document,
        visibility=default,
        renews_badge_id=renews,
        name_hint=user.name,
    )
    session.add(badge)
    await session.flush()
    emit(
        session,
        type="tavan.badge.issued",
        subject=badge.user_id,
        tenant_id=None,
        data={
            "badge_id": badge.id,
            "user_id": badge.user_id,
            "achievement_id": badge.achievement_id,
            "level": badge.level,
            "visibility": badge.visibility,
            "verify_url": f"{base}/b/{badge.id}",
        },
    )
    audit(
        session,
        tenant_id=None,
        actor="tavan",
        action="badge.issued",
        target=badge.id,
        details={"achievement": achievement.id, "level": badge.level, "attempt": attempt.id},
    )
    await platform.notify(
        Notification(
            recipient=Recipient(user_id=badge.user_id),
            template="tavan.badge_issued",
            data={
                "verify_url": f"{base}/b/{badge.id}",
                "name": achievement.name_fa,
                "level": badge.level,
            },
            channels=["in_app", "email"],
            idempotency_key=f"bdg:{badge.id}",
        )
    )
    return badge


async def _free_index(session: AsyncSession, row: StatusList) -> int:
    """A random free index: sequential allocation would tell a verifier who was issued next to whom."""
    taken = set(
        (
            await session.scalars(
                select(Badge.status_list_index).where(Badge.status_list_id == row.id)
            )
        ).all()
    )
    for _ in range(50):
        candidate = secrets.randbelow(STATUS_LIST_SIZE)
        if candidate not in taken:
            row.next_index += 1
            return candidate
    raise Problem(503, "upstream-unavailable", "The status list is full")


# --- revoking ----------------------------------------------------------------------------------------


async def revoke(
    session: AsyncSession, platform: Platform, badge: Badge, *, reason: str, actor: str
) -> Badge:
    """Set the bit, re-sign the list at once, record why, tell the holder and the products."""
    if badge.status == "revoked":
        return badge
    if reason not in {"integrity", "key_error", "holder_request", "account_deleted"}:
        raise Problem(422, "validation-error", "Unknown revocation reason")
    now = clock.now()
    async with system_scope(session):
        row = await session.get(StatusList, badge.status_list_id, with_for_update=True)
        assert row is not None  # noqa: S101
        row.bits = bitstring.set_bit(row.bits, badge.status_list_index)
        await publish_list(session, row)
    badge.status, badge.revoked_at, badge.revocation_reason, badge.revoked_by = (
        "revoked",
        now,
        reason,
        actor,
    )
    if reason in {"holder_request", "account_deleted"}:  # nothing but the status bit remains
        badge.credential_jws, badge.credential, badge.name_hint = None, None, None
    emit(
        session,
        type="tavan.badge.revoked",
        subject=badge.user_id,
        tenant_id=None,
        data={
            "badge_id": badge.id,
            "user_id": badge.user_id,
            "reason_code": reason,
            "revoked_at": now,
        },
    )
    audit(
        session,
        tenant_id=None,
        actor=actor,
        action="badge.revoked",
        target=badge.id,
        details={"reason": reason},
    )
    if reason in {"integrity", "key_error"}:
        base, _ = urls()
        await platform.notify(
            Notification(
                recipient=Recipient(user_id=badge.user_id),
                template="tavan.badge_revoked",
                data={"reason": reason, "appeal_url": f"{base}/me/badges"},
                channels=["email", "in_app"],
                idempotency_key=f"rev:{badge.id}",
            )
        )
    return badge


async def expire_due(session: AsyncSession) -> int:
    """Daily: ``expires_at`` passed → status ``expired`` (the expiry is inside the credential; the
    status list bit does not change)."""
    rows = (
        await session.scalars(
            select(Badge).where(Badge.status == "active", Badge.expires_at <= clock.now())
        )
    ).all()
    for badge in rows:
        badge.status = "expired"
    return len(rows)


async def remind_renewals(session: AsyncSession, platform: Platform) -> int:
    """60 and 30 days before expiry: a reminder with the renewal discount (email + push)."""
    sent = 0
    now = clock.now()
    base, _ = urls()
    for badge in (
        await session.scalars(
            select(Badge).where(
                Badge.status == "active",
                Badge.expires_at > now,
                Badge.expires_at <= now + timedelta(days=60),
            )
        )
    ).all():
        days = (badge.expires_at - now).days
        due = 2 if days <= 30 else 1
        if badge.reminders_sent >= due:
            continue
        await platform.notify(
            Notification(
                recipient=Recipient(user_id=badge.user_id),
                template="tavan.badge_expiring",
                data={"days": days, "renew_url": f"{base}/me/badges", "discount": "30%"},
                channels=["email", "push"],
                idempotency_key=f"exp:{badge.id}:{due}",
            )
        )
        badge.reminders_sent = due
        sent += 1
    return sent


async def republish_lists(session: AsyncSession) -> int:
    async with system_scope(session):
        rows = (await session.scalars(select(StatusList))).all()
        for row in rows:
            await publish_list(session, row)
        return len(rows)


# --- verification --------------------------------------------------------------------------------------


def _status_of(badge: Badge, now: datetime) -> str:
    if badge.status == "revoked":
        return "revoked"
    if badge.expires_at <= now or badge.status == "expired":
        return "expired"
    return "active"


async def verify(
    session: AsyncSession, *, badge_id: str | None = None, jws: str | None = None
) -> dict[str, Any]:
    """The machine check: signature, Status List bit, expiry. Works from a badge id or from the
    compact JWS the holder presented (which is checked against our own record too)."""
    key = issuer_key()
    now = clock.now()
    checks = {"signature": "skipped", "status_list": "skipped", "expiry": "skipped"}
    claims: dict[str, Any] | None = None
    if jws is not None:
        try:
            claims = vc.decode(jws, key)
            checks["signature"] = "ok"
        except jwt.PyJWTError:
            return {
                "valid": False,
                "status": "invalid",
                "issuer": None,
                "checks": {**checks, "signature": "failed"},
            }
        credential = claims["vc"]
        badge_id = credential["id"].rsplit("/", 1)[-1]
    badge = await get_badge_public(session, badge_id or "")
    if badge is None:
        return {"valid": False, "status": "unknown", "issuer": None, "checks": checks}
    if jws is None:
        checks["signature"] = "ok" if badge.credential_jws else "removed"
        if badge.credential_jws:
            try:
                claims = vc.decode(badge.credential_jws, key)
            except jwt.PyJWTError:
                checks["signature"] = "failed"
    async with system_scope(session):
        row = await session.get(StatusList, badge.status_list_id)
        revoked = bool(row and bitstring.get_bit(row.bits, badge.status_list_index))
    checks["status_list"] = "revoked" if revoked else "not_revoked"
    expired = badge.expires_at <= now
    checks["expiry"] = "expired" if expired else "ok"
    status = (
        "revoked" if revoked or badge.status == "revoked" else "expired" if expired else "active"
    )
    achievement = await session.get(Achievement, badge.achievement_id)
    valid = status == "active" and checks["signature"] == "ok"
    return {
        "valid": valid,
        "status": status,
        "issuer": key.did,
        "achievement": {
            "name_fa": achievement.name_fa if achievement else None,
            "name_en": achievement.name_en if achievement else None,
            "level": badge.level,
            "test_version": badge.test_version,
        },
        "issued_at": badge.issued_at,
        "expires_at": badge.expires_at,
        "checks": checks,
    }


async def get_badge_public(session: AsyncSession, badge_id: str) -> Badge | None:
    """Any badge by id (public verification), whichever holder it belongs to."""
    return await find_across_tenants(session, select(Badge).where(Badge.id == badge_id))


async def page(session: AsyncSession, badge_id: str) -> dict[str, Any]:
    """The data of the public verification page (``/b/<id>``): no answers, no exact score."""
    badge = await get_badge_public(session, badge_id)
    if badge is None or (
        badge.status == "revoked"
        and badge.revocation_reason in {"holder_request", "account_deleted"}
    ):
        raise Problem(404, "not-found", "Not found")
    if badge.visibility == "private":
        raise Problem(404, "not-found", "Not found")
    now = clock.now()
    verified = await verify(session, badge_id=badge.id)
    achievement = await session.get(Achievement, badge.achievement_id)
    async with system_scope(session):
        basis = cut_basis(await session.get(TestVersion, (badge.test_id, badge.test_version)))
    key = issuer_key()
    base, api = urls()
    level_en, level_fa = vc.LEVELS.get(badge.level, (badge.level, badge.level))
    holder = None
    if badge.visibility == "public" and badge.name_hint:
        first, *rest = badge.name_hint.split()
        holder = f"{first} {rest[-1][0]}." if rest else first
    return {
        "id": badge.id,
        "status": verified["status"],
        "valid": verified["valid"],
        "checks": verified["checks"],
        "holder": holder,
        "achievement": {
            "name_fa": achievement.name_fa if achievement else "",
            "name_en": achievement.name_en if achievement else "",
            "criteria_md": achievement.criteria_md if achievement else "",
            "alignment": achievement.alignment if achievement else [],
        },
        "level": badge.level,
        "level_fa": level_fa,
        "level_en": level_en,
        "test_version": badge.test_version,
        "issuer": {"id": key.did, "name": "Tavan (Resana AI)", "url": base},
        "issued_at": badge.issued_at,
        "expires_at": badge.expires_at,
        "issued_display": slot_display(badge.issued_at, with_year=True),
        "expires_display": slot_display(badge.expires_at, with_year=True),
        "revoked_at": badge.revoked_at if verified["status"] == "revoked" else None,
        "credential_url": f"{api}/v1/badges/{badge.id}",
        "verify_url": f"{base}/b/{badge.id}",
        **basis,
        "not_official_fa": NOT_OFFICIAL_FA,
        "not_official_en": NOT_OFFICIAL_EN,
        "checked_at": now,
    }


async def presented_credential(session: AsyncSession, badge_id: str) -> tuple[dict[str, Any], str]:
    badge = await get_badge_public(session, badge_id)
    if badge is None or badge.credential_jws is None or badge.visibility == "private":
        raise Problem(404, "not-found", "Not found")
    return vc.with_proof(badge.credential or {}, badge.credential_jws), badge.credential_jws


# --- the holder's side ----------------------------------------------------------------------------------


def holder_view(badge: Badge, achievement: Achievement | None) -> dict[str, Any]:
    base, api = urls()
    return {
        "id": badge.id,
        "name_fa": achievement.name_fa if achievement else "",
        "name_en": achievement.name_en if achievement else "",
        "level": badge.level,
        "issued_at": badge.issued_at,
        "expires_at": badge.expires_at,
        "status": _status_of(badge, clock.now()),
        "visibility": badge.visibility,
        "verify_url": f"{base}/b/{badge.id}",
        "display_order": badge.display_order,
        "revocation_reason": badge.revocation_reason,
        "test_id": badge.test_id,
        "renews_badge_id": badge.renews_badge_id,
        "credential_url": f"{api}/v1/badges/{badge.id}",
    }


def linkedin_url(badge: Badge, achievement: Achievement | None) -> str:
    base, _ = urls()
    params = {
        "startTask": "CERTIFICATION_NAME",
        "name": f"{achievement.name_en if achievement else 'Tavan badge'} ({badge.level})",
        "organizationName": "Tavan by Resana AI",
        "issueYear": badge.issued_at.year,
        "issueMonth": badge.issued_at.month,
        "expirationYear": badge.expires_at.year,
        "expirationMonth": badge.expires_at.month,
        "certUrl": f"{base}/b/{badge.id}",
        "certId": badge.id,
    }
    return "https://www.linkedin.com/profile/add?" + urlencode(params, quote_via=quote)


def qr_svg(url: str) -> bytes:
    import segno

    buffer = io.BytesIO()
    segno.make(url, error="m").save(
        buffer, kind="svg", scale=6, border=2, dark="#0B1B2B", xmldecl=False
    )
    return buffer.getvalue()


def _png_chunk(kind: bytes, data: bytes) -> bytes:
    return (
        struct.pack(">I", len(data))
        + kind
        + data
        + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    )


def bake_png(png: bytes, credential_jws: str) -> bytes:
    """Open Badges baking: an iTXt chunk named ``openbadgecredential`` holding the credential."""
    signature, rest = png[:8], png[8:]
    out, position = [signature], 0
    inserted = False
    while position < len(rest):
        length = struct.unpack(">I", rest[position : position + 4])[0]
        kind = rest[position + 4 : position + 8]
        chunk = rest[position : position + 12 + length]
        if kind == b"IEND" and not inserted:
            payload = b"openbadgecredential\x00\x00\x00\x00\x00" + credential_jws.encode()
            out.append(_png_chunk(b"iTXt", payload))
            inserted = True
        out.append(chunk)
        position += 12 + length
    return b"".join(out)


def read_baked(png: bytes) -> str | None:
    """The inverse (used by tests and by anyone verifying a downloaded image)."""
    position = 8
    while position < len(png):
        length = struct.unpack(">I", png[position : position + 4])[0]
        kind = png[position + 4 : position + 8]
        data = png[position + 8 : position + 8 + length]
        if kind == b"iTXt" and data.startswith(b"openbadgecredential\x00"):
            return data[len(b"openbadgecredential\x00\x00\x00\x00\x00") - 0 :].decode()
        position += 12 + length
    return None


def badge_image(name_en: str, level: str, issued: datetime, *, size: int = 512) -> bytes:
    """A simple, honest badge picture (the credential, not the picture, is what is verified)."""
    from PIL import Image, ImageDraw, ImageFont

    img = Image.new("RGB", (size, size), "#0B1B2B")
    draw = ImageDraw.Draw(img)
    draw.ellipse([24, 24, size - 24, size - 24], outline="#FF9A4D", width=14)
    draw.ellipse([56, 56, size - 56, size - 56], outline="#38BDF8", width=6)
    title: Any
    small: Any
    try:
        title = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 34)
        small = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 24)
    except OSError:
        title = small = ImageFont.load_default()
    draw.text((size / 2, size / 2 - 70), "TAVAN", fill="#FF9A4D", font=title, anchor="mm")
    words, lines, current = name_en.split(), [], ""
    for word in words:
        if len(current) + len(word) > 20:
            lines.append(current)
            current = word
        else:
            current = f"{current} {word}".strip()
    lines.append(current)
    for i, line in enumerate(lines[:3]):
        draw.text((size / 2, size / 2 - 10 + i * 34), line, fill="#FFFFFF", font=title, anchor="mm")
    draw.text(
        (size / 2, size / 2 + 130),
        f"{level.upper()} · {issued:%Y-%m}",
        fill="#38BDF8",
        font=small,
        anchor="mm",
    )
    out = io.BytesIO()
    img.save(out, format="PNG")
    return out.getvalue()


async def delete_by_holder(
    session: AsyncSession, platform: Platform, badge: Badge, actor: str
) -> Badge:
    """The holder removes the badge: revoked with ``holder_request``, the verification page vanishes."""
    return await revoke(session, platform, badge, reason="holder_request", actor=actor)


_ = UTC
