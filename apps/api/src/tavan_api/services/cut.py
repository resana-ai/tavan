"""How a library test's cut score came about, in plain words: the same sentence on the test page, the
result, the badge, the signed credential and in the assistant's answers.

A panel's work (``TestVersion.angoff``, written only by ``POST /ops/tests/{id}/cut-scores``) holds for
the version it judged. Every other cut is Tavan's starting value, and says so."""

from typing import Any

from tavan_api.models.content import TestVersion
from tavan_common.persian import to_persian_digits

START_FA = "نمره‌ی قبولی این آزمون مقدار اولیه‌ی توان است؛ هنوز کارشناس‌ها درباره‌اش نظر نداده‌اند."
START_EN = (
    "The cut score of this test is a starting value of Tavan. No expert panel has set it yet."
)


def cut_basis(version: TestVersion | None) -> dict[str, Any]:
    """``cut_basis`` is ``panel`` or ``start``; the notes are ready to show."""
    evidence = (version.angoff or {}) if version else {}
    size = evidence.get("panel_size")
    experts = evidence.get("experts")
    if (
        isinstance(size, int)
        and 5 <= size <= 30
        and isinstance(experts, list)
        and len(experts) == size
        and all(isinstance(name, str) and name.strip() for name in experts)
        and len({name.strip().casefold() for name in experts}) == size
    ):
        return {
            "cut_basis": "panel",
            "cut_note_fa": to_persian_digits(
                f"نمره‌ی قبولی را {size} کارشناس با روش Angoff تعیین کرده‌اند."
            ),
            "cut_note_en": f"A panel of {size} experts set the cut score with the Angoff method.",
        }
    return {"cut_basis": "start", "cut_note_fa": START_FA, "cut_note_en": START_EN}
