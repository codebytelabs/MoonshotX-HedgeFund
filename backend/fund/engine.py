"""FundEngine — 7-stage research-to-portfolio pipeline (intraday sunset)."""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Callable, Optional

import pandas as pd

from .allocator import allocate
from .config import (
    COMPOSITE_FLOOR,
    DISABLE_INTRADAY,
    FUND_MODE,
    PRODUCT_NAME,
    REBALANCE_APPROVAL_REQUIRED,
    SEED_UNIVERSE,
)
from .fundamentals import score_fundamentals
from .ingest import fetch_universe
from .narrative import score_narrative
from .scoring import composite_score, rank_candidates

logger = logging.getLogger("moonshotx.fund.engine")


def _technical_score(md: dict) -> float:
    """0–10 technical from momentum + vol (moderate vol preferred)."""
    ret_1m = float(md.get("ret_1m") or 0.0)
    ret_3m = float(md.get("ret_3m") or 0.0)
    vol = float(md.get("volatility") or 0.25)
    mom = 0.5 * ret_1m + 0.5 * ret_3m
    score = 5.0 + mom * 28.0
    # Prefer vol in ~15–40% annualized band
    if vol < 0.12:
        score -= 0.5
    elif 0.15 <= vol <= 0.40:
        score += 0.8
    elif vol > 0.70:
        score -= 1.5
    return round(max(0.0, min(10.0, score)), 2)


def _returns_df_from_universe(rows: list[dict]) -> pd.DataFrame | None:
    series = {}
    for r in rows:
        closes = r.get("closes") or []
        if len(closes) < 10:
            continue
        s = pd.Series(closes, dtype=float)
        series[r["ticker"]] = s.pct_change().dropna().reset_index(drop=True)
    if not series:
        return None
    return pd.DataFrame(series)


class FundEngine:
    def __init__(self, db, data_broker=None, llm_fn: Optional[Callable] = None):
        self.db = db
        self.data_broker = data_broker
        self.llm_fn = llm_fn

    async def run_pipeline(self, tickers: list[str] | None = None) -> dict:
        """
        Stages 1–6: ingest → narrative → fundamentals → technical → rank → allocate.
        Persists fund_runs, fund_candidates, fund_allocations (pending approval).
        """
        run_id = str(uuid.uuid4())
        ts = datetime.now(timezone.utc).isoformat()
        universe = tickers or list(SEED_UNIVERSE)

        report: dict[str, Any] = {
            "run_id": run_id,
            "product": PRODUCT_NAME,
            "fund_mode": FUND_MODE,
            "disable_intraday": DISABLE_INTRADAY,
            "ts": ts,
            "universe": universe,
            "stages": {},
            "status": "running",
        }

        # Stage 1 — ingest
        market = await fetch_universe(universe)
        report["stages"]["ingest"] = {"count": len(market), "tickers": [m["ticker"] for m in market]}

        candidates: list[dict] = []
        for md in market:
            ticker = md["ticker"]
            # Stage 2 — narrative
            narr = await score_narrative(ticker, md, llm_fn=self.llm_fn)
            # Stage 3 — fundamentals
            fund = await score_fundamentals(ticker)
            # Stage 4 — technical
            tech = _technical_score(md)
            factor_scores = {
                "narrative": narr["narrative"],
                "innovation": narr["innovation"],
                "partnerships": narr["partnerships"],
                "relative_market": narr["relative_market"],
                "fundamentals_qoq": fund["fundamentals_qoq"],
                "insider": fund["insider"],
                "institutional_political": fund["institutional_political"],
                "technical": tech,
            }
            comp = composite_score(factor_scores)
            candidates.append({
                "run_id": run_id,
                "ticker": ticker,
                "factor_scores": factor_scores,
                "composite": comp,
                "thesis": narr.get("thesis"),
                "price": md.get("price"),
                "market_cap": md.get("market_cap"),
                "ret_1m": md.get("ret_1m"),
                "ret_3m": md.get("ret_3m"),
                "volatility": md.get("volatility"),
                "sector": md.get("sector"),
                "narrative_source": narr.get("source"),
                "fundamentals_source": fund.get("source"),
                "proxy_note": fund.get("proxy_note"),
            })

        report["stages"]["score"] = {"candidates": len(candidates)}

        # Stage 5 — rank
        shortlist = rank_candidates(candidates, floor=COMPOSITE_FLOOR)
        report["stages"]["rank"] = {
            "floor": COMPOSITE_FLOOR,
            "shortlist": [c["ticker"] for c in shortlist],
            "count": len(shortlist),
        }

        # Stage 6 — allocate
        rdf = _returns_df_from_universe(market)
        weights = allocate(shortlist, returns_df=rdf)
        report["stages"]["allocate"] = {
            "weights": weights,
            "approval_required": REBALANCE_APPROVAL_REQUIRED,
        }

        report["candidates"] = candidates
        report["shortlist"] = shortlist
        report["allocation"] = weights
        report["status"] = "pending_approval" if REBALANCE_APPROVAL_REQUIRED else "approved"
        report["approved"] = not REBALANCE_APPROVAL_REQUIRED

        # Persist
        if self.db is not None:
            try:
                run_doc = {
                    "run_id": run_id,
                    "product": PRODUCT_NAME,
                    "ts": ts,
                    "universe": universe,
                    "status": report["status"],
                    "approved": report["approved"],
                    "shortlist": [c["ticker"] for c in shortlist],
                    "allocation": weights,
                    "stages": report["stages"],
                }
                await self.db.fund_runs.insert_one(run_doc)
                if candidates:
                    await self.db.fund_candidates.insert_many(
                        [{**c, "ts": ts} for c in candidates]
                    )
                await self.db.fund_allocations.insert_one({
                    "run_id": run_id,
                    "ts": ts,
                    "weights": weights,
                    "status": "pending" if REBALANCE_APPROVAL_REQUIRED else "approved",
                    "approved": report["approved"],
                })
            except Exception as exc:
                logger.error("fund persist failed: %s", exc)
                report["persist_error"] = str(exc)

        return report

    async def get_latest_run(self) -> dict | None:
        if self.db is None:
            return None
        doc = await self.db.fund_runs.find_one(
            {}, {"_id": 0}, sort=[("ts", -1)]
        )
        return doc

    async def approve_allocation(self, run_id: str) -> dict:
        if self.db is None:
            return {"ok": False, "error": "no db"}
        ts = datetime.now(timezone.utc).isoformat()
        run_res = await self.db.fund_runs.update_one(
            {"run_id": run_id},
            {"$set": {"status": "approved", "approved": True, "approved_at": ts}},
        )
        alloc_res = await self.db.fund_allocations.update_one(
            {"run_id": run_id},
            {"$set": {"status": "approved", "approved": True, "approved_at": ts}},
        )
        if run_res.matched_count == 0 and alloc_res.matched_count == 0:
            return {"ok": False, "error": "run_id not found", "run_id": run_id}
        return {"ok": True, "run_id": run_id, "status": "approved", "approved_at": ts}


async def run_weekly_pipeline(
    db,
    tickers: list[str] | None = None,
    llm_fn: Optional[Callable] = None,
) -> dict:
    """Convenience entrypoint for cron / weekly research cycle."""
    engine = FundEngine(db, llm_fn=llm_fn)
    return await engine.run_pipeline(tickers)
