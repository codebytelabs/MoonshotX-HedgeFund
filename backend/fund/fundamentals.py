"""Fundamental / insider / institutional factor scoring."""
from __future__ import annotations

import asyncio
import logging
from typing import Any

logger = logging.getLogger("moonshotx.fund.fundamentals")

_HAS_EDGAR = False
try:
    import edgartools  # noqa: F401
    _HAS_EDGAR = True
except ImportError:
    try:
        import edgar  # noqa: F401 — some installs expose as edgar
        _HAS_EDGAR = True
    except ImportError:
        _HAS_EDGAR = False


def _clamp(x: float) -> float:
    return round(max(0.0, min(10.0, x)), 2)


def _yf_fundamentals(ticker: str) -> dict[str, Any]:
    """
    Score fundamentals_qoq, insider, institutional_political on 0–10.

    When edgartools is unavailable (typical), proxies are:
    - fundamentals_qoq: revenue/earnings growth + profit margins from yfinance info
    - insider: heldPercentInsiders (higher ownership ≈ stronger alignment proxy)
    - institutional_political: heldPercentInstitutions (ownership breadth proxy;
      NOT true political/13F flow — documented limitation)
    """
    try:
        import yfinance as yf
        info = yf.Ticker(ticker).info or {}
    except Exception as exc:
        logger.warning("yfinance fundamentals failed for %s: %s", ticker, exc)
        return {
            "fundamentals_qoq": 5.0,
            "insider": 5.0,
            "institutional_political": 5.0,
            "source": "stub",
            "proxy_note": "yfinance failed; neutral stubs",
        }

    rev_g = info.get("revenueGrowth")
    earn_g = info.get("earningsGrowth") or info.get("earningsQuarterlyGrowth")
    margin = info.get("profitMargins") or info.get("operatingMargins")
    pe = info.get("trailingPE") or info.get("forwardPE")

    fund = 5.0
    if rev_g is not None:
        fund += max(-2.5, min(2.5, float(rev_g) * 10))
    if earn_g is not None:
        fund += max(-2.0, min(2.0, float(earn_g) * 8))
    if margin is not None:
        fund += max(-1.0, min(1.5, float(margin) * 5))
    if pe is not None and pe > 0:
        # Mild mean-reversion on extreme PE
        if pe > 60:
            fund -= 0.5
        elif pe < 15:
            fund += 0.3

    insider_pct = info.get("heldPercentInsiders")
    inst_pct = info.get("heldPercentInstitutions")
    insider = 5.0 + (float(insider_pct) * 8 if insider_pct is not None else 0.0)
    # Cap influence of very high insider %
    insider = _clamp(insider)
    inst = 5.0 + (float(inst_pct) * 4 if inst_pct is not None else 0.0)

    return {
        "fundamentals_qoq": _clamp(fund),
        "insider": insider,
        "institutional_political": _clamp(inst),
        "source": "yfinance_proxy",
        "proxy_note": (
            "edgartools unavailable — using yfinance growth/margins for QoQ proxy; "
            "heldPercentInsiders for insider; heldPercentInstitutions for "
            "institutional_political (not true 13F/political flow)."
        ),
    }


def _edgar_fundamentals(ticker: str) -> dict[str, Any]:
    """Best-effort EDGAR path; falls back to yfinance proxies on any failure."""
    try:
        # edgartools API varies by version — keep resilient
        from edgar import Company  # type: ignore
        company = Company(ticker)
        # Soft signal: filing presence / recent activity
        filings = company.get_filings(form="10-Q")
        count = len(list(filings)[:8]) if filings is not None else 0
        base = _yf_fundamentals(ticker)
        bump = min(1.5, count * 0.15)
        base["fundamentals_qoq"] = _clamp(float(base["fundamentals_qoq"]) + bump)
        base["source"] = "edgar+yfinance"
        base["proxy_note"] = "EDGAR 10-Q count used as activity bump on yfinance base"
        return base
    except Exception as exc:
        logger.info("edgar path failed for %s (%s); using yfinance proxies", ticker, exc)
        return _yf_fundamentals(ticker)


async def score_fundamentals(ticker: str) -> dict:
    """
    Return fundamentals_qoq, insider, institutional_political scores (0–10).

    Prefer edgartools/edgar when installed. Otherwise yfinance info proxies:
    - fundamentals_qoq ← revenueGrowth / earningsGrowth / margins
    - insider ← heldPercentInsiders
    - institutional_political ← heldPercentInstitutions (ownership proxy only)
    """
    ticker = ticker.upper()
    fn = _edgar_fundamentals if _HAS_EDGAR else _yf_fundamentals
    return await asyncio.to_thread(fn, ticker)
