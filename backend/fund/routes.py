"""FastAPI routes for MoonshotX-HedgeFund. Wire with:
    from fund.routes import router as fund_router
    app.include_router(fund_router)
"""
from __future__ import annotations

import logging
from typing import List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .config import (
    COMPOSITE_FLOOR,
    DISABLE_INTRADAY,
    DISCOVERY_ENABLED,
    FUND_AUTONOMY,
    FUND_DRIFT_BAND,
    FUND_MODE,
    FUND_REBALANCE_DAYS,
    INVESTED_BUDGET_PCT,
    PRODUCT_NAME,
    REBALANCE_APPROVAL_REQUIRED,
)
from .engine import FundEngine
from .monitor import check_thesis_decay
from .rebalancer import rebalance_to_weights
from .sleeves import SLEEVES, regime_scaled_budgets

logger = logging.getLogger("moonshotx.fund.routes")

router = APIRouter(prefix="/fund", tags=["fund"])


def _db():
    from server import db
    return db


def _engine() -> FundEngine:
    return FundEngine(_db())


def _broker_and_state():
    from server import get_components, state
    broker, *_rest = get_components()
    return broker, state


class PipelineRunBody(BaseModel):
    tickers: Optional[List[str]] = Field(default=None, description="Optional universe override")
    execute: bool = Field(default=False, description="If true (or FUND_AUTONOMY), execute after allocate")


class ApproveBody(BaseModel):
    run_id: str
    execute: bool = True


class ExecuteBody(BaseModel):
    run_id: Optional[str] = None
    dry_run: bool = False


@router.get("/status")
async def fund_status():
    discovery_budget = SLEEVES["discovery"].budget if DISCOVERY_ENABLED else 0.0
    return {
        "product": PRODUCT_NAME,
        "fund_mode": FUND_MODE,
        "disable_intraday": DISABLE_INTRADAY,
        "fund_autonomy": FUND_AUTONOMY,
        "composite_floor": COMPOSITE_FLOOR,
        "rebalance_approval_required": REBALANCE_APPROVAL_REQUIRED,
        "invested_budget_pct": INVESTED_BUDGET_PCT,
        "fund_rebalance_days": FUND_REBALANCE_DAYS,
        "fund_drift_band": FUND_DRIFT_BAND,
        "discovery_enabled": DISCOVERY_ENABLED,
        "discovery_budget": discovery_budget,
        "execution_mode": "monthly",
        "research_cadence": "daily",
        "sleeves": {
            sid: {
                "label": s.label,
                "budget": s.budget if sid != "discovery" or DISCOVERY_ENABLED else 0.0,
                "max_names": s.max_names,
                "max_name_pct": s.max_name_pct,
                "universe_size": len(s.universe),
            }
            for sid, s in SLEEVES.items()
        },
        "sleeve_budgets_neutral": regime_scaled_budgets("neutral"),
        "ok": True,
    }


async def _maybe_execute(run_id: str, weights: dict, *, dry_run: bool = False) -> dict:
    broker, state = _broker_and_state()
    if state.is_halted:
        return {"ok": False, "status": "halted", "run_id": run_id}
    acct = await broker.get_account()
    equity = float(acct.get("equity") or acct.get("portfolio_value") or 0)
    return await rebalance_to_weights(
        broker,
        _db(),
        weights,
        equity,
        run_id=run_id,
        invested_budget_pct=INVESTED_BUDGET_PCT,
        dry_run=dry_run,
    )


