"""Universe market-data ingest via yfinance."""
from __future__ import annotations

import asyncio
import logging
from typing import Any

logger = logging.getLogger("moonshotx.fund.ingest")


def _fetch_one(ticker: str) -> dict[str, Any] | None:
    try:
        import yfinance as yf
    except ImportError:
        logger.warning("yfinance not installed")
        return None
    try:
        t = yf.Ticker(ticker)
        hist = t.history(period="14mo")
        if hist is None or hist.empty:
            return None
        close = hist["Close"].dropna()
        if len(close) < 5:
            return None
        price = float(close.iloc[-1])
        ret_1m = float(close.iloc[-1] / close.iloc[-22] - 1) if len(close) >= 22 else 0.0
        ret_3m = float(close.iloc[-1] / close.iloc[-66] - 1) if len(close) >= 66 else float(close.iloc[-1] / close.iloc[0] - 1)
        ret_12m = float(close.iloc[-1] / close.iloc[-252] - 1) if len(close) >= 252 else float(close.iloc[-1] / close.iloc[0] - 1)
        # 12-1 momentum: skip most recent month
        ret_12_1 = float(close.iloc[-22] / close.iloc[-252] - 1) if len(close) >= 252 else ret_12m
        daily = close.pct_change().dropna()
        vol = float(daily.std() * (252 ** 0.5)) if len(daily) > 5 else 0.0

        market_cap = None
        info: dict = {}
        try:
            info = t.info or {}
            market_cap = info.get("marketCap") or info.get("enterpriseValue")
        except Exception:
            info = {}

        news_count = 0
        try:
            news = getattr(t, "news", None) or []
            news_count = len(news) if isinstance(news, list) else 0
        except Exception:
            news_count = 0

        return {
            "ticker": ticker.upper(),
            "price": price,
            "market_cap": float(market_cap) if market_cap else None,
            "ret_1m": ret_1m,
            "ret_3m": ret_3m,
            "ret_12m": ret_12m,
            "ret_12_1": ret_12_1,
            "volatility": vol,
            "news_count": news_count,
            "sector": info.get("sector"),
            "industry": info.get("industry"),
            "closes": close.tail(252).tolist(),
        }
    except Exception as exc:
        logger.warning("ingest failed for %s: %s", ticker, exc)
        return None


async def fetch_universe(tickers: list[str]) -> list[dict]:
    """Pull price, market cap, 1m/3m return, volatility for each ticker.

    Runs yfinance in threads. Returns only successful rows; empty list on total failure.
    """
    if not tickers:
        return []
    tasks = [asyncio.to_thread(_fetch_one, t) for t in tickers]
    results = await asyncio.gather(*tasks, return_exceptions=True)
    out: list[dict] = []
    for r in results:
        if isinstance(r, Exception) or r is None:
            continue
        out.append(r)
    return out
