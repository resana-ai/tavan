"""Registration with the shared Resana Core (ecosystem mode).

On the shared Core a product announces itself once at startup: the scopes its apps ask for, the
plans and limits its entitlement checks read, the authority class of every MCP tool (Core's agent
policy and approvals use them) and, when it serves Core's product gateway, where to find it. Core
only issues tokens for registered scopes, so a product that never registered cannot sign anyone in.

Registration runs in the background, is idempotent and retries until Core answers; a failure is
logged and never stops the API. Standalone runs (``TAVAN_PLATFORM_MODE=fake``) never register.
"""

from typing import Any

import anyio
import httpx
import structlog

from tavan_api.mcp.tools import CATALOG, OUTSIDE_SCOPES
from tavan_api.settings import Settings

log = structlog.get_logger()

PRODUCT = "tavan"

RESOURCES: dict[str, tuple[str, str]] = {
    "attempts": ("your own test attempts", "آزمون‌های خودت"),
    "badges": ("your badges", "نشان‌های خودت"),
    "assessments": ("the organisation's assessments", "آزمون‌های سازمان"),
    "invitations": ("assessment invitations", "دعوت‌های آزمون"),
    "results": ("candidate results and reports", "نتایج و گزارش متقاضی‌ها"),
    "items": ("the organisation's question bank", "بانک سؤال سازمان"),
    "reviews": (
        "essay grades, integrity decisions and appeals",
        "نمره‌ی تشریحی، تصمیم سلامت آزمون و اعتراض",
    ),
    "org": ("Tavan settings, API keys and webhooks", "تنظیمات، کلید API و وب‌هوک توان"),
    "sandbox": ("running code snippets in the sandbox", "اجرای کد"),
}
READ_ONLY = {"results"}
WRITE_ONLY = {"attempts", "invitations", "items", "reviews", "sandbox"}
BOTH = {"badges", "assessments"}
SCOPES = [
    f"{PRODUCT}.{r}:{a}"
    for r in RESOURCES
    for a in ("read", "write")
    if not (a == "write" and r in READ_ONLY) and not (a == "read" and r in WRITE_ONLY)
] + ["tavan.org:admin", "tavan.ops"]
SCOPES = [name for name in SCOPES if name not in {"tavan.org:read", "tavan.org:write"}]
STAFF_ONLY = {"tavan.ops"}
ROLES = ["tavan_admin", "tavan_author", "tavan_reviewer"]
EVENTS = [
    "tavan.invitation.status_changed",
    "tavan.attempt.completed",
    "tavan.attempt.scored",
]
EVENT_TOPICS = ["tavan.attempt", "tavan.invitation", "tavan.badge"]
LIMITS: dict[str, dict[str, Any]] = {
    "employer_attempts": {
        "en": "Employer attempts per month",
        "fa": "آزمون متقاضی‌ها در ماه",
        "kind": "count",
        "unit": "attempt",
    },
    "active_assessments": {"en": "Active assessments", "fa": "آزمون فعال", "kind": "count"},
    "members": {"en": "Members", "fa": "عضو سازمان", "kind": "count"},
    "org_items": {"en": "Own questions", "fa": "سؤال اختصاصی", "kind": "count"},
    "ai_drafts": {
        "en": "AI question drafts per month",
        "fa": "پیش‌نویس سؤال با هوش مصنوعی در ماه",
        "kind": "count",
    },
    "bulk_rows": {"en": "Rows per bulk invitation", "fa": "ردیف در هر دعوت گروهی", "kind": "count"},
    "retention_months": {
        "en": "Result retention (months)",
        "fa": "نگه‌داری نتایج (ماه)",
        "kind": "count",
    },
    "sandbox_minutes": {
        "en": "Sandbox minutes",
        "fa": "دقیقه‌ی اجرای کد",
        "kind": "count",
        "unit": "sandbox_minute",
    },
    "api": {"en": "API keys", "fa": "کلید API", "kind": "flag"},
    "webhooks": {"en": "Webhooks", "fa": "وب‌هوک", "kind": "flag"},
    "sso": {"en": "Single sign-on", "fa": "SSO", "kind": "flag"},
}
PLANS: list[dict[str, Any]] = [
    {
        "id": "tavan-free",
        "name_en": "Free",
        "name_fa": "رایگان",
        "default": True,
        "price_month_irr": 0,
        "limits": {
            "employer_attempts": 15,
            "active_assessments": 1,
            "members": 2,
            "org_items": 20,
            "ai_drafts": 20,
            "bulk_rows": 50,
            "retention_months": 6,
            "api": 0,
            "webhooks": 0,
            "sso": 0,
        },
    },
    {
        "id": "tavan-team",
        "name_en": "Team",
        "name_fa": "تیمی",
        "price_month_irr": 29_000_000,
        "limits": {
            "employer_attempts": 150,
            "active_assessments": 25,
            "members": 10,
            "org_items": 2000,
            "ai_drafts": 500,
            "bulk_rows": 1000,
            "retention_months": 12,
            "api": 1,
            "webhooks": 1,
            "sso": 0,
        },
    },
    {
        "id": "tavan-enterprise",
        "name_en": "Enterprise",
        "name_fa": "سازمانی",
        "price_month_irr": 0,
        "public": False,
        "limits": {
            "employer_attempts": None,
            "active_assessments": None,
            "members": None,
            "org_items": None,
            "ai_drafts": None,
            "bulk_rows": 5000,
            "retention_months": 24,
            "api": 1,
            "webhooks": 1,
            "sso": 1,
        },
    },
]


