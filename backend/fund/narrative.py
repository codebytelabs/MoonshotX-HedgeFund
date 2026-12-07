"""Narrative / innovation / partnership / relative-market scoring."""
from __future__ import annotations

import logging
from typing import Any, Callable, Optional

logger = logging.getLogger("moonshotx.fund.narrative")


def _clamp(x: float) -> float:
    return round(max(0.0, min(10.0, x)), 2)


def _heuristic(ticker: str, md: dict) -> dict[str, Any]:
    """Neutral defaults — do not drive composite via short-term momentum aliases."""
    news = int(md.get("news_count") or 0)
    vol = float(md.get("volatility") or 0.0)
    mcap = md.get("market_cap") or 0
    ret_12_1 = float(md.get("ret_12_1") or 0.0)
    ret_12m = float(md.get("ret_12m") or 0.0)

    # Neutral baseline; light news tilt only
    narrative = _clamp(5.0 + min(1.5, news / 12.0))
    relative_market = 5.0
    innovation = _clamp(5.0 + min(2.0, news / 10.0))
    partnerships = _clamp(5.5 + (0.8 if mcap and mcap > 50e9 else 0.0) + min(1.0, news / 20.0))

    if vol > 0.6:
        narrative = _clamp(narrative - 0.5)

    thesis = (
        f"{ticker}: quality-first sleeve candidate; "
        f"12-1={ret_12_1:+.1%} 12m={ret_12m:+.1%}, news={news} (heuristic)"
    )
    return {
        "narrative": narrative,
        "innovation": innovation,
        "partnerships": partnerships,
        "relative_market": relative_market,
        "thesis": thesis,
        "source": "heuristic_neutral",
    }


async def score_narrative(
    ticker: str,
    md: dict,
    llm_fn: Optional[Callable] = None,
) -> dict:
    """Score narrative factors 0–10. Uses llm_fn when provided, else neutral heuristics."""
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
