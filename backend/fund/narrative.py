"""Narrative / innovation / partnership / relative-market scoring."""
from __future__ import annotations

import logging
from typing import Any, Callable, Optional

logger = logging.getLogger("moonshotx.fund.narrative")


def _clamp(x: float) -> float:
    return round(max(0.0, min(10.0, x)), 2)


def _heuristic(ticker: str, md: dict) -> dict[str, Any]:
    ret_1m = float(md.get("ret_1m") or 0.0)
    ret_3m = float(md.get("ret_3m") or 0.0)
    news = int(md.get("news_count") or 0)
    vol = float(md.get("volatility") or 0.0)
    mcap = md.get("market_cap") or 0

    # Momentum → narrative / relative_market
    mom = 0.6 * ret_3m + 0.4 * ret_1m
    narrative = _clamp(5.0 + mom * 25.0 + min(2.0, news / 10.0))
    relative_market = _clamp(5.0 + mom * 30.0)

    # Innovation proxy: growth names + news intensity
    innovation = _clamp(5.0 + min(3.0, news / 8.0) + (1.5 if ret_3m > 0.1 else 0.0))
    # Partnerships proxy: large-cap + sector presence (weak heuristic)
    partnerships = _clamp(5.5 + (1.0 if mcap and mcap > 50e9 else 0.0) + min(1.5, news / 15.0))

    # Soft-penalize extreme vol for narrative quality
    if vol > 0.6:
        narrative = _clamp(narrative - 1.0)
        relative_market = _clamp(relative_market - 0.5)

    thesis = (
        f"{ticker}: {'momentum' if mom > 0.05 else 'mixed' if mom > -0.05 else 'weak'} "
        f"tape ({ret_1m:+.1%} 1m / {ret_3m:+.1%} 3m), news={news}"
    )
    return {
        "narrative": narrative,
        "innovation": innovation,
        "partnerships": partnerships,
        "relative_market": relative_market,
        "thesis": thesis,
        "source": "heuristic",
    }


async def score_narrative(
    ticker: str,
    md: dict,
    llm_fn: Optional[Callable] = None,
) -> dict:
    """Score narrative factors 0–10. Uses llm_fn when provided, else heuristics from md."""
    ticker = (ticker or md.get("ticker") or "").upper()
    if llm_fn is not None:
        try:
            result = llm_fn(ticker, md)
            if hasattr(result, "__await__"):
                result = await result
            if isinstance(result, dict) and "narrative" in result:
                out = {
                    "narrative": _clamp(float(result.get("narrative", 5))),
                    "innovation": _clamp(float(result.get("innovation", 5))),
                    "partnerships": _clamp(float(result.get("partnerships", 5))),
                    "relative_market": _clamp(float(result.get("relative_market", 5))),
                    "thesis": str(result.get("thesis") or f"{ticker}: LLM thesis"),
                    "source": "llm",
                }
                return out
        except Exception as exc:
            logger.warning("llm narrative failed for %s: %s — falling back", ticker, exc)
    return _heuristic(ticker, md)
