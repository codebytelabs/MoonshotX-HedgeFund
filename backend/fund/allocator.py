"""Portfolio allocation — HRP when available, else inverse-vol."""
from __future__ import annotations

import logging
from typing import Optional

import pandas as pd

from .config import MAX_NAME_PCT

logger = logging.getLogger("moonshotx.fund.allocator")


def _cap_and_cash(weights: dict[str, float], max_name: float = MAX_NAME_PCT) -> dict[str, float]:
    """Cap single-name weight, renormalize invested book to sum <= 1, cash = remainder."""
    if not weights:
        return {"CASH": 1.0}
    capped = {k: min(max(0.0, float(v)), max_name) for k, v in weights.items() if k != "CASH"}
    invested = sum(capped.values())
    if invested > 1.0 and invested > 0:
        scale = 1.0 / invested
        capped = {k: v * scale for k, v in capped.items()}
        # Re-apply cap after scale if needed
        capped = {k: min(v, max_name) for k, v in capped.items()}
        invested = sum(capped.values())
        if invested > 1.0:
            capped = {k: v / invested for k, v in capped.items()}
            invested = 1.0
    cash = max(0.0, 1.0 - invested)
    out = {k: round(v, 6) for k, v in capped.items() if v > 1e-8}
    out["CASH"] = round(cash, 6)
    return out


def _inverse_vol(shortlist: list[dict], returns_df: Optional[pd.DataFrame]) -> dict[str, float]:
    tickers = [c["ticker"] for c in shortlist if c.get("ticker")]
    if not tickers:
        return {"CASH": 1.0}

    vols: dict[str, float] = {}
    if returns_df is not None and not returns_df.empty:
        for t in tickers:
            if t in returns_df.columns:
                s = returns_df[t].dropna()
                vols[t] = float(s.std()) if len(s) > 2 else 0.02
            else:
                vols[t] = 0.02
    else:
        for c in shortlist:
            t = c["ticker"]
            v = float(c.get("volatility") or 0.0)
            vols[t] = v if v > 1e-6 else 0.2

    inv = {t: 1.0 / max(v, 1e-4) for t, v in vols.items()}
    total = sum(inv.values()) or 1.0
    raw = {t: inv[t] / total for t in inv}
    # Quarter-Kelly style when no returns_df
    if returns_df is None or returns_df.empty:
        raw = {t: w * 0.5 for t, w in raw.items()}
    return raw


def _hrp(returns_df: pd.DataFrame, tickers: list[str]) -> dict[str, float] | None:
    try:
        from pypfopt import hierarchical_portfolio  # type: ignore
        cols = [t for t in tickers if t in returns_df.columns]
        if len(cols) < 2:
            return None
        sub = returns_df[cols].dropna(how="all").fillna(0.0)
        if len(sub) < 10:
            return None
        hrp = hierarchical_portfolio.HRPOpt(returns=sub)
        w = hrp.optimize()
        return {k: float(v) for k, v in dict(w).items()}
    except Exception as exc:
        logger.info("HRP unavailable/failed (%s); using inverse-vol", exc)
        return None


def allocate(
    shortlist: list[dict],
    returns_df: Optional[pd.DataFrame] = None,
    *,
    max_name: float = MAX_NAME_PCT,
    sleeve_budget: float = 1.0,
) -> dict[str, float]:
    """
    Allocate weights across shortlist.

    Prefer PyPortfolioOpt HRP when returns_df is provided and package is installed;
    otherwise equal-risk inverse-vol. Caps each name at max_name.
    Without returns_df, scales invested weights by 0.5 (quarter-Kelly style).
    Then scales invested portion by sleeve_budget. CASH = remainder of 1.0.
    """
    if not shortlist or sleeve_budget <= 0:
        return {"CASH": 1.0}

    tickers = [c["ticker"] for c in shortlist if c.get("ticker")]
    weights: dict[str, float] | None = None
    if returns_df is not None and not getattr(returns_df, "empty", True):
        weights = _hrp(returns_df, tickers)

    if weights is None:
        weights = _inverse_vol(shortlist, returns_df)

    invested = {k: float(v) for k, v in weights.items() if k != "CASH" and float(v) > 0}
    total = sum(invested.values()) or 1.0
    invested = {k: (v / total) * float(sleeve_budget) for k, v in invested.items()}
    return _cap_and_cash(invested, max_name=max_name)


def allocate_multi_sleeve(
    sleeve_shortlists: dict[str, list[dict]],
    sleeve_budgets: dict[str, float],
    sleeve_max_name: dict[str, float],
    returns_df: Optional[pd.DataFrame] = None,
) -> tuple[dict[str, float], dict[str, dict]]:
    """Allocate each sleeve independently, merge. Same ticker keeps max weight across sleeves.

    Returns (flat_weights_with_cash, per_sleeve_detail).
    """
    merged: dict[str, float] = {}
    detail: dict[str, dict] = {}
    for sid, shortlist in sleeve_shortlists.items():
        budget = float(sleeve_budgets.get(sid) or 0.0)
        max_name = float(sleeve_max_name.get(sid) or MAX_NAME_PCT)
        w = allocate(shortlist, returns_df, max_name=max_name, sleeve_budget=budget)
        sleeve_w = {k: v for k, v in w.items() if k != "CASH"}
        detail[sid] = {
            "budget": budget,
            "weights": sleeve_w,
            "names": list(sleeve_w.keys()),
            "invested": round(sum(sleeve_w.values()), 6),
        }
        for t, wt in sleeve_w.items():
            # Prefer higher conviction sleeve weight if ticker in multiple sleeves
            merged[t] = max(merged.get(t, 0.0), wt)

    # Global soft cap at 12% (core names)
    global_cap = 0.12
    for t in list(merged):
        if merged[t] > global_cap:
            merged[t] = global_cap
    invested = sum(merged.values())
    if invested > 0.98:
        scale = 0.98 / invested
        merged = {k: v * scale for k, v in merged.items()}
        invested = sum(merged.values())
    out = {k: round(v, 6) for k, v in merged.items() if v > 1e-8}
    out["CASH"] = round(max(0.0, 1.0 - invested), 6)
    return out, detail
