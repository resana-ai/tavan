"""The people and organisations of the in-process Core stand-in (dev, tests, standalone runs)."""

from tavan_api.platform.models import Entitlements

ORG_A = "org_acme"
ORG_B = "org_other"

# user → (name, phone, {org: Core relations})
PERSONAS: dict[str, dict[str, object]] = {
    "usr_admin": {
        "name": "نگار ادمین",
        "phone": "+989121110001",
        "orgs": {ORG_A: ["owner", "admin", "member"]},
    },
    "usr_recruiter": {
        "name": "کریمی ریکروتر",
        "phone": "+989121110002",
        "orgs": {ORG_A: ["recruiter", "member"]},
    },
    "usr_manager": {
        "name": "مدیر استخدام",
        "phone": "+989121110003",
        "orgs": {ORG_A: ["hiring_manager", "member"]},
    },
    "usr_author": {
        "name": "طراح سؤال",
        "phone": "+989121110004",
        "orgs": {ORG_A: ["recruiter", "member"]},
    },
    "usr_reviewer": {"name": "ارزیاب", "phone": "+989121110005", "orgs": {ORG_A: ["member"]}},
    "usr_viewer": {"name": "ناظر", "phone": "+989121110006", "orgs": {ORG_A: ["viewer", "member"]}},
    "usr_other_admin": {
        "name": "ادمین سازمان دیگر",
        "phone": "+989121110007",
        "orgs": {ORG_B: ["owner", "admin", "member"]},
    },
    "usr_ali": {"name": "علی کارجو", "phone": "+989121110008", "orgs": {}},
    "usr_maryam": {"name": "مریم کارجو", "phone": "+989121110009", "orgs": {}},
    "usr_nophone": {"name": "بدون موبایل", "phone": None, "orgs": {}},
    "usr_ops": {"name": "کارشناس توان", "phone": "+989121110010", "orgs": {}},
}
NAMES = {uid: str(p["name"]) for uid, p in PERSONAS.items()}
ORGS = {ORG_A: "دیجی‌نو", ORG_B: "شرکت دیگر"}

ENTITLEMENTS: dict[str, Entitlements] = {
    ORG_A: Entitlements(
        plan="team",
        limits={
            "active_assessments": 25,
            "employer_attempts": 150,
            "members": 10,
            "org_items": 2000,
            "ai_drafts": 500,
            "bulk_rows": 1000,
            "api": 1,
            "webhooks": 1,
            "retention_months": 12,
        },
        usage={"employer_attempts": 0},
        features=["api", "webhooks"],
    ),
    ORG_B: Entitlements(
        plan="free",
        limits={
            "active_assessments": 1,
            "employer_attempts": 15,
            "members": 2,
            "org_items": 20,
            "ai_drafts": 20,
            "bulk_rows": 50,
            "api": 0,
            "webhooks": 0,
            "retention_months": 6,
        },
        usage={"employer_attempts": 0},
        features=[],
    ),
}
