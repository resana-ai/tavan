"""Item statistics and 2PL IRT calibration (spec §4 "کالیبراسیون"; statistical and deterministic,
no language model). A pilot question with enough responses gets ``a`` (discrimination) and ``b``
(difficulty); the content team applies the proposal or retires a weak question."""

import math
from dataclasses import dataclass

import numpy as np

MIN_RESPONSES = 200
MIN_STAT_RESPONSES = 30
MIN_DISCRIMINATION = 0.5
MIN_POINT_BISERIAL = 0.15


@dataclass(frozen=True)
class ItemParams:
    a: float
    b: float
    n: int


def point_biserial(correct: np.ndarray, totals: np.ndarray) -> float | None:
    """Correlation of one item with the rest of the test (item removed from the total)."""
    rest = totals - correct
    if correct.std() == 0 or rest.std() == 0:
        return None
    return float(np.corrcoef(correct, rest)[0, 1])


def fit_2pl(matrix: np.ndarray, *, iterations: int = 40) -> list[ItemParams]:
    """Joint-likelihood 2PL on a persons × items 0/1 matrix (``nan`` = not presented).

    Alternates an EAP ability estimate per person with a regularised Newton step per item; fixes the
    scale by standardising the abilities each round. Plenty for ranking and screening pilot items;
    the content team still reviews every proposal.
    """
    n_people, n_items = matrix.shape
    seen = ~np.isnan(matrix)
    y = np.nan_to_num(matrix)
    theta = np.zeros(n_people)
    for p in range(n_people):
        row = y[p][seen[p]]
        theta[p] = math.log((row.sum() + 0.5) / (len(row) - row.sum() + 0.5)) if len(row) else 0.0
    theta = (theta - theta.mean()) / (theta.std() or 1.0)
    a = np.ones(n_items)
    b = np.zeros(n_items)
    grid = np.linspace(-4, 4, 41)
    prior = np.exp(-0.5 * grid**2)
    for _ in range(iterations):
        for j in range(n_items):  # item step: Newton on (a, b) with a weak prior
            mask = seen[:, j]
            if mask.sum() < 5:
                continue
            x, t = theta[mask], y[mask, j]
            for _ in range(3):
                z = 1.7 * a[j] * (x - b[j])
                p = np.clip(1 / (1 + np.exp(-z)), 1e-6, 1 - 1e-6)
                w = p * (1 - p)
                ga = np.sum((t - p) * 1.7 * (x - b[j])) - (a[j] - 1.0) * 0.5
                gb = np.sum((t - p) * -1.7 * a[j]) - b[j] * 0.1
                haa = -np.sum(w * (1.7 * (x - b[j])) ** 2) - 0.5
                hbb = -np.sum(w * (1.7 * a[j]) ** 2) - 0.1
                a[j] = float(np.clip(a[j] - ga / haa, 0.05, 4.0))
                b[j] = float(np.clip(b[j] - gb / hbb, -4.0, 4.0))
        for p in range(n_people):  # person step: EAP over the grid
            ll = np.log(prior).copy()
            for j in np.flatnonzero(seen[p]):
                pr = np.clip(1 / (1 + np.exp(-1.7 * a[j] * (grid - b[j]))), 1e-9, 1 - 1e-9)
                ll += y[p, j] * np.log(pr) + (1 - y[p, j]) * np.log(1 - pr)
            weights = np.exp(ll - ll.max())
            theta[p] = float((grid * weights).sum() / weights.sum())
        theta = (theta - theta.mean()) / (theta.std() or 1.0)
    return [ItemParams(float(a[j]), float(b[j]), int(seen[:, j].sum())) for j in range(n_items)]


def propose(params: ItemParams, discrimination: float | None) -> tuple[str, str]:
    """``("activate" | "retire", reason)`` for a calibrated pilot question."""
    if params.a < MIN_DISCRIMINATION:
        return "retire", f"low discrimination a={params.a:.2f}"
    if discrimination is not None and discrimination < MIN_POINT_BISERIAL:
        return "retire", f"low point-biserial r={discrimination:.2f}"
    if abs(params.b) > 3.0:
        return "retire", f"extreme difficulty b={params.b:.2f}"
    return "activate", "acceptable discrimination and difficulty"
