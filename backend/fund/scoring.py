"""Composite factor scoring and candidate ranking."""
from __future__ import annotations

from .config import COMPOSITE_FLOOR, FACTOR_WEIGHTS


def composite_score(factor_scores: dict) -> float:
    """Weighted sum of factor scores (0–10) using FACTOR_WEIGHTS.

    Missing factors are skipped and remaining weights are renormalized
    so the result stays on a 0–10 scale.
    """
    total = 0.0
    weight_sum = 0.0
    for key, weight in FACTOR_WEIGHTS.items():
        if key not in factor_scores:
            continue
        try:
            val = float(factor_scores[key])
        except (TypeError, ValueError):
            continue
        total += weight * max(0.0, min(10.0, val))
        weight_sum += weight
    if weight_sum <= 0:
        return 0.0
    if abs(weight_sum - 1.0) < 1e-9:
        return round(total, 4)
    return round(total / weight_sum, 4)


def rank_candidates(candidates: list[dict], floor: float = COMPOSITE_FLOOR) -> list[dict]:
    """Attach composite, filter by floor, sort descending by composite."""
    ranked: list[dict] = []
    for c in candidates:
        scores = c.get("factor_scores") or c.get("scores") or {}
        if not isinstance(scores, dict):
            scores = {}
        comp = c.get("composite")
        if comp is None:
            # Also accept flat factor keys on the candidate itself
            flat = {k: c[k] for k in FACTOR_WEIGHTS if k in c}
            comp = composite_score(scores or flat)
        row = {**c, "composite": float(comp)}
        if row["composite"] >= floor:
            ranked.append(row)
    ranked.sort(key=lambda x: x["composite"], reverse=True)
    return ranked
