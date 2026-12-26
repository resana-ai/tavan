"""Organization and delivery boundaries on the test broker's real database consumer."""

import asyncio
import json
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from structlog import get_logger
from structlog.testing import capture_logs

from tavan_api import clock
from tavan_api.db import system_session
from tavan_api.events.consumer import handle
from tavan_api.events.handlers import HANDLERS
from tavan_api.models.hiring import Invitation, OrgMemberRole, OrgSettings
from tavan_api.models.review import ReviewTask
from tavan_api.services import invitations
from tavan_common.cloudevents import dumps, make_event
from tests.integration.conftest import ok
from tests.integration.test_employer_flow import invite, make_assessment

pytestmark = [pytest.mark.anyio, pytest.mark.integration]

ORG = "org_acme"


@pytest.fixture(autouse=True)
def independent_handler_logger(monkeypatch: pytest.MonkeyPatch) -> None:
    # The app caches on first use. An earlier capture must not intercept a later event.
    from tavan_api.events import handlers

    monkeypatch.setattr(handlers, "log", get_logger())


def envelope(
    kind: str, data: dict[str, Any], *, source: str = "resana/core", org: str = ORG
) -> bytes:
    return dumps(
        make_event(
            type="core." + kind,
            source=source,
            subject=ORG,
            tenant_id=org,
            data={"org_id": ORG, "product": "tavan", **data},
        )
    )


async def dispatch(app: Any, platform: Any, raw: bytes) -> bool:
    return await handle(app.state.sessionmaker, platform, HANDLERS, raw)


async def test_install_is_idempotent_and_preserves_admin_settings(app: Any, platform: Any) -> None:
    async def deliver(**fields: Any) -> bool:
        return await dispatch(app, platform, envelope("product.installed", fields))

    await deliver(product="tik")
    await deliver(org_id="org_other")
    await dispatch(app, platform, envelope("product.installed", {}, source="resana/tik"))
    async with system_session(app.state.sessionmaker) as db:
        assert not (await db.scalars(select(OrgSettings))).all()
    assert all(await asyncio.gather(deliver(), deliver()))
    async with system_session(app.state.sessionmaker) as db:
        settings = (await db.scalars(select(OrgSettings))).one()
        assert settings.id == settings.tenant_id == ORG
        assert not settings.self_review_allowed
        settings.default_deadline_days = 11
    await deliver()
    async with system_session(app.state.sessionmaker) as db:
        assert (await db.scalars(select(OrgSettings))).one().default_deadline_days == 11


async def test_removed_reviewer_loses_both_roles_and_claim_only_here(
    app: Any, platform: Any
) -> None:
    async with system_session(app.state.sessionmaker) as db:
        for i, (org, user, role) in enumerate(
            [
                (ORG, "usr_1", "author"),
                (ORG, "usr_1", "reviewer"),
                (ORG, "usr_2", "reviewer"),
                ("org_other", "usr_1", "author"),
            ]
        ):
            db.add(OrgMemberRole(id=f"r{i}", tenant_id=org, user_id=user, role=role))
        for i, (org, user, status, scope) in enumerate(
            [
                (ORG, "usr_1", "claimed", "org"),
                (ORG, "usr_1", "done", "org"),
                (ORG, "usr_2", "claimed", "org"),
                (ORG, "usr_1", "claimed", "ops"),
                ("org_other", "usr_1", "claimed", "org"),
            ]
        ):
            db.add(
                ReviewTask(
                    id=f"t{i}",
                    subject_id="work",
                    tenant_id=org,
                    assignee_id=user,
                    scope=scope,
                    status=status,
                    kind="essay_grade",
                    due_at=clock.now(),
                )
            )
    kind = "member.removed"
    await dispatch(app, platform, envelope(kind, {"user_id": "usr_2", "product": "kadr"}))
    await dispatch(app, platform, envelope(kind, {"user_id": "usr_2"}, org="org_other"))
    raw = dumps(
        make_event(
            type="core.member.removed",
            source="resana/core",
            subject=f"{ORG}:usr_1",
            data={"org_id": ORG, "user_id": "usr_1"},
            tenant_id=ORG,
        )
    )
    assert await dispatch(app, platform, raw)
    assert not await dispatch(app, platform, raw)
    async with system_session(app.state.sessionmaker) as db:
        assert set(await db.scalars(select(OrgMemberRole.id))) == {"r2", "r3"}
        tasks = (await db.scalars(select(ReviewTask).order_by(ReviewTask.id))).all()
        assert [(r.status, r.assignee_id) for r in tasks] == [
            ("open", None),
            ("done", "usr_1"),
            ("claimed", "usr_2"),
            ("claimed", "usr_1"),
            ("claimed", "usr_1"),
        ]


