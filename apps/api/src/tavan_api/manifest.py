"""Tavan's manifest for Resana Core v2: ``deploy/resana/product.yaml`` is generated from here.

A product's own repository is authoritative for its manifest (Core's copies are for development).
Core reads it at start-up and derives the OIDC clients, scopes, event routing, MCP gateway entry, tool
classes, plans, quotas and notification copy from it. The scopes, tool classes, plans and limits are the
ones ``core_registration`` already holds, so the two cannot drift; ``tests/unit/test_manifest.py`` checks
the committed YAML against this module and the Core scopes against Core's own route table.

    uv run python -m tavan_api.manifest > deploy/resana/product.yaml
"""

from typing import Any

import yaml

from tavan_api.core_registration import EVENTS, LIMITS, PLANS, ROLES, SCOPES, STAFF_ONLY, _scope
from tavan_api.mcp.actions import OURS
from tavan_api.mcp.tools import AGENT_SCOPES, CATALOG

WEB = "${TAVAN_WEB_URL:-http://localhost:3700}"
PLAYER = "${TAVAN_PLAYER_URL:-http://localhost:3710}"
API = "${TAVAN_API_URL:-http://localhost:8700}"

HEADER = """\
# Tavan in the Resana registry (Resana Core v2): Core loads this file from CORE_PRODUCT_MANIFESTS and derives the
# OIDC clients, scopes, event routing, MCP gateway entry, tool classes, plans and quotas from it.
# ${VAR:-default} is filled from Core's environment. GENERATED: `uv run python -m tavan_api.manifest` (apps/api/src/tavan_api/manifest.py).
"""

# What each client calls in the Platform API, nothing more (tests/unit/test_core_scopes.py holds both to Core's route table).
API_CORE_SCOPES = [
    "core.authz:read",
    "core.people:read",
    "core.orgs:read",
    "core.otp:write",
    "core.grants:write",
    "core.dsr:write",
    "core.billing:write",
    "core.notifications:write",
    "core.messages:write",
    "core.files:write",
    "core.approvals:write",
    "core.audit:write",
    "core.ai:use",
    "core.ai:write",
    "core.talent:read",
    "core.webhooks:write",
]
WEB_CORE_SCOPES = [
    "core.me:read",
    "core.orgs:read",
    "core.notifications:read",
    # the assistant and the text help act as the signed-in person
    "core.ai:use",
    "core.agents:write",
    "core.approvals:write",
]

NOTIFICATIONS: dict[str, tuple[tuple[str, str], str]] = {
    "badge_issued": (("نشان توان شما صادر شد", "Your Tavan badge was issued"), "/me/badges"),
    "badge_expiring": (
        ("نشان توان شما رو به انقضاست", "Your Tavan badge is about to expire"),
        "/me/badges",
    ),
    "badge_revoked": (("نشان توان شما باطل شد", "Your Tavan badge was revoked"), "/me/badges"),
    "integrity_decision": (
        ("تصمیم درباره‌ی بررسی سلامت آزمون", "A decision on your exam integrity check"),
        "/me/attempts/{{ attempt_id }}",
    ),
    "appeal_decision": (
        ("نتیجه‌ی اعتراض شما", "The outcome of your appeal"),
        "/me/attempts/{{ attempt_id }}",
    ),
    "accommodation_decision": (
        ("نتیجه‌ی درخواست زمان اضافه", "The outcome of your accommodation request"),
        "/me/attempts/{{ attempt_id }}",
    ),
    "extension_requested": (
        ("یک متقاضی وقت بیشتری می‌خواهد", "A candidate asked for more time"),
        "/org/assessments/{{ assessment_id }}",
    ),
    "review_due": (
        ("مهلت یک بررسی رو به پایان است", "A review item is close to its deadline"),
        "/org/review",
    ),
}

CONSUMES = [
    "core.dsr.requested",
    "core.user.deleted",
    "core.consent.revoked",
    "core.entitlement.changed",
    "core.org.closed",
    "core.member.removed",
    "core.product.installed",
    "core.product.uninstalled",
    "core.message.failed",
    "core.message.delivered",
    "core.approval.decided",
]


