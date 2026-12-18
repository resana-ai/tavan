"""HTTP client for the Core Platform API: client-credentials auth, timeouts, bounded retries."""

import asyncio
import re
import time
import uuid
from typing import Any
from urllib.parse import quote

import anyio
import httpx
import structlog

from tavan_api.errors import Problem
from tavan_api.platform.models import (
    Entitlements,
    Notification,
    OrgMember,
    OtpChallenge,
    PlatformUser,
    PolicyDecision,
)
from tavan_api.settings import Settings

log = structlog.get_logger()

_RETRYABLE = {502, 503, 504}


def _prompt_path(prompt_id: str) -> str:
    """A registered prompt has a fixed product namespace and one variable name."""
    prefix = "prompts/tavan/"
    return prefix + _seg(prompt_id.removeprefix(prefix), "prompt_id")


def valid_identifier(value: object) -> bool:
    """Only accept a single Core identifier. Use this before any dependent side effect."""
    return (
        isinstance(value, str)
        and value not in {".", ".."}
        and re.fullmatch(r"[a-zA-Z0-9_.:-]+", value) is not None
    )


def _seg(value: str, field: str) -> str:
    """Validate one identifier before constructing a Core request or obtaining a token."""
    if not valid_identifier(value):
        raise Problem(422, "validation-error", f"{field}: invalid identifier")
    return quote(value, safe="")


