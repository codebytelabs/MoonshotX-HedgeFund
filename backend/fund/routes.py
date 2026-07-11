"""FastAPI routes for MoonshotX-HedgeFund. Wire with:
    from fund.routes import router as fund_router
    app.include_router(fund_router)
"""
from __future__ import annotations

import logging
from typing import List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .config import COMPOSITE_FLOOR, DISABLE_INTRADAY, FUND_MODE, PRODUCT_NAME, REBALANCE_APPROVAL_REQUIRED
from .engine import FundEngine
from .monitor import check_thesis_decay

logger = logging.getLogger("moonshotx.fund.routes")

router = APIRouter(prefix="/fund", tags=["fund"])


def _db():
    from server import db
    return db


def _engine() -> FundEngine:
    return FundEngine(_db())


class PipelineRunBody(BaseModel):
    tickers: Optional[List[str]] = Field(default=None, description="Optional universe override")


class ApproveBody(BaseModel):
    run_id: str


@router.get("/status")
async def fund_status():
    return {
        "product": PRODUCT_NAME,
        "fund_mode": FUND_MODE,
        "disable_intraday": DISABLE_INTRADAY,
        "composite_floor": COMPOSITE_FLOOR,
        "rebalance_approval_required": REBALANCE_APPROVAL_REQUIRED,
        "ok": True,
    }


@router.post("/pipeline/run")
async def pipeline_run(body: PipelineRunBody | None = None):
    tickers = body.tickers if body else None
    try:
        report = await _engine().run_pipeline(tickers)
        # Strip heavy closes if any leaked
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
            "candidate_count": len(report.get("candidates") or []),
            "persist_error": report.get("persist_error"),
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
    return result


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
        # Rescore latest shortlist / approved allocation names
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
