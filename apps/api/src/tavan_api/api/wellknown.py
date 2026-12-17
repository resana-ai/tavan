"""``/.well-known/did.json``: the ``did:web`` document of the issuer (outside ``/v1`` and ``/api``)."""

from typing import Any

from fastapi import APIRouter, Response

from tavan_api.badges.keys import did_document, issuer_key
from tavan_api.settings import get_settings

router = APIRouter(tags=["badges"])


@router.get("/.well-known/did.json", response_model=dict[str, Any])
async def did_json(response: Response) -> dict[str, Any]:
    """Public keys that verify every credential this issuer signed (``did:web``)."""
    response.headers["Cache-Control"] = "public, max-age=300"
    return did_document(issuer_key(), base_url=str(get_settings().public_url).rstrip("/"))