@router.post("/pipeline/run")
async def pipeline_run(body: PipelineRunBody | None = None):
    tickers = body.tickers if body else None
    do_exec = bool(body and body.execute) or (FUND_AUTONOMY and not REBALANCE_APPROVAL_REQUIRED)
    try:
        report = await _engine().run_pipeline(tickers)
        execution = None
        if do_exec and report.get("allocation"):
            if not report.get("approved") and not REBALANCE_APPROVAL_REQUIRED:
                await _engine().approve_allocation(report["run_id"])
            elif FUND_AUTONOMY and not report.get("approved"):
                await _engine().approve_allocation(report["run_id"])
            execution = await _maybe_execute(report["run_id"], report["allocation"])
        return {
            "run_id": report["run_id"],
            "status": report["status"],
            "approved": report.get("approved"),
            "stages": report.get("stages"),
            "shortlist": [
                {"ticker": c["ticker"], "composite": c["composite"], "thesis": c.get("thesis")}
                for c in report.get("shortlist", [])
            ],
            "allocation": report.get("allocation"),
            "sleeves": report.get("sleeves"),
            "sleeve_budgets": report.get("sleeve_budgets"),
            "candidate_count": len(report.get("candidates") or []),
            "persist_error": report.get("persist_error"),
            "execution": execution,
            "autonomy": FUND_AUTONOMY,
        }
    except Exception as exc:
        logger.exception("pipeline run failed")
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/pipeline/latest")
async def pipeline_latest():
    doc = await _engine().get_latest_run()
    if not doc:
        return {"run": None}
    return {"run": doc}


@router.get("/candidates")
async def get_candidates(run_id: Optional[str] = None, limit: int = 50):
    db = _db()
    q = {"run_id": run_id} if run_id else {}
    if run_id is None:
        latest = await db.fund_runs.find_one({}, {"run_id": 1}, sort=[("ts", -1)])
        if latest:
            q = {"run_id": latest["run_id"]}
    docs = await db.fund_candidates.find(q, {"_id": 0}).sort("composite", -1).limit(limit).to_list(limit)
    return {"candidates": docs, "count": len(docs)}


@router.get("/allocation")
async def get_allocation(run_id: Optional[str] = None):
    db = _db()
    q = {"run_id": run_id} if run_id else {}
    doc = await db.fund_allocations.find_one(q, {"_id": 0}, sort=[("ts", -1)])
    return {"allocation": doc}


@router.post("/allocation/approve")
async def approve_allocation(body: ApproveBody):
    result = await _engine().approve_allocation(body.run_id)
    if not result.get("ok"):
        raise HTTPException(status_code=404, detail=result.get("error", "not found"))
    execution = None
    if body.execute:
        run_id, weights = await _engine().get_allocation_weights(body.run_id)
        if weights:
            execution = await _maybe_execute(run_id or body.run_id, weights)
    return {**result, "execution": execution}


@router.post("/allocation/execute")
async def execute_allocation(body: ExecuteBody | None = None):
    """Force rebalance to latest (or given) allocation — override / catch-up."""
    body = body or ExecuteBody()
    run_id, weights = await _engine().get_allocation_weights(body.run_id)
    if not weights:
        raise HTTPException(status_code=404, detail="no allocation found")
    # Ensure approved stamp
    await _engine().approve_allocation(run_id)
    execution = await _maybe_execute(run_id, weights, dry_run=body.dry_run)
    return {"ok": True, "run_id": run_id, "execution": execution}


@router.get("/theses")
async def get_theses(run_id: Optional[str] = None, limit: int = 50):
    db = _db()
    q = {"run_id": run_id} if run_id else {}
    if run_id is None:
        latest = await db.fund_runs.find_one({}, {"run_id": 1}, sort=[("ts", -1)])
        if latest:
            q = {"run_id": latest["run_id"]}
    docs = await db.fund_candidates.find(
        q, {"_id": 0, "ticker": 1, "thesis": 1, "composite": 1, "factor_scores": 1, "run_id": 1}
    ).sort("composite", -1).limit(limit).to_list(limit)
    return {"theses": docs}


@router.get("/monitor/flags")
async def monitor_flags(limit: int = 50, rescore: bool = False):
    db = _db()
    if rescore:
        latest = await db.fund_runs.find_one({}, {"_id": 0}, sort=[("ts", -1)])
        positions = []
        if latest:
            cand = await db.fund_candidates.find(
                {"run_id": latest["run_id"], "ticker": {"$in": latest.get("shortlist") or []}},
                {"_id": 0},
            ).to_list(100)
            positions = cand
        flags = await check_thesis_decay(db, positions)
        return {"flags": flags, "rescored": True}
    docs = await db.fund_monitor_flags.find({}, {"_id": 0}).sort("ts", -1).limit(limit).to_list(limit)
    return {"flags": docs, "rescored": False}
