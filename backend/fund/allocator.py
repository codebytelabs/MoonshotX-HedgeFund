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
) -> dict[str, float]:
    """
    Allocate weights across shortlist.

    Prefer PyPortfolioOpt HRP when returns_df is provided and package is installed;
    otherwise equal-risk inverse-vol. Caps each name at MAX_NAME_PCT.
    Without returns_df, scales invested weights by 0.5 (quarter-Kelly style).
    Weights sum to <= 1; CASH holds the remainder.
    """
    if not shortlist:
        return {"CASH": 1.0}

    tickers = [c["ticker"] for c in shortlist if c.get("ticker")]
    weights: dict[str, float] | None = None
    if returns_df is not None and not getattr(returns_df, "empty", True):
        weights = _hrp(returns_df, tickers)

    if weights is None:
        weights = _inverse_vol(shortlist, returns_df)

    return _cap_and_cash(weights)
