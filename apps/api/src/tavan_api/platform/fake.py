"""An in-process stand-in for Core's Platform API: tests, dev runs and ``TAVAN_PLATFORM_MODE=fake``.

It records what the product sends (messages, notifications, grants, usage, audit records, webhook
subscriptions) so tests can assert on it, and answers authorisation questions from personas.
"""

from collections.abc import Awaitable, Callable
from typing import Any

from tavan_api.errors import Problem
from tavan_api.ids import new_id
from tavan_api.platform.models import (
    Entitlements,
    Notification,
    OrgMember,
    OrgRef,
    OtpChallenge,
    PlatformUser,
    PolicyDecision,
)

type AiHandler = Callable[[str, dict[str, Any]], Awaitable[dict[str, Any] | None]]


class FakePlatform:
    def __init__(
        self,
        personas: dict[str, dict[str, Any]],
        names: dict[str, str],
        orgs: dict[str, str],
        entitlements: dict[str, Entitlements],
    ) -> None:
        self.personas, self.names, self.orgs, self.plans = personas, names, orgs, dict(entitlements)
        self.messages: list[dict[str, Any]] = []
        self.notifications: list[Notification] = []
        self.grants: dict[str, dict[str, Any]] = {}
        self.usage: list[dict[str, Any]] = []
        self.audits: list[dict[str, Any]] = []
        self.files: dict[str, bytes] = {}
        self.dsr_results: list[dict[str, Any]] = []
        self.webhooks: dict[str, dict[str, Any]] = {}
        self.approvals: list[dict[str, Any]] = []
        self.checkouts: list[dict[str, Any]] = []
        self.policy: PolicyDecision = "allow"
        self.policy_calls: list[dict[str, Any]] = []
        self.ai: AiHandler | None = None  # set a stub to exercise the model paths
        self.ai_prompts: dict[str, dict[str, Any]] = {}
        self.otps: dict[str, tuple[str, str]] = {}
        self.skills_down = True

    async def partner_installed(self, org_id: str, product: str) -> bool:
        return False

    async def authz_check(self, *, subject: str, relation: str, object: str) -> bool:
        uid = subject.removeprefix("user:")
        org = object.removeprefix("org:")
        persona = self.personas.get(uid)
        return bool(persona and relation in persona["orgs"].get(org, []))

    async def get_user(self, user_id: str) -> PlatformUser:
        persona = self.personas.get(user_id)
        if persona is None:
            raise Problem(404, "not-found", "Not found")
        orgs = [
            OrgRef(id=o, name=self.orgs.get(o, o), role=roles[0])
            for o, roles in persona["orgs"].items()
        ]
        return PlatformUser(
            id=user_id,
            name=str(persona["name"]),
            email=f"{user_id}@example.test",
            phone=persona.get("phone"),
            orgs=orgs,
        )

    async def org_profile(self, org_id: str) -> dict[str, Any]:
        return {"name": self.orgs.get(org_id, org_id), "verified": True}

    async def org_members(self, org_id: str) -> list[OrgMember]:
        return [
            OrgMember(user_id=uid, name=self.names[uid], role=p["orgs"][org_id][0])
            for uid, p in self.personas.items()
            if org_id in p["orgs"]
        ]

    async def send_otp(self, *, destination: str, purpose: str, binding: str) -> OtpChallenge:
        from datetime import UTC, datetime, timedelta

        otp_id = new_id("otp")
        self.otps[otp_id] = (binding, "123456")
        return OtpChallenge(
            id=otp_id,
            expires_at=datetime.now(UTC) + timedelta(minutes=2),
            destination_masked=destination[:4] + "***",
        )

    async def verify_otp(self, *, otp_id: str, code: str, binding: str) -> bool:
        return self.otps.get(otp_id) == (binding, code)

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
    ) -> str:
        if idempotency_key and any(m["key"] == idempotency_key for m in self.messages):
            return str(next(m["id"] for m in self.messages if m["key"] == idempotency_key))
        message = {
            "id": new_id("msg"),
            "channel": channel,
            "to": to,
            "subject": subject,
            "body": body,
            "locale": locale,
            "org_id": org_id,
            "key": idempotency_key,
        }
        self.messages.append(message)
        return str(message["id"])

    async def notify(self, notification: Notification) -> str:
        self.notifications.append(notification)
        return new_id("ntf")

    async def create_grant(
        self,
        *,
        subject: str,
        audience: str,
        purpose: str,
        data: list[str],
        org_id: str | None = None,
    ) -> str:
        grant_id = new_id("grt")
        self.grants[grant_id] = {
            "subject": subject,
            "audience": audience,
            "purpose": purpose,
            "data": data,
            "revoked": False,
        }
        return grant_id

    async def revoke_grant(self, grant_id: str) -> None:
        if grant_id in self.grants:
            self.grants[grant_id]["revoked"] = True

    async def report_dsr_result(
        self, *, dsr_id: str, status: str, export_file_id: str | None = None
    ) -> None:
        self.dsr_results.append(
            {"dsr_id": dsr_id, "status": status, "export_file_id": export_file_id}
        )

    async def store_file(
        self, *, filename: str, content_type: str, data: bytes, purpose: str, org_id: str | None
    ) -> str:
        file_id = new_id("fil")
        self.files[file_id] = data
        return file_id

    async def entitlements(self, org_id: str) -> Entitlements:
        plan = self.plans.get(org_id)
        if plan is None:
            raise Problem(404, "not-found", "Not found")
        return plan

    async def report_usage(
        self, *, org_id: str, metric: str, quantity: int, idempotency_key: str
    ) -> None:
        if not any(u["key"] == idempotency_key for u in self.usage):
            self.usage.append(
                {"org_id": org_id, "metric": metric, "quantity": quantity, "key": idempotency_key}
            )

    async def create_checkout(
        self, *, user_id: str, test_id: str, amount_irr: int, description: str, return_url: str
    ) -> dict[str, Any] | None:
        checkout = {
            "id": new_id("chk"),
            "url": f"https://pay.test/{new_id('p')}",
            "amount_irr": amount_irr,
            "test_id": test_id,
            "user_id": user_id,
        }
        self.checkouts.append(checkout)
        return checkout

    async def policy_check(
        self,
        *,
        agent: str,
        on_behalf_of: str,
        action: str,
        org_id: str | None,
        run_id: str | None,
        arguments: dict[str, Any],
    ) -> PolicyDecision:
        self.policy_calls.append({"action": action, "run_id": run_id, "arguments": arguments})
        return self.policy

    async def request_approval(
        self,
        *,
        agent: str,
        on_behalf_of: str,
        action: str,
        summary: str,
        payload: dict[str, Any],
        org_id: str | None,
    ) -> str:
        approval = {
            "id": new_id("apr"),
            "agent": agent,
            "action": action,
            "summary": summary,
            "payload": payload,
            "org_id": org_id,
        }
        self.approvals.append(approval)
        return str(approval["id"])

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
    ) -> None:
        self.audits.append(
            {"org_id": org_id, "actor": actor, "action": action, "subject": subject, "meta": meta}
        )

    async def ai_register_prompt(self, *, prompt_id: str, spec: dict[str, Any]) -> None:
        self.ai_prompts[prompt_id] = spec

    async def ai_chat(
        self, *, prompt_id: str, input: dict[str, Any], locale: str, org_id: str | None
    ) -> dict[str, Any] | None:
        return await self.ai(prompt_id, input) if self.ai else None

    async def ai_embeddings(self, texts: list[str]) -> list[list[float]] | None:
        return None

    async def skills_normalize(self, names: list[str]) -> list[str] | None:
        return None if self.skills_down else [n.strip().lower() for n in names]

    async def skills_extract(self, text: str, locale: str) -> list[str] | None:
        return None

    async def webhook_create(self, *, org_id: str, url: str, events: list[str]) -> dict[str, Any]:
        sub = {
            "id": new_id("whs"),
            "url": url,
            "events": events,
            "secret": "whsec_test",
            "org_id": org_id,
        }
        self.webhooks[str(sub["id"])] = sub
        return sub

    async def webhook_delete(self, *, org_id: str, subscription_id: str) -> None:
        self.webhooks.pop(subscription_id, None)

    async def webhook_test(self, *, org_id: str, subscription_id: str) -> dict[str, Any]:
        if subscription_id not in self.webhooks:
            raise Problem(404, "not-found", "Not found")
        return {"id": new_id("whd"), "status": "delivered", "http_status": 200}

    async def webhook_deliveries(
        self, *, org_id: str, subscription_id: str
    ) -> list[dict[str, Any]]:
        return (
            [{"id": "whd_1", "status": "delivered", "http_status": 200}]
            if subscription_id in self.webhooks
            else []
        )

    async def aclose(self) -> None:
        return None
