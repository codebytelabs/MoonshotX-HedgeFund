"""Thesis-decay monitoring for open fund positions."""
from __future__ import annotations

import logging
from typing import Any

from .narrative import score_narrative
from .fundamentals import score_fundamentals
from .scoring import composite_score

logger = logging.getLogger("moonshotx.fund.monitor")

DECAY_THRESHOLD = 1.5


def _technical_from_pos(pos: dict) -> float:
    """Reuse stored technical or neutral."""
    scores = pos.get("factor_scores") or {}
    if "technical" in scores:
        try:
            return float(scores["technical"])
        except (TypeError, ValueError):
            pass
    return 5.0


async def check_thesis_decay(db, positions: list) -> list[dict]:
    """
    Rescore each position and flag when composite drops >1.5 vs stored thesis score.

    `positions` items should include ticker and stored factor_scores / composite / thesis.
    Fresh scores are computed via narrative + fundamentals heuristics.
    Flags are also written to db.fund_monitor_flags when db is provided.
    """
    flags: list[dict] = []
    for pos in positions or []:
        ticker = (pos.get("ticker") or "").upper()
        if not ticker:
            continue
        stored = float(pos.get("composite") or pos.get("thesis_score") or 0.0)
        if stored <= 0 and pos.get("factor_scores"):
            stored = composite_score(pos["factor_scores"])

        md = {
            "ticker": ticker,
            "ret_1m": pos.get("ret_1m", 0.0),
            "ret_3m": pos.get("ret_3m", 0.0),
            "volatility": pos.get("volatility", 0.2),
            "news_count": pos.get("news_count", 0),
            "market_cap": pos.get("market_cap"),
        }
        # Prefer live md from pos.market_data if present
        if isinstance(pos.get("market_data"), dict):
            md.update(pos["market_data"])

        try:
            narr = await score_narrative(ticker, md)
            fund = await score_fundamentals(ticker)
            fresh_scores = {
                "narrative": narr["narrative"],
                "innovation": narr["innovation"],
                "partnerships": narr["partnerships"],
                "relative_market": narr["relative_market"],
                "fundamentals_qoq": fund["fundamentals_qoq"],
                "insider": fund["insider"],
                "institutional_political": fund["institutional_political"],
                "technical": _technical_from_pos(pos),
            }
            fresh = composite_score(fresh_scores)
        except Exception as exc:
            logger.warning("rescore failed for %s: %s", ticker, exc)
            continue

        drop = stored - fresh
        if drop > DECAY_THRESHOLD:
            flag: dict[str, Any] = {
                "ticker": ticker,
                "stored_composite": round(stored, 4),
                "fresh_composite": round(fresh, 4),
                "drop": round(drop, 4),
                "threshold": DECAY_THRESHOLD,
                "thesis": pos.get("thesis") or narr.get("thesis"),
                "fresh_thesis": narr.get("thesis"),
                "severity": "thesis_decay",
            }
            flags.append(flag)

    if db is not None and flags:
        try:
            from datetime import datetime, timezone
            docs = [{**f, "ts": datetime.now(timezone.utc).isoformat()} for f in flags]
            await db.fund_monitor_flags.insert_many(docs)
        except Exception as exc:
            logger.warning("could not persist monitor flags: %s", exc)

    return flags
