"""MoonshotX-HedgeFund configuration."""
import os

PRODUCT_NAME = "MoonshotX-HedgeFund"
FUND_MODE = os.environ.get("FUND_MODE", "true").lower() == "true"
DISABLE_INTRADAY = os.environ.get("DISABLE_INTRADAY", "true").lower() == "true"
COMPOSITE_FLOOR = float(os.environ.get("FUND_COMPOSITE_FLOOR", "7.0"))
MAX_NAME_PCT = 0.20
MAX_THEME_PCT = 0.35
REBALANCE_APPROVAL_REQUIRED = True
FACTOR_WEIGHTS = {
    "narrative": 0.15,
    "innovation": 0.12,
    "partnerships": 0.10,
    "relative_market": 0.13,
    "fundamentals_qoq": 0.16,
    "insider": 0.12,
    "institutional_political": 0.12,
    "technical": 0.10,
}

SEED_UNIVERSE = [
    "NVDA", "MSFT", "AAPL", "GOOGL", "META", "AMZN", "AVGO", "TSM", "ASML", "MU",
    "AMD", "JPM", "BRK-B", "UNH", "XOM", "LIN", "COST", "WMT", "SPY", "QQQ", "GLD", "TLT",
]