def _scope(name: str) -> dict[str, Any]:
    if ":" not in name:  # tavan.ops: Tavan's own staff
        return {
            "name": name,
            "description_en": "Tavan staff operations: library, calibration, accommodations",
            "description_fa": "عملیات کارشناسان توان: آزمون‌های آماده، سختی سؤال‌ها، زمان اضافه",
            "staff_only": True,
        }
    resource, access = name.split(".", 1)[1].split(":")
    en, fa = RESOURCES[resource]
    verb_en, verb_fa = {
        "read": ("See", "دیدن"),
        "write": ("Manage", "مدیریت"),
        "admin": ("Administer", "مدیریت کامل"),
    }[access]
    return {
        "name": name,
        "description_en": f"{verb_en} {en}",
        "description_fa": f"{verb_fa} {fa}",
        "staff_only": name in STAFF_ONLY,
    }


def manifest(settings: Settings) -> dict[str, Any]:
    data: dict[str, Any] = {
        "name_en": "Tavan",
        "name_fa": "توان",
        "app_url": str(settings.public_url).rstrip("/"),
        "roles": ROLES,
        "scopes": [_scope(name) for name in SCOPES],
        "agent_scopes": sorted(OUTSIDE_SCOPES),
        "webhook_events": EVENTS,
        "event_topics": EVENT_TOPICS,
        "limits": LIMITS,
        "plans": PLANS,
        "actions": {name: authority.value for name, (authority, _) in CATALOG.items()},
        "dsr": True,
    }
    if settings.gateway_base_url:
        data["gateway"] = {"base_url": str(settings.gateway_base_url).rstrip("/")}
    return data


async def register(settings: Settings, http: httpx.AsyncClient | None = None) -> dict[str, Any]:
    if settings.platform_token_url is None:
        raise RuntimeError("TAVAN_PLATFORM_TOKEN_URL is required to register with Core")
    async with http or httpx.AsyncClient(timeout=settings.platform_timeout_seconds) as client:
        token = await client.post(
            str(settings.platform_token_url),
            data={"grant_type": "client_credentials", "scope": "platform"},
            auth=(settings.platform_client_id, settings.platform_client_secret.get_secret_value()),
        )
        token.raise_for_status()
        response = await client.put(
            f"{str(settings.platform_api_url).rstrip('/')}/products/{PRODUCT}",
            json=manifest(settings),
            headers={"Authorization": f"Bearer {token.json()['access_token']}"},
        )
        response.raise_for_status()
        body: dict[str, Any] = response.json()
        return body


async def register_until_done(
    settings: Settings, *, attempts: int = 40, delay: float = 2.0
) -> bool:
    for attempt in range(attempts):
        try:
            result = await register(settings)
        except (httpx.HTTPError, RuntimeError, KeyError) as exc:
            log.warning("core_registration_retry", attempt=attempt + 1, error=repr(exc)[:300])
            await anyio.sleep(min(delay * 2**attempt, 30.0))
            continue
        log.info("core_registered", product=PRODUCT, scopes=len(result.get("scopes", [])))
        return True
    log.error("core_registration_gave_up", product=PRODUCT)
    return False
