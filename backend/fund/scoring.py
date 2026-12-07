"""Composite factor scoring and candidate ranking."""
from __future__ import annotations

import statistics

from .config import COMPOSITE_FLOOR, FACTOR_WEIGHTS
from .sleeves import SLEEVES


def composite_score(factor_scores: dict, weights: dict | None = None) -> float:
    """Weighted sum of factor scores (0–10).

    Missing factors are skipped and remaining weights are renormalized
    so the result stays on a 0–10 scale.
    """
    wmap = weights or FACTOR_WEIGHTS
    total = 0.0
    weight_sum = 0.0
    for key, weight in wmap.items():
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


def sleeve_composite(factor_scores: dict, sleeve_id: str) -> float:
    spec = SLEEVES.get(sleeve_id)
    if not spec:
        return composite_score(factor_scores)
    return composite_score(factor_scores, spec.factor_weights)


def _zscore_map(values: list[float]) -> list[float]:
    if len(values) < 3:
        return values
    mean = statistics.mean(values)
    try:
        stdev = statistics.stdev(values)
    except statistics.StatisticsError:
        return values
    if stdev < 1e-9:
        return [5.0] * len(values)
    return [(v - mean) / stdev for v in values]


def _cross_sectional_composite(candidates: list[dict], sleeve_id: str | None) -> list[float]:
    """Z-score each factor cross-sectionally, map to 0–10, then composite."""
    weights = SLEEVES[sleeve_id].factor_weights if sleeve_id and sleeve_id in SLEEVES else FACTOR_WEIGHTS
    factor_keys = [k for k in weights if any(k in (c.get("factor_scores") or {}) for c in candidates)]
    if len(candidates) < 5 or not factor_keys:
        return [
            sleeve_composite(c.get("factor_scores") or {}, sleeve_id) if sleeve_id
            else composite_score(c.get("factor_scores") or {})
            for c in candidates
        ]

    zscored_rows: list[dict[str, float]] = [{} for _ in candidates]
    for fk in factor_keys:
        vals = []
        idx_map = []
        for i, c in enumerate(candidates):
            scores = c.get("factor_scores") or {}
            if fk in scores:
                try:
                    vals.append(float(scores[fk]))
                    idx_map.append(i)
                except (TypeError, ValueError):
                    pass
        zs = _zscore_map(vals)
        for j, i in enumerate(idx_map):
            # map z to 0–10: z=0 → 5, z=±2 → ~8/2
            zscored_rows[i][fk] = max(0.0, min(10.0, 5.0 + zs[j] * 1.5))

    comps = []
    for i, c in enumerate(candidates):
        base = c.get("factor_scores") or {}
        merged = {**base, **zscored_rows[i]}
        if sleeve_id:
            comps.append(sleeve_composite(merged, sleeve_id))
        else:
            comps.append(composite_score(merged))
    return comps


def rank_candidates(
    candidates: list[dict],
    floor: float = COMPOSITE_FLOOR,
    *,
    sleeve_id: str | None = None,
    max_names: int | None = None,
) -> list[dict]:
    """Attach composite, filter by floor (soft), sort descending. Uses cross-sectional z when enough names."""
    if not candidates:
        return []

    comps = _cross_sectional_composite(candidates, sleeve_id)
    ranked: list[dict] = []
    for c, comp in zip(candidates, comps):
        if c.get("composite") is not None and not sleeve_id:
            comp = float(c["composite"])
        row = {**c, "composite": float(comp), "sleeve": sleeve_id or c.get("sleeve")}
        effective_floor = floor * 0.85 if len(candidates) >= 5 else floor
        if row["composite"] >= effective_floor:
            ranked.append(row)
    ranked.sort(key=lambda x: x["composite"], reverse=True)
    if max_names is not None and max_names > 0:
        ranked = ranked[:max_names]
    return ranked
