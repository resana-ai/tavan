"""JSON Schema of every event this product publishes (``contracts/events/``, attached to releases).

python -m tavan_api.events.catalog contracts/events
"""

import json
import sys
from pathlib import Path
from typing import Any

from tavan_common.events import EVENTS, EventData

__all__ = ["EVENTS", "main", "schema_for"]


EXAMPLES: dict[str, tuple[str, dict[str, Any]]] = {
    # type: (subject, data): whole events for the contract checker and for consumers' tests
    "tavan.attempt.completed": (
        "att_06H5K1T9N5VSXCJF1FGC03MRZ8",
        {
            "attempt_id": "att_06H5K1T9N5VSXCJF1FGC03MRZ8",
            "mode": "employer",
            "assessment_id": "asm_06H5K1T8ABCDEF1234567890AB",
            "invitation_id": "inv_06H5K1T8ABCDEF1234567890AB",
            "tenant_id": "org_06H5K1T89XR6BC74SQYE4K46W8",
            "external_ref": "kadr:app_01J9ZA7M",
            "completion": "submitted",
            "completed_at": "2026-12-09T06:39:28.169816Z",
        },
    ),
    "tavan.attempt.scored": (
        "att_06H5K1T9N5VSXCJF1FGC03MRZ8",
        {
            "attempt_id": "att_06H5K1T9N5VSXCJF1FGC03MRZ8",
            "mode": "employer",
            "tenant_id": "org_06H5K1T89XR6BC74SQYE4K46W8",
            "external_ref": "kadr:app_01J9ZA7M",
            "integrity_level": "clear",
            "human_review_pending": False,
            "revision": 1,
            "report_url": "https://tavan.resana.ai/org/attempts/att_06H5K1T9N5VSXCJF1FGC03MRZ8",
        },
    ),
    "tavan.badge.issued": (
        "usr_06H5K1T6XSTCNDJWAMJMK1TESR",
        {
            "badge_id": "bdg_06H5K1T9G1SEX5E6X6TY7NEGT8",
            "user_id": "usr_06H5K1T6XSTCNDJWAMJMK1TESR",
            "achievement_id": "ach_06H53PKJN5TA9DQ7T9RS87HNKM",
            "level": "intermediate",
            "visibility": "link",
            "verify_url": "https://tavan.resana.ai/b/bdg_06H5K1T9G1SEX5E6X6TY7NEGT8",
        },
    ),
    "tavan.badge.revoked": (
        "usr_06H5K1T6XSTCNDJWAMJMK1TESR",
        {
            "badge_id": "bdg_06H5K1T9G1SEX5E6X6TY7NEGT8",
            "user_id": "usr_06H5K1T6XSTCNDJWAMJMK1TESR",
            "reason_code": "holder_request",
            "revoked_at": "2026-12-09T06:39:28.169816Z",
        },
    ),
    "tavan.invitation.status_changed": (
        "inv_06H5K1T8ABCDEF1234567890AB",
        {
            "invitation_id": "inv_06H5K1T8ABCDEF1234567890AB",
            "assessment_id": "asm_06H5K1T8ABCDEF1234567890AB",
            "tenant_id": "org_06H5K1T89XR6BC74SQYE4K46W8",
            "external_ref": "kadr:app_01J9ZA7M",
            "status": "started",
            "changed_at": "2026-12-09T06:39:28.169816Z",
        },
    ),
}


def schema_for(event_type: str, model: type[EventData]) -> dict[str, Any]:
    """The whole CloudEvent: Core's envelope (``$ref``) with this event's type and data pinned, and one real example."""
    data = model.model_json_schema()
    data.pop("title", None)
    data["additionalProperties"] = False
    subject, example = EXAMPLES[event_type]
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": f"https://tavan.resana.ai/contracts/events/{event_type}.json",
        "title": event_type,
        "description": (model.__doc__ or "").strip(),
        "allOf": [{"$ref": "https://core.resana.ai/contracts/events/cloudevent.json"}],
        "properties": {"type": {"const": event_type}, "data": data},
        "examples": [
            {
                "specversion": "1.0",
                "id": "evt_06H5K1T9N5VSXCJF1FGC03MRZ8",
                "source": "https://tavan.resana.ai",
                "type": event_type,
                "subject": subject,
                "time": "2026-12-09T06:39:28.169816Z",
                "tenantid": example.get("tenant_id")
                or f"personal:{example.get('user_id', 'usr_06H5K1T6XSTCNDJWAMJMK1TESR')}",
                "datacontenttype": "application/json",
                "data": example,
            }
        ],
    }


def main(out_dir: str = "contracts/events") -> None:
    target = Path(out_dir)
    target.mkdir(parents=True, exist_ok=True)
    for stale in target.glob("*.json"):
        if stale.stem not in EVENTS:
            stale.unlink()
    for event_type, model in sorted(EVENTS.items()):
        schema = json.dumps(schema_for(event_type, model), indent=2, ensure_ascii=False)
        (target / f"{event_type}.json").write_text(schema + "\n")


if __name__ == "__main__":
    main(*sys.argv[1:])
