"""Register the assessment prompts even when Core loads product manifests at boot."""

from importlib.resources import files
from typing import Any

import anyio
import structlog
import yaml

from tavan_api.errors import Problem
from tavan_api.platform import Platform

log = structlog.get_logger()
NAMES = ("draft-item", "grade-essay", "bias-lint", "suggest-components")


def definitions() -> dict[str, dict[str, Any]]:
    folder = files("tavan_api").joinpath("prompts")
    return {
        f"prompts/tavan/{name}": yaml.safe_load(
            folder.joinpath(f"{name}.yaml").read_text(encoding="utf-8")
        )
        for name in NAMES
    }


async def register_prompts(platform: Platform, *, attempts: int = 8, delay: float = 2) -> bool:
    """Retry only unsuccessful PUTs. Core versions prompts by their content."""
    pending = definitions()
    for attempt in range(attempts):
        for prompt_id in tuple(pending):
            try:
                await platform.ai_register_prompt(prompt_id=prompt_id, spec=pending[prompt_id])
            except Problem:
                log.warning(
                    "tavan_prompt_registration_failed", prompt_id=prompt_id, attempt=attempt + 1
                )
            else:
                del pending[prompt_id]
        if not pending:
            log.info("tavan_prompts_registered", count=len(NAMES))
            return True
        if attempt + 1 < attempts:
            await anyio.sleep(min(delay * 2**attempt, 30))
    log.error("tavan_prompts_unavailable", ids=list(pending))
    return False
