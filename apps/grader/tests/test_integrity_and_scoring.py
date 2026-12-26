"""Code similarity (winnowing), integrity signals and scoring: statistics and rules, no model anywhere (spec §7)."""

import numpy as np

from tavan_common.answers import canonical, numeric_correct, parse_number, short_answer_correct
from tavan_common.scoring import Scored, interval, level_for, near_cut, p_correct, score
from tavan_grader.calibration import fit_2pl, point_biserial
from tavan_grader.integrity import signals as integrity_signals
from tavan_grader.integrity.similarity import fingerprint, similarity

SOLUTION = """
def solve(values):
    total = 0
    for value in values:
        if value % 2 == 0:
            total += value
    return total

n = int(input())
numbers = [int(x) for x in input().split()]
print(solve(numbers))
"""
RENAMED = (
    SOLUTION.replace("solve", "compute")
    .replace("total", "acc")
    .replace("value", "item")
    .replace("numbers", "nums")
)
UNRELATED = """
import sys
from collections import Counter

def histogram(text):
    counts = Counter(word.lower() for word in text.split())
    return sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))

for word, count in histogram(sys.stdin.read())[:10]:
    print(f"{word}: {count}")
"""
STARTER = "import sys\n\ndef main():\n    data = sys.stdin.read().split()\n    # TODO\n    print()\n\nmain()\n"


class TestSimilarity:
    def test_identical_code_is_fully_similar(self) -> None:
        assert similarity(fingerprint(SOLUTION), fingerprint(SOLUTION)) == 1.0

    def test_renaming_identifiers_does_not_hide_a_copy(self) -> None:
        assert similarity(fingerprint(SOLUTION), fingerprint(RENAMED)) > 0.8

    def test_different_programs_are_not_similar(self) -> None:
        assert similarity(fingerprint(SOLUTION), fingerprint(UNRELATED)) < 0.3

    def test_the_starter_code_every_candidate_gets_is_not_counted(self) -> None:
        a = fingerprint(STARTER + "\nprint(1)\n", STARTER)
        b = fingerprint(STARTER + "\nprint(2)\n", STARTER)
        assert similarity(a, b) < 0.5

    def test_a_tiny_snippet_is_never_called_similar(self) -> None:
        assert similarity(fingerprint("print(1)"), fingerprint("print(1)")) == 0.0


class TestSignals:
    def test_a_large_paste_and_a_long_absence_become_flags_but_small_ones_do_not(self) -> None:
        flags, reasons = integrity_signals.evaluate(
            [
                {"kind": "paste", "value": 50, "at": "2026-11-01T06:31:00Z"},
                {"kind": "paste", "value": 900, "at": "2026-11-01T06:32:00Z", "item_id": "itm_1"},
                {"kind": "tab_hidden", "value": 5_000, "at": "2026-11-01T06:33:00Z"},
                {"kind": "tab_hidden", "value": 90_000, "at": "2026-11-01T06:34:00Z"},
            ]
        )
        assert [f["type"] for f in flags] == ["paste_large", "tab_away_long"]
        assert reasons == ["paste_large", "tab_away"]

    def test_nothing_to_report_is_clear(self) -> None:
        assert integrity_signals.evaluate([]) == ([], [])

    def test_the_summary_counts_every_signal(self) -> None:
        assert integrity_signals.summary(
            [{"kind": "paste"}, {"kind": "paste"}, {"kind": "blur"}]
        ) == {"paste": 2, "blur": 1}


class TestScoring:
    def test_an_uncalibrated_test_gets_the_raw_percentage_and_says_so(self) -> None:
        result = score(
            [
                Scored("a", 1.0, section="s"),
                Scored("b", 0.0, section="s"),
                Scored("c", 1.0, section="s"),
                Scored("d", 1.0, section="s"),
            ]
        )
        assert result.calibrated is False and round(result.scaled) == 75
        assert result.sections == {"s": 75.0}

    def test_excluded_items_do_not_count(self) -> None:
        result = score([Scored("a", 1.0), Scored("b", 0.0, excluded=True)])
        assert (
            result.scaled == 100.0
        )  # a reported item accepted by the team is removed from everyone's score

    def test_calibrated_items_give_a_higher_scaled_score_for_more_correct_answers(self) -> None:
        def items(k: int) -> list[Scored]:
            return [
                Scored(f"i{n}", 1.0 if n < k else 0.0, a=1.2, b=0.2 * (n - 4)) for n in range(10)
            ]

        low, high = score(items(2)), score(items(8))
        assert low.calibrated and high.calibrated and high.scaled > low.scaled
        assert high.sem > 0

    def test_levels_cut_score_band_and_the_irt_curve(self) -> None:
        levels = [
            {"level": "basic", "min": 40},
            {"level": "intermediate", "min": 60},
            {"level": "advanced", "min": 80},
        ]
        assert (
            level_for(39.9, levels) is None
            and level_for(40, levels) == "basic"
            and level_for(85, levels) == "advanced"
        )
        assert near_cut(57, 60) and not near_cut(
            50, 60
        )  # within ±5 of the cut score: always a person's review
        assert interval(50, 10) == (30.4, 69.6) and interval(99, 10) == (79.4, 100.0)
        assert abs(p_correct(0.0, 1.0, 0.0) - 0.5) < 1e-9


class TestAnswers:
    def test_persian_and_arabic_letters_digits_and_half_spaces_are_equivalent(self) -> None:
        assert canonical("می‌خواهم") == canonical("می خواهم") == canonical("میخواهم")
        assert canonical("كتاب") == canonical("کتاب") and canonical("يزد") == canonical("یزد")
        assert short_answer_correct("۱۲۵۰", {"accepted": ["1250"]})
        assert short_answer_correct("مالیات بر ارزش افزوده", {"accepted": ["مالیات‌بر ارزش‌افزوده"]})

    def test_numbers_in_every_iranian_way_of_writing_them(self) -> None:
        for raw in ("۱٬۲۵۰٫۵", "1,250.5", "۱۲۵۰/۵", "1250.5"):
            assert parse_number(raw) == 1250.5, raw
        assert parse_number("abc") is None and parse_number("12%") == 12.0
        assert numeric_correct(
            "۳٫۱۴", {"value": 3.14159, "tolerance": 0.01}
        ) and not numeric_correct("3.2", {"value": 3.14159, "tolerance": 0.01})
        assert numeric_correct("103", {"value": 100, "tolerance": 0.05, "relative": True})


class TestCalibration:
    def test_a_discriminating_item_has_a_high_point_biserial_and_the_fit_orders_difficulty(
        self,
    ) -> None:
        rng = np.random.default_rng(7)
        ability = rng.normal(size=400)
        difficulty = np.array([-1.0, 0.0, 1.0])
        matrix = (
            rng.random((400, 3)) < 1 / (1 + np.exp(-1.7 * (ability[:, None] - difficulty[None, :])))
        ).astype(float)
        params = fit_2pl(matrix)
        found = [round(p.b or 0.0, 1) for p in params]
        assert found == sorted(found)
        totals = matrix.sum(axis=1)
        together = point_biserial(matrix[:, 1], totals)
        assert together is not None
        assert together > 0.25
