"""Resana Core Platform API (https://api.resana.ai/platform/v1): the only way this product reaches
identity, organisations/authorisation, consent, comms, files, billing, AI, skills and webhooks.

``get_platform`` returns the app-wide client: :class:`HttpPlatform` in staging/prod and the local
stack, :class:`FakePlatform` for tests and standalone runs (``TAVAN_PLATFORM_MODE=fake``).
"""

from typing import Any, Protocol

from fastapi import Request

from tavan_api.platform.models import (
    Entitlements,
    Notification,
    OrgMember,
    OtpChallenge,
    PlatformUser,
    PolicyDecision,
)


class Platform(Protocol):
    # identity and organisations
    async def partner_installed(self, org_id: str, product: str) -> bool: ...
    async def authz_check(self, *, subject: str, relation: str, object: str) -> bool: ...
    async def get_user(self, user_id: str) -> PlatformUser: ...
    async def org_profile(self, org_id: str) -> dict[str, Any]: ...
    async def org_members(self, org_id: str) -> list[OrgMember]: ...
    async def send_otp(self, *, destination: str, purpose: str, binding: str) -> OtpChallenge: ...
    async def verify_otp(self, *, otp_id: str, code: str, binding: str) -> bool: ...
    # comms: invitations, reminders and decisions go through Core, never straight to a gateway
    async def send_message(
        self,
        *,
        channel: str,
        to: str,
        subject: str | None,
        body: str,
        locale: str = "fa",
        org_id: str | None = None,
        recipient_name: str | None = None,
        idempotency_key: str | None = None,
        ref: str | None = None,
    ) -> str: ...
    async def notify(self, notification: Notification) -> str: ...
    # consent
    async def create_grant(
        self,
        *,
        subject: str,
        audience: str,
        purpose: str,
        data: list[str],
        org_id: str | None = None,
    ) -> str: ...
    async def revoke_grant(self, grant_id: str) -> None: ...
    async def report_dsr_result(
        self, *, dsr_id: str, status: str, export_file_id: str | None = None
    ) -> None: ...
    # files
    async def store_file(
        self, *, filename: str, content_type: str, data: bytes, purpose: str, org_id: str | None
    ) -> str: ...
    # billing
    async def entitlements(self, org_id: str) -> Entitlements: ...
    async def report_usage(
        self, *, org_id: str, metric: str, quantity: int, idempotency_key: str
    ) -> None: ...
    async def create_checkout(
        self, *, user_id: str, test_id: str, amount_irr: int, description: str, return_url: str
    ) -> dict[str, Any] | None: ...
    # agents
    async def policy_check(
        self,
        *,
        agent: str,
        on_behalf_of: str,
        action: str,
        org_id: str | None,
        run_id: str | None,
        arguments: dict[str, Any],
    ) -> PolicyDecision: ...
    async def request_approval(
        self,
        *,
        agent: str,
        on_behalf_of: str,
        action: str,
        summary: str,
        payload: dict[str, Any],
        org_id: str | None,
    ) -> str: ...
    # audit: tamper-evident record of grade changes, integrity decisions and revocations
    async def audit(
        self,
        *,
        org_id: str | None,
        actor: str,
        action: str,
        subject: str,
        meta: dict[str, Any],
        agent: str | None = None,
        idempotency_key: str | None = None,
    ) -> None: ...
    # ai: every call may be unavailable (None); the caller has a rule-based fallback
    async def ai_register_prompt(self, *, prompt_id: str, spec: dict[str, Any]) -> None: ...
    async def ai_chat(
        self, *, prompt_id: str, input: dict[str, Any], locale: str, org_id: str | None
    ) -> dict[str, Any] | None: ...
    async def ai_embeddings(self, texts: list[str]) -> list[list[float]] | None: ...
    # skills taxonomy (normalise a free-text skill, extract skills from a job text)
    async def skills_normalize(self, names: list[str]) -> list[str] | None: ...
    async def skills_extract(self, text: str, locale: str) -> list[str] | None: ...
    # integrations: the organisation's webhook subscriptions (URL and secret stay in Core)
    async def webhook_create(
        self, *, org_id: str, url: str, events: list[str]
    ) -> dict[str, Any]: ...
    async def webhook_delete(self, *, org_id: str, subscription_id: str) -> None: ...
    async def webhook_test(self, *, org_id: str, subscription_id: str) -> dict[str, Any]: ...
    async def webhook_deliveries(
        self, *, org_id: str, subscription_id: str
    ) -> list[dict[str, Any]]: ...
    async def aclose(self) -> None: ...


def get_platform(request: Request) -> Platform:
    platform: Platform = request.app.state.platform
    return platform


__all__ = ["Platform", "get_platform"]
