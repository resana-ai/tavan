"""The committed manifest is what the code generates, and it says what the code does."""

from pathlib import Path

import yaml

from tavan_api.manifest import build, render
from tavan_api.mcp.tools import AGENT_SCOPES, CATALOG
from tavan_api.security import ASSISTANT_SCOPES

MANIFEST = Path(__file__).resolve().parents[4] / "deploy" / "resana" / "product.yaml"


def test_committed_manifest_is_the_generated_one() -> None:
    assert MANIFEST.read_text() == render(), (
        "run: uv run python -m tavan_api.manifest > deploy/resana/product.yaml"
    )


def test_every_mcp_tool_is_declared_with_its_class() -> None:
    declared = yaml.safe_load(MANIFEST.read_text())["tools"]
    assert declared == {name: authority.value for name, (authority, _) in CATALOG.items()}
    assert declared["invite_to_assessment"] == "outward"


def test_scopes_carry_the_product_prefix_and_staff_only_ops() -> None:
    manifest = build()
    names = [s["name"] for s in manifest["scopes"]]
    assert all(n.startswith("tavan.") for n in names)
    ops = next(s for s in manifest["scopes"] if s["name"] == "tavan.ops")
    assert ops["staff_only"] is True


def test_sohbat_and_nobody_else_may_run_snippets_here() -> None:
    accepted = {s["name"]: s["accepts_from"] for s in build()["scopes"] if "accepts_from" in s}
    assert accepted == {"tavan.sandbox:write": ["sohbat"]}


def test_the_api_client_asks_for_platform_and_no_staff_scope() -> None:
    clients = {c["client_id"]: c for c in build()["oidc_clients"]}
    assert "platform" in clients["tavan-api"]["scopes"]
    assert not any("admin" in s for c in clients.values() for s in c["scopes"])
    assert clients["tavan-player"]["scopes"] == [
        "openid",
        "profile",
        "email",
        "tavan.attempts:write",
    ]


def test_plans_leave_unlimited_counts_null_and_say_so() -> None:
    manifest = build()
    assert manifest["unlimited_limit"] == -1
    enterprise = next(p for p in manifest["plans"] if p["id"] == "tavan-enterprise")
    assert enterprise["limits"]["employer_attempts"] is None


def test_dev_tools_are_refused_in_production() -> None:
    import pytest

    from tavan_api.settings import Settings

    base = {
        "database_url": "postgresql+asyncpg://u:p@h/db",
        "oidc_issuer": "https://id.test",
        "oidc_jwks_url": "https://id.test/jwks",
        "secret_key": "s" * 40,
        "answer_key_secret": "a" * 40,
        "badge_signing_key": "k" * 40,
        "redis_url": "redis://r/0",
        "kafka_bootstrap": "k:9092",
        "env": "prod",
        "platform_mode": "http",
        "platform_client_secret": "c" * 40,
        "sandbox_mode": "off",
        "rate_limits": True,
        "dev_tools": True,
    }
    with pytest.raises(ValueError, match="dev_tools"):
        Settings(**base)  # type: ignore[arg-type]


def test_the_assistant_has_what_the_owner_allowed_and_an_app_from_outside_less() -> None:
    scopes = build()["scopes"]
    agent = {s["name"] for s in scopes if s.get("agent")}
    assert agent == AGENT_SCOPES and not {"tavan.attempts:write", "tavan.reviews:write"} & agent
    assert {s["name"] for s in scopes if s.get("outside") is False} == ASSISTANT_SCOPES <= agent