async def test_approval_metrics_do_not_repeat_or_execute_the_invite(
    app: Any, platform: Any
) -> None:
    kind = "approval.decided"
    data = {
        "approval_id": "appr_example",
        "action": "invite_to_assessment",
        "decision": "approved",
        "payload": {"private": "not-a-log-field"},
    }
    raw = envelope(kind, data)
    with capture_logs() as messages:
        assert await dispatch(app, platform, raw)
        assert not await dispatch(app, platform, raw)
        for mismatch in (
            {"product": "kadr"},
            {"org_id": "org_wrong"},
            {"action": "list_assessments"},
            {"action": "not-a-log-field"},
            {"tool": "kadr.invite_to_assessment"},
            {"decision": "pending"},
        ):
            await dispatch(app, platform, envelope(kind, {**data, **mismatch}))
        for decision in ("rejected", "changes_requested", "expired", "cancelled"):
            await dispatch(app, platform, envelope(kind, {**data, "decision": decision}))
    outcomes = [entry for entry in messages if entry["event"] == "tavan_approval_decided"]
    assert [log["decision"] for log in outcomes] == [
        "approved",
        "rejected",
        "changes_requested",
        "expired",
        "cancelled",
    ]
    assert not any(log["executed_here"] for log in outcomes)
    assert "not-a-log-field" not in str(messages)
    assert not platform.messages and not platform.approvals
    async with system_session(app.state.sessionmaker) as db:
        assert not (await db.scalars(select(Invitation))).all()


async def test_message_receipt_tracks_one_send_and_never_claims_an_open(
    app: Any, platform: Any, as_user: Any, client: AsyncClient, library: dict[str, int]
) -> None:
    assessment = await make_assessment(client, as_user, ["excel-basic"])
    await invite(
        client, assessment["id"], [{"name": "Demo", "email": "demo@example.test"}], channel="email"
    )
    async with system_session(app.state.sessionmaker) as db:
        row = (await db.scalars(select(Invitation))).one()
        ref = invitations.MESSAGE_REF + row.id
        path = "/v1/invitations/" + row.id
    data = {"message_id": platform.messages[0]["id"], "ref": ref, "channel": "email"}

    async def read() -> dict[str, Any]:
        result: dict[str, Any] = await ok(await client.get(path))
        assert "_message_id" not in json.dumps(result)
        assert data["message_id"] not in json.dumps(result)
        return result

    assert (await read())["delivery"] == {"state": "queued", "reminder": False}
    for other in (
        {"product": "tik"},
        {"org_id": "org_other"},
        {"channel": "sms"},
        {"message_id": "msg_other"},
        {"ref": "tik:inv:other"},
    ):
        await dispatch(app, platform, envelope("message.delivered", {**data, **other}))
    assert (await read())["delivery"]["state"] == "queued"
    raw = envelope("message.delivered", data)
    assert await dispatch(app, platform, raw)
    assert not await dispatch(app, platform, raw)
    await dispatch(app, platform, envelope("message.delivered", data))
    await dispatch(app, platform, envelope("message.failed", data))
    delivered = await read()
    assert delivered["delivery"] == {"state": "delivered", "reminder": False}
    assert delivered["status"] == "sent" and delivered["opened_at"] is None
    assert sum(event["event"] == "delivered" for event in delivered["history"]) == 1
    async with system_session(app.state.sessionmaker) as db:
        row = (await db.scalars(select(Invitation))).one()
        row.history = [
            *row.history,
            {"event": "reminder", "_message_id": "msg_new", "delivery": "queued"},
        ]
    await dispatch(app, platform, envelope("message.failed", data))
    assert (await read())["delivery"]["state"] == "queued"
    await dispatch(app, platform, envelope("message.failed", {**data, "message_id": "msg_new"}))
    final = await read()
    assert final["status"] == "sent" and final["delivery"] == {"state": "failed", "reminder": True}
    assert len(platform.messages) == 1


