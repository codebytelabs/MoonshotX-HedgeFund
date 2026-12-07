"""FundEngine — multi-sleeve research-to-portfolio pipeline."""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Callable, Optional

import pandas as pd

from .allocator import allocate_multi_sleeve
from .config import (
    DISABLE_INTRADAY,
    DISCOVERY_ENABLED,
    FUND_AUTONOMY,
    FUND_MODE,
    PRODUCT_NAME,
    REBALANCE_APPROVAL_REQUIRED,
)
from .fundamentals import score_fundamentals
from .ingest import fetch_universe
from .narrative import score_narrative
from .scoring import composite_score, rank_candidates
from .sleeves import (
    SLEEVES,
    all_universe_tickers,
    passes_mcap_gate,
    regime_scaled_budgets,
)

logger = logging.getLogger("moonshotx.fund.engine")


def _technical_score(md: dict) -> float:
    """12-1 momentum mapped to 0–10 with absolute-momentum gate."""
    ret_12_1 = float(md.get("ret_12_1") or md.get("ret_12m") or 0.0)
    ret_12m = float(md.get("ret_12m") or 0.0)
    vol = float(md.get("volatility") or 0.25)
    score = 5.0 + ret_12_1 * 18.0
    # Absolute momentum gate vs rough T-bill ~4%
    if ret_12m <= 0.04:
        score *= 0.55
    elif ret_12m <= 0:
        score *= 0.35
    if vol < 0.12:
        score -= 0.3
    elif 0.15 <= vol <= 0.40:
        score += 0.5
    elif vol > 0.70:
        score -= 1.0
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

    async def run_pipeline(
        self,
        tickers: list[str] | None = None,
        regime: str | None = None,
    ) -> dict:
        """
        Multi-sleeve pipeline: ingest union universe → score once →
        rank per sleeve with style weights → allocate budgets → merge book.
        """
        run_id = str(uuid.uuid4())
        ts = datetime.now(timezone.utc).isoformat()
        universe = tickers or all_universe_tickers()
        budgets = regime_scaled_budgets(regime)

        report: dict[str, Any] = {
            "run_id": run_id,
            "product": PRODUCT_NAME,
            "fund_mode": FUND_MODE,
            "disable_intraday": DISABLE_INTRADAY,
            "ts": ts,
            "universe": universe,
            "regime": regime or "neutral",
            "sleeve_budgets": budgets,
            "stages": {},
            "status": "running",
        }

        market = await fetch_universe(universe)
        report["stages"]["ingest"] = {"count": len(market), "tickers": [m["ticker"] for m in market]}
        by_ticker = {m["ticker"]: m for m in market}

        candidates: list[dict] = []
        for md in market:
            ticker = md["ticker"]
            narr = await score_narrative(ticker, md, llm_fn=self.llm_fn)
            fund = await score_fundamentals(ticker)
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
            candidates.append({
                "run_id": run_id,
                "ticker": ticker,
                "factor_scores": factor_scores,
                "composite": composite_score(factor_scores),
                "thesis": narr.get("thesis"),
                "price": md.get("price"),
                "market_cap": md.get("market_cap"),
                "ret_1m": md.get("ret_1m"),
                "ret_3m": md.get("ret_3m"),
                "ret_12m": md.get("ret_12m"),
                "ret_12_1": md.get("ret_12_1"),
                "volatility": md.get("volatility"),
                "sector": md.get("sector"),
                "narrative_source": narr.get("source"),
                "fundamentals_source": fund.get("source"),
                "proxy_note": fund.get("proxy_note"),
            })

        report["stages"]["score"] = {"candidates": len(candidates)}
        cand_by_t = {c["ticker"]: c for c in candidates}

        sleeve_shortlists: dict[str, list[dict]] = {}
        sleeve_rank_meta: dict[str, Any] = {}
        all_short: list[dict] = []
        seen_short: set[str] = set()

        for sid, spec in SLEEVES.items():
            if sid == "discovery" and (not DISCOVERY_ENABLED or spec.budget <= 0):
                sleeve_shortlists[sid] = []
                sleeve_rank_meta[sid] = {
                    "label": spec.label, "budget": 0, "floor": spec.floor,
                    "pool": 0, "shortlist": [], "count": 0,
                }
                continue
            pool: list[dict] = []
            for t in spec.universe:
                c = cand_by_t.get(t)
                if not c:
                    continue
                mcap = c.get("market_cap")
                if mcap is None and t in by_ticker:
                    mcap = by_ticker[t].get("market_cap")
                if not passes_mcap_gate(spec, float(mcap) if mcap else None):
                    continue
                # Quality gate for disrupt: skip weak fundamentals
                fq = float((c.get("factor_scores") or {}).get("fundamentals_qoq") or 5.0)
                if sid == "disrupt" and fq < 4.0:
                    continue
                pool.append(c)
            ranked = rank_candidates(
                pool, floor=spec.floor, sleeve_id=sid, max_names=spec.max_names,
            )
            # Stamp sleeve on each row (copy)
            stamped = [{**r, "sleeve": sid, "sleeve_label": spec.label} for r in ranked]
            sleeve_shortlists[sid] = stamped
            sleeve_rank_meta[sid] = {
                "label": spec.label,
                "budget": budgets.get(sid, spec.budget),
                "floor": spec.floor,
                "pool": len(pool),
                "shortlist": [r["ticker"] for r in stamped],
                "count": len(stamped),
            }
            for r in stamped:
                key = f"{r['ticker']}:{sid}"
                if key not in seen_short:
                    seen_short.add(key)
                    all_short.append(r)

        report["stages"]["rank"] = {"sleeves": sleeve_rank_meta}

        rdf = _returns_df_from_universe(market)
        max_name = {sid: s.max_name_pct for sid, s in SLEEVES.items()}
        weights, sleeve_detail = allocate_multi_sleeve(
            sleeve_shortlists, budgets, max_name, returns_df=rdf,
        )
        # Attach labels to detail
        for sid, d in sleeve_detail.items():
            d["label"] = SLEEVES[sid].label

        report["stages"]["allocate"] = {
            "weights": weights,
            "sleeves": sleeve_detail,
            "approval_required": REBALANCE_APPROVAL_REQUIRED,
        }

        report["candidates"] = candidates
        report["shortlist"] = all_short
        report["sleeves"] = sleeve_detail
        report["allocation"] = weights
        report["status"] = "pending_approval" if REBALANCE_APPROVAL_REQUIRED else "approved"
        report["approved"] = not REBALANCE_APPROVAL_REQUIRED

        if self.db is not None:
            try:
                run_doc = {
                    "run_id": run_id,
                    "product": PRODUCT_NAME,
                    "ts": ts,
                    "universe": universe,
                    "regime": regime or "neutral",
                    "sleeve_budgets": budgets,
                    "status": report["status"],
                    "approved": report["approved"],
                    "shortlist": [
                        {"ticker": c["ticker"], "sleeve": c.get("sleeve"), "composite": c.get("composite")}
                        for c in all_short
                    ],
                    "allocation": weights,
                    "sleeves": sleeve_detail,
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
                    "sleeves": sleeve_detail,
                    "sleeve_budgets": budgets,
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
        return await self.db.fund_runs.find_one({}, {"_id": 0}, sort=[("ts", -1)])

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
        return {
            "ok": True,
            "run_id": run_id,
            "status": "approved",
            "approved_at": ts,
            "autonomy": FUND_AUTONOMY,
        }

    async def get_allocation_weights(self, run_id: str | None = None) -> tuple[str, dict]:
        if self.db is None:
            return "", {}
        q: dict = {"run_id": run_id} if run_id else {}
        doc = await self.db.fund_allocations.find_one(q, {"_id": 0}, sort=[("ts", -1)])
        if not doc:
            return "", {}
        return doc.get("run_id") or "", doc.get("weights") or {}


async def run_weekly_pipeline(
    db,
    tickers: list[str] | None = None,
    llm_fn: Optional[Callable] = None,
) -> dict:
    engine = FundEngine(db, llm_fn=llm_fn)
    return await engine.run_pipeline(tickers)