# Another product whose service may call this one, scope by scope: Sohbat runs code snippets here.
ACCEPTS_FROM = {"tavan.sandbox:write": ["sohbat"]}


def _scopes() -> list[dict[str, Any]]:
    agent = AGENT_SCOPES
    out = []
    for name in SCOPES:
        legacy = _scope(name)
        row: dict[str, Any] = {"name": name}
        if name in ACCEPTS_FROM:
            row["accepts_from"] = ACCEPTS_FROM[name]
        row["description"] = {"en": legacy["description_en"], "fa": legacy["description_fa"]}
        if name in agent:
            row["agent"] = True
        if name in OURS:
            row["outside"] = False
        if name in STAFF_ONLY:
            row["staff_only"] = True
        out.append(row)
    return out


def build() -> dict[str, Any]:
    plans = []
    for plan in PLANS:
        row: dict[str, Any] = {
            "id": plan["id"],
            "name_en": plan["name_en"],
            "name_fa": plan["name_fa"],
            "price_month_irr": plan["price_month_irr"],
            "limits": plan["limits"],
        }
        for key in ("default", "public"):
            if key in plan:
                row[key] = plan[key]
        plans.append(row)
    return {
        "id": "tavan",
        "name": {"en": "Tavan", "fa": "توان"},
        "summary": {
            "en": "Skill tests, a secure coding exam and verifiable badges: fair, without invasive proctoring.",
            "fa": "آزمون مهارت، آزمون کدنویسی امن و نشان قابل‌تأیید؛ منصفانه و بدون نظارت تهاجمی.",
        },
        "public_url": WEB,
        "api_url": API,
        "mcp": {"url": f"{API}/mcp/", "audience": "tavan"},
        "oidc_clients": [
            {
                "client_id": "tavan-web",
                "name": "Tavan web",
                "type": "public",
                "redirect_uris": [f"{WEB}/api/auth/callback"],
                "post_logout_redirect_uris": [WEB],
                "scopes": [
                    "openid",
                    "profile",
                    "email",
                    "offline_access",
                    "tavan.*",
                    *WEB_CORE_SCOPES,
                ],
            },
            {
                "client_id": "tavan-player",
                "name": "Tavan exam player",
                "type": "public",
                "redirect_uris": [f"{PLAYER}/api/auth/callback"],
                "post_logout_redirect_uris": [PLAYER],
                "scopes": ["openid", "profile", "email", "tavan.attempts:write"],
            },
            {
                "client_id": "tavan-api",
                "name": "Tavan API",
                "grant_types": ["client_credentials"],
                "scopes": ["platform", "tavan.*", *API_CORE_SCOPES],
            },
        ],
        "roles": [
            "owner",
            "admin",
            "recruiter",
            "hiring_manager",
            "viewer",
            *[r.removeprefix("tavan_") for r in ROLES if r != "tavan_admin"],
        ],
        "scopes": _scopes(),
        "events": {
            "publishes": [*EVENTS, "tavan.badge.issued", "tavan.badge.revoked"],
            "consumes": CONSUMES,
            "public_data": [],
        },
        "tools": {name: authority.value for name, (authority, _) in CATALOG.items()},
        "agents": [],
        "unlimited_limit": -1,
        "limits": {
            key: {
                "en": v["en"],
                "fa": v["fa"],
                "kind": v["kind"],
                **({"unit": v["unit"]} if "unit" in v else {}),
            }
            for key, v in LIMITS.items()
        },
        "plans": plans,
        "notifications": {
            key: {"title": {"fa": fa, "en": en}, "link": f"{WEB}{link}"}
            for key, ((fa, en), link) in NOTIFICATIONS.items()
        },
    }


def render() -> str:
    return HEADER + yaml.safe_dump(build(), sort_keys=False, allow_unicode=True, width=120)


if __name__ == "__main__":
    print(render(), end="")
