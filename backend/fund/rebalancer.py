"""Execute fund allocation weights on the stock broker (Alpaca et al.).

Sells names not in target (or overweight), then buys underweight — full redesign
of the live book to match research weights. Source of truth = broker positions.
Uses dollar/notional targets to avoid integer-share truncation on small books.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Any, Optional

from .config import FUND_DRIFT_BAND

logger = logging.getLogger("moonshotx.fund.rebalancer")

MIN_NOTIONAL = 25.0  # skip dust


def _drift_exceeds(current_val: float, target_val: float, band: float) -> bool:
    """True when relative value drift exceeds band or position should open/close."""
    if target_val < MIN_NOTIONAL:
        return current_val >= MIN_NOTIONAL
    if current_val < MIN_NOTIONAL:
        return target_val >= MIN_NOTIONAL
    if target_val <= 0:
        return current_val >= MIN_NOTIONAL
    return abs(current_val - target_val) / target_val > band


def plan_targets(
    weights: dict[str, float],
    portfolio_value: float,
    prices: dict[str, float],
    current_qty: dict[str, float],
    *,
    invested_budget_pct: float = 0.95,
    drift_band: float = FUND_DRIFT_BAND,
) -> list[dict]:
    """Pure planner: return ordered sell-then-buy actions (notional or qty).

    weights may include CASH (ignored for targets). current_qty values may be fractional.
    """
    budget = max(0.0, float(portfolio_value) * float(invested_budget_pct))
    target_notional: dict[str, float] = {}
    for sym, w in (weights or {}).items():
        if not sym or sym.upper() == "CASH":
            continue
        sym = sym.upper()
        try:
            ww = float(w)
        except (TypeError, ValueError):
            continue
        if ww <= 0:
            continue
        px = float(prices.get(sym) or 0)
        if px <= 0:
            continue
        notional = budget * ww
        if notional >= MIN_NOTIONAL:
            target_notional[sym] = notional

    current_val: dict[str, float] = {}
    for sym, qty in (current_qty or {}).items():
        sym = sym.upper()
        px = float(prices.get(sym) or 0)
        if px > 0:
            current_val[sym] = abs(float(qty or 0)) * px

    actions: list[dict] = []

    # Close / reduce first
    for sym in sorted(set(current_qty) | set(current_val)):
        sym = sym.upper()
        have_qty = abs(float(current_qty.get(sym, 0) or 0))
        if have_qty <= 0:
            continue
        cur = current_val.get(sym, 0.0)
        tgt = target_notional.get(sym, 0.0)
        if tgt < MIN_NOTIONAL:
            if cur >= MIN_NOTIONAL or have_qty > 0:
                actions.append({
                    "symbol": sym, "side": "sell", "qty": have_qty,
                    "reason": "not_in_target",
                })
        elif cur > tgt and _drift_exceeds(cur, tgt, drift_band):
            excess = round(cur - tgt, 2)
            if excess >= MIN_NOTIONAL:
                actions.append({
                    "symbol": sym, "side": "sell", "notional": excess,
                    "reason": "overweight",
                })

    for sym, tgt in sorted(target_notional.items()):
        cur = current_val.get(sym, 0.0)
        if cur < tgt and _drift_exceeds(cur, tgt, drift_band):
            deficit = round(tgt - cur, 2)
            if deficit >= MIN_NOTIONAL:
                actions.append({
                    "symbol": sym, "side": "buy", "notional": deficit,
                    "reason": "underweight",
                })

    return actions


async def _price(broker, symbol: str) -> Optional[float]:
    try:
        if hasattr(broker, "get_latest_trade"):
            t = await broker.get_latest_trade(symbol)
            if t and float(t.get("p") or t.get("price") or 0) > 0:
                return float(t.get("p") or t["price"])
    except Exception:
        pass
    try:
        import yfinance as yf
        info = await asyncio.to_thread(lambda: yf.Ticker(symbol).fast_info)
        px = float(getattr(info, "last_price", None) or 0)
        return px if px > 0 else None
    except Exception:
        return None


async def _submit_action(broker, act: dict) -> dict:
    sym, side = act["symbol"], act["side"]
    if "notional" in act:
        notional = round(float(act["notional"]), 2)
        order = await broker.submit_market_order(sym, side=side, notional=notional)
    else:
        qty = act.get("qty")
        if qty is None:
            return {**act, "status": "skipped", "error": "no qty or notional"}
        order = await broker.submit_market_order(sym, int(qty) if float(qty) == int(qty) else qty, side)
    oid = (order or {}).get("id", "")
    return {**act, "status": "submitted" if order else "failed", "order_id": oid}


async def rebalance_to_weights(
    broker,
    db,
    weights: dict[str, float],
    portfolio_value: float,
    *,
    run_id: str = "",
    invested_budget_pct: float = 0.95,
    force_cash: bool = False,
    dry_run: bool = False,
    drift_band: float = FUND_DRIFT_BAND,
) -> dict[str, Any]:
    """Rebalance live broker book to `weights`. Returns execution report."""
    ts = datetime.now(timezone.utc).isoformat()
    if portfolio_value <= 0:
        return {"ok": False, "status": "no_equity", "run_id": run_id, "ts": ts}

    try:
        clock = await broker.get_clock()
        if not clock.get("is_open") and not dry_run:
            doc = {
                "run_id": run_id,
                "status": "queued_market_closed",
                "weights": weights,
                "portfolio_value": portfolio_value,
                "ts": ts,
            }
            if db is not None:
                await db.fund_rebalances.insert_one({**doc, "pending": True})
            return {"ok": True, **doc}
    except Exception as exc:
        logger.warning("clock check failed: %s", exc)

    positions = await broker.get_positions()
    current_qty: dict[str, float] = {}
    for p in positions or []:
        sym = (p.get("symbol") or "").upper()
        if not sym:
            continue
        try:
            current_qty[sym] = abs(float(p.get("qty") or 0))
        except (TypeError, ValueError):
            continue

    if force_cash:
        weights = {"CASH": 1.0}

    symbols = set(current_qty) | {
        s.upper() for s in (weights or {}) if s and s.upper() != "CASH"
    }
    prices: dict[str, float] = {}
    for sym in symbols:
        px = await _price(broker, sym)
        if px:
            prices[sym] = px

    actions = plan_targets(
        weights, portfolio_value, prices, current_qty,
        invested_budget_pct=0.0 if force_cash else invested_budget_pct,
        drift_band=drift_band,
    )

    orders: list[dict] = []
    if dry_run:
        return {
            "ok": True,
            "status": "dry_run",
            "run_id": run_id,
            "actions": actions,
            "targets_planned": len(actions),
            "ts": ts,
        }

    for act in actions:
        try:
            if act["side"] == "sell" and "qty" in act and hasattr(broker, "partial_close"):
                sym, qty = act["symbol"], act["qty"]
                order = await broker.partial_close(sym, qty, side="sell")
                oid = (order or {}).get("id", "")
                orders.append({**act, "status": "submitted" if order else "failed", "order_id": oid})
            else:
                orders.append(await _submit_action(broker, act))
            if orders[-1].get("status") != "submitted":
                logger.error("fund order failed %s", act)
        except Exception as exc:
            logger.error("fund order error %s: %s", act, exc)
            orders.append({**act, "status": "error", "error": str(exc)})

    report = {
        "ok": True,
        "status": "executed",
        "run_id": run_id,
        "portfolio_value": round(portfolio_value, 2),
        "weights": weights,
        "orders": orders,
        "orders_executed": sum(1 for o in orders if o.get("status") == "submitted"),
        "ts": ts,
    }
    if db is not None:
        try:
            await db.fund_rebalances.insert_one({**report, "pending": False})
            if run_id:
                await db.fund_allocations.update_one(
                    {"run_id": run_id},
                    {"$set": {"status": "executed", "executed_at": ts, "execution": {
                        "orders_executed": report["orders_executed"],
                    }}},
                )
                await db.fund_runs.update_one(
                    {"run_id": run_id},
                    {"$set": {"status": "executed", "executed_at": ts}},
                )
        except Exception as exc:
            logger.error("persist rebalance failed: %s", exc)
            report["persist_error"] = str(exc)

    logger.info(
        "[FUND] Rebalance run=%s orders=%s/%s",
        run_id, report["orders_executed"], len(orders),
    )
    return report


async def drain_queued_rebalances(broker, db, portfolio_value: float) -> dict | None:
    """Execute oldest pending rebalance when market is open."""
    if db is None:
        return None
    try:
        clock = await broker.get_clock()
        if not clock.get("is_open"):
            return None
        doc = await db.fund_rebalances.find_one(
            {"pending": True}, sort=[("ts", 1)]
        )
        if not doc:
            return None
        weights = doc.get("weights") or {}
        run_id = doc.get("run_id") or ""
        await db.fund_rebalances.update_one(
            {"_id": doc["_id"]}, {"$set": {"pending": False, "drained_at": datetime.now(timezone.utc).isoformat()}}
        )
        return await rebalance_to_weights(
            broker, db, weights, portfolio_value, run_id=run_id,
        )
    except Exception as exc:
        logger.error("drain queued rebalance failed: %s", exc)
        return None