class HttpPlatform:
    def __init__(
        self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None
    ) -> None:
        self._settings = settings
        self._http = httpx.AsyncClient(
            base_url=str(settings.platform_api_url).rstrip("/"),
            timeout=settings.platform_timeout_seconds,
            transport=transport,
            headers={"User-Agent": "tavan-api"},
        )
        self._ai_slots = asyncio.Semaphore(settings.ai_max_parallel)
        self._token: str | None = None
        self._token_expires = 0.0
        self._lock = anyio.Lock()
        # membership and relation answers change rarely: cache them briefly per pod (handbook §6.5)
        self._authz_cache: dict[tuple[str, str, str], tuple[bool, float]] = {}

    async def _service_token(self) -> str:
        async with self._lock:
            if self._token and time.monotonic() < self._token_expires - 60:
                return self._token
            token_url = self._settings.platform_token_url
            if token_url is None:
                raise Problem(
                    503, "upstream-unavailable", "Resana Core is unavailable", detail="no token url"
                )
            response = await self._http.post(
                str(token_url),
                data={"grant_type": "client_credentials", "scope": "platform"},
                auth=(
                    self._settings.platform_client_id,
                    self._settings.platform_client_secret.get_secret_value(),
                ),
            )
            response.raise_for_status()
            body = response.json()
            self._token = str(body["access_token"])
            self._token_expires = time.monotonic() + float(body.get("expires_in", 300))
            return self._token

    async def _call(
        self,
        method: str,
        path: str,
        *,
        idempotent: bool | None = None,
        optional: bool = False,
        **kwargs: Any,
    ) -> Any:
        """``optional``: a 404/501/503 answer means "this Core cannot do that" and returns None."""
        retries = (
            2
            if (idempotent if idempotent is not None else method in {"GET", "PUT", "DELETE"})
            else 0
        )
        extra_headers = kwargs.pop("headers", {})
        if (
            method == "POST"
        ):  # Core v2 requires an Idempotency-Key on its writes; one per logical call, kept across retries
            extra_headers = {"Idempotency-Key": uuid.uuid4().hex, **extra_headers}
        for attempt in range(retries + 1):
            try:
                headers = {
                    "Authorization": f"Bearer {await self._service_token()}",
                    **extra_headers,
                }
                response = await self._http.request(method, path, headers=headers, **kwargs)
                if response.status_code in _RETRYABLE and attempt < retries:
                    await anyio.sleep(0.2 * 2**attempt)
                    continue
                if response.status_code == 404 and not optional:
                    raise Problem(404, "not-found", "Not found")
                if optional and response.status_code in {404, 405, 501, 503}:
                    return None
                response.raise_for_status()
                return response.json() if response.content else None
            except (httpx.TransportError, httpx.HTTPStatusError) as exc:
                if attempt < retries and isinstance(exc, httpx.TransportError):
                    await anyio.sleep(0.2 * 2**attempt)
                    continue
                log.warning("platform_call_failed", path=path, error=type(exc).__name__)
                if optional:
                    return None
                raise Problem(503, "upstream-unavailable", "Resana Core is unavailable") from exc
        raise AssertionError("unreachable")  # pragma: no cover

    async def partner_installed(self, org_id: str, product: str) -> bool:
        # Core verifies that Tavan itself is still installed before returning this list.
        response = await self._call("GET", f"/orgs/{_seg(org_id, 'org_id')}/products")
        return any(
            row["product"] == product and row["org_id"] == org_id for row in response["items"]
        )

    async def authz_check(self, *, subject: str, relation: str, object: str) -> bool:
        key = (subject, relation, object)
        cached = self._authz_cache.get(key)
        if cached and cached[1] > time.monotonic():
            return cached[0]
        body = await self._call(
            "POST",
            "/authz/check",
            idempotent=True,
            json={"subject": subject, "relation": relation, "object": object},
        )
        allowed = bool(body["allowed"])
        self._authz_cache[key] = (allowed, time.monotonic() + self._settings.authz_cache_seconds)
        if len(self._authz_cache) > 10_000:
            self._authz_cache.clear()
        return allowed

    async def get_user(self, user_id: str) -> PlatformUser:
        return PlatformUser.model_validate(
            await self._call("GET", f"/users/{_seg(user_id, 'user_id')}")
        )

    async def org_profile(self, org_id: str) -> dict[str, Any]:
        body: dict[str, Any] = await self._call("GET", f"/orgs/{_seg(org_id, 'org_id')}")
        return {"name": body.get("name", ""), "verified": bool(body.get("company_verified"))}

    async def org_members(self, org_id: str) -> list[OrgMember]:
        body = await self._call("GET", f"/orgs/{_seg(org_id, 'org_id')}/members")
        return [OrgMember.model_validate(m) for m in body["items"]]

    async def send_otp(self, *, destination: str, purpose: str, binding: str) -> OtpChallenge:
        body = await self._call(
            "POST",
            "/otp",
            json={
                "destination": destination,
                "purpose": purpose,
                "binding": binding,
                "locale": "fa",
            },
        )
        return OtpChallenge.model_validate(body)

    async def verify_otp(self, *, otp_id: str, code: str, binding: str) -> bool:
        """The code is right and was sent for exactly this use (this link and this number)."""
        body = await self._call(
            "POST", f"/otp/{_seg(otp_id, 'otp_id')}/verify", idempotent=True, json={"code": code}
        )
        return bool(body and body.get("verified") and body.get("bound_hash") == binding)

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
        headers = {"Idempotency-Key": idempotency_key} if idempotency_key else {}
        sent = await self._call(
            "POST",
            "/messages",
            idempotent=bool(idempotency_key),
            headers=headers,
            json={
                "channel": channel,
                "to": to,
                "subject": subject,
                "body": body,
                "locale": locale,
                "org_id": org_id,
                "recipient_name": recipient_name,
                "retain_recipient": False,
                "ref": ref,
            },
        )
        return str(sent["id"])

    async def notify(self, notification: Notification) -> str:
        headers = (
            {"Idempotency-Key": notification.idempotency_key}
            if notification.idempotency_key
            else {}
        )
        payload = notification.model_dump(mode="json", exclude={"idempotency_key"})
        body = await self._call(
            "POST",
            "/notifications",
            idempotent=bool(notification.idempotency_key),
            headers=headers,
            json=payload,
        )
        return str((body or {}).get("id", ""))

    async def create_grant(
        self,
        *,
        subject: str,
        audience: str,
        purpose: str,
        data: list[str],
        org_id: str | None = None,
    ) -> str:
        body = await self._call(
            "POST",
            "/grants",
            json={
                "subject": subject,
                "audience": audience,
                "purpose": purpose,
                "data": data,
                "org_id": org_id,
            },
        )
        return str(body["id"])

    async def revoke_grant(self, grant_id: str) -> None:
        await self._call("DELETE", f"/grants/{_seg(grant_id, 'grant_id')}")

    async def report_dsr_result(
        self, *, dsr_id: str, status: str, export_file_id: str | None = None
    ) -> None:
        await self._call(
            "POST",
            f"/dsr/{_seg(dsr_id, 'dsr_id')}/result",
            idempotent=True,
            json={"status": status, "export_file_id": export_file_id},
        )

    async def store_file(
        self, *, filename: str, content_type: str, data: bytes, purpose: str, org_id: str | None
    ) -> str:
        created = await self._call(
            "POST",
            "/files",
            params={"for": "service"},  # our own server uploads: a link on Core's internal address
            json={
                "name": filename,
                "content_type": content_type,
                "size": len(data),
                "purpose": purpose,
                "org_id": org_id,
            },
        )
        file_id = str(created["id"])
        upload = created.get("upload_url") or f"/files/{_seg(file_id, 'file_id')}/content"
        try:
            # the link is signed; it may lead to a storage service, which must not see our token
            response = await self._http.put(
                upload, content=data, headers={"Content-Type": content_type}
            )
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise Problem(503, "upstream-unavailable", "Resana Core is unavailable") from exc
        return file_id

    async def entitlements(self, org_id: str) -> Entitlements:
        return Entitlements.model_validate(
            await self._call("GET", "/entitlements", params={"org_id": org_id})
        )

    async def report_usage(
        self, *, org_id: str, metric: str, quantity: int, idempotency_key: str
    ) -> None:
        await self._call(
            "POST",
            "/usage",
            idempotent=True,
            headers={"Idempotency-Key": idempotency_key},
            json={"org_id": org_id, "unit": metric, "quantity": quantity},
        )

    async def create_checkout(
        self, *, user_id: str, test_id: str, amount_irr: int, description: str, return_url: str
    ) -> dict[str, Any] | None:
        """A one-off Zarinpal checkout for a badge exam (Core v2 ``POST /checkout-sessions``).

        ``item`` names what is bought (``tavan.exam:<test id>``), the amount is in rials and the person is the
        buyer; the payment's return brings them back to Tavan. ``None`` where the deployment has no payment
        gateway: the web then says so instead of failing.
        """
        body = await self._call(
            "POST",
            "/checkout-sessions",
            optional=True,
            idempotent=True,
            json={
                "product": "tavan",
                "item": f"tavan.exam:{test_id}",
                "amount": amount_irr,
                "tenant": f"personal:{user_id}",
                "return_url": return_url,
                "description": description,
            },
        )
        return (
            {
                "id": body.get("id"),
                "url": body.get("url"),
                "amount_irr": amount_irr,
                "test_id": test_id,
                "user_id": user_id,
            }
            if isinstance(body, dict) and body.get("url")
            else None
        )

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
        body = await self._call(
            "POST",
            "/policies/check",
            idempotent=True,
            json={
                "agent": agent,
                "subject": on_behalf_of,
                "action": action,
                "org_id": org_id,
                "run_id": run_id,
                "arguments": arguments,
            },
        )
        decision: PolicyDecision = body["decision"]
        return decision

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
        body = await self._call(
            "POST",
            "/approvals",
            json={
                "agent": agent,
                "subject": on_behalf_of,
                "action": action,
                "summary": summary,
                "payload": payload,
                "org_id": org_id,
            },
        )
        return str(body["id"])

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
        headers = {"X-Resana-Org": org_id} if org_id else {}
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        who = (
            {"type": "agent", "id": actor, "agent": agent}
            if agent
            else {"type": "user", "id": actor}
        )
        await self._call(
            "POST",
            "/audit/events",
            idempotent=bool(idempotency_key),
            headers=headers,
            json={
                "actor": who,
                "action": action,
                "subject": subject,
                "meta": meta,
            },
        )

    async def ai_register_prompt(self, *, prompt_id: str, spec: dict[str, Any]) -> None:
        await self._call("PUT", f"/ai/prompts/{_prompt_path(prompt_id)}", json=spec)

    async def ai_chat(
        self, *, prompt_id: str, input: dict[str, Any], locale: str, org_id: str | None
    ) -> dict[str, Any] | None:
        headers = {"X-Resana-Org": org_id} if org_id else {}
        # a caller holds a database connection while the model thinks: a few may, the rest go on
        # by hand at once instead of taking every connection from people in the middle of a test
        if self._ai_slots.locked():
            log.warning("ai_busy", prompt_id=prompt_id)
            return None
        async with self._ai_slots:
            body = await self._call(
                "POST",
                "/ai/chat/completions",
                optional=True,
                idempotent=False,
                headers=headers,
                timeout=self._settings.platform_ai_timeout_seconds,
                json={"prompt_id": prompt_id, "input": input, "locale": locale},
            )
        output = body.get("output", body) if isinstance(body, dict) else None
        return output if isinstance(output, dict) else None

    async def ai_embeddings(self, texts: list[str]) -> list[list[float]] | None:
        body = await self._call(
            "POST", "/ai/embeddings", optional=True, idempotent=False, json={"input": texts}
        )
        if not body:
            return None
        return [row["embedding"] for row in sorted(body["data"], key=lambda r: r["index"])]

    async def skills_normalize(self, names: list[str]) -> list[str] | None:
        body = await self._call(
            "POST", "/skills/normalize", optional=True, idempotent=True, json={"names": names}
        )
        return [str(s) for s in body.get("skills", [])] if isinstance(body, dict) else None

    async def skills_extract(self, text: str, locale: str) -> list[str] | None:
        body = await self._call(
            "POST",
            "/skills/extract",
            optional=True,
            idempotent=True,
            json={"text": text, "locale": locale},
        )
        return [str(s) for s in body.get("skills", [])] if isinstance(body, dict) else None

    async def webhook_create(self, *, org_id: str, url: str, events: list[str]) -> dict[str, Any]:
        return dict(
            await self._call(
                "POST",
                "/webhook-subscriptions",
                headers={"X-Resana-Org": org_id},
                json={"url": url, "events": events, "org_id": org_id, "description": "Tavan"},
            )
        )

    async def webhook_delete(self, *, org_id: str, subscription_id: str) -> None:
        await self._call(
            "DELETE",
            f"/webhook-subscriptions/{_seg(subscription_id, 'subscription_id')}",
            headers={"X-Resana-Org": org_id},
        )

    async def webhook_test(self, *, org_id: str, subscription_id: str) -> dict[str, Any]:
        return dict(
            await self._call(
                "POST",
                f"/webhook-subscriptions/{_seg(subscription_id, 'subscription_id')}/test",
                idempotent=False,
                headers={"X-Resana-Org": org_id},
            )
        )

    async def webhook_deliveries(
        self, *, org_id: str, subscription_id: str
    ) -> list[dict[str, Any]]:
        body = await self._call(
            "GET",
            f"/webhook-subscriptions/{_seg(subscription_id, 'subscription_id')}/deliveries",
            headers={"X-Resana-Org": org_id},
        )
        return list((body or {}).get("items", []))

    async def aclose(self) -> None:
        await self._http.aclose()