async def test_user_erasure_ignores_unaddressed_requests_and_removes_only_that_account(
    app: Any, platform: Any
) -> None:
    from tavan_api.models.attempts import UserSettings

    async with system_session(app.state.sessionmaker) as db:
        for user in ("usr_1", "usr_2"):
            db.add(UserSettings(user_id=user, tenant_id="personal:" + user))
    subject = {"user_id": "usr_1"}
    for bad, products in (("wrong/id", ["tavan"]), ("dsrr_example", [])):
        await dispatch(
            app,
            platform,
            envelope(
                "dsr.requested",
                {
                    "kind": "delete",
                    "dsr_id": bad,
                    "subject": subject,
                    "products": products,
                },
            ),
        )
    async with system_session(app.state.sessionmaker) as db:
        assert set(await db.scalars(select(UserSettings.user_id))) == {"usr_1", "usr_2"}
    assert not platform.dsr_results
    raw = dumps(
        make_event(type="core.user.deleted", source="resana/core", subject="usr_1", data=subject)
    )
    assert await dispatch(app, platform, raw)
    assert not await dispatch(app, platform, raw)
    async with system_session(app.state.sessionmaker) as db:
        assert set(await db.scalars(select(UserSettings.user_id))) == {"usr_2"}


async def test_closed_org_cancels_invitation_and_public_link_without_a_new_send(
    app: Any, platform: Any, as_user: Any, client: AsyncClient, library: dict[str, int]
) -> None:
    from tavan_api.models.hiring import PublicLink

    assessment = await make_assessment(client, as_user, ["excel-basic"])
    await invite(
        client, assessment["id"], [{"name": "Demo", "email": "demo@example.test"}], channel="email"
    )
    await ok(
        await client.post(
            f"/v1/assessments/{assessment['id']}/public-links",
            json={"max_attempts": 2, "label": "link"},
        ),
        201,
    )
    raw = dumps(
        make_event(
            type="core.org.closed",
            source="resana/core",
            subject=ORG,
            data={"org_id": ORG},
            tenant_id=ORG,
        )
    )
    assert await dispatch(app, platform, raw)
    assert not await dispatch(app, platform, raw)
    async with system_session(app.state.sessionmaker) as db:
        assert (await db.scalars(select(Invitation.status))).one() == "cancelled"
        assert (await db.scalars(select(PublicLink.status))).one() == "closed"
    assert len(platform.messages) == 1


async def test_org_usage_reads_current_limits_instead_of_notification_payload(
    app: Any,
    platform: Any,
    as_user: Any,
    client: AsyncClient,
) -> None:
    as_user("usr_admin")
    raw = envelope("entitlement.changed", {"plan": "never-trust-event-plan"})
    with capture_logs() as messages:
        assert await dispatch(app, platform, raw)
        assert not await dispatch(app, platform, raw)
        await dispatch(app, platform, envelope("entitlement.changed", {"product": "tik"}))
    assert sum(log["event"] == "entitlement_changed" for log in messages) == 1
    platform.plans[ORG] = platform.plans[ORG].model_copy(
        update={"plan": "live_test", "limits": {"org_items": 91}}
    )
    usage = await ok(await client.get("/v1/org/usage"))
    assert usage["plan"] == "live_test"
    assert usage["quotas"]["org_items"]["limit"] == 91
