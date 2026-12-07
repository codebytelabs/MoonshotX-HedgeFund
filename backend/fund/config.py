"""MoonshotX-HedgeFund configuration."""
import os

PRODUCT_NAME = "MoonshotX-HedgeFund"
FUND_MODE = os.environ.get("FUND_MODE", "true").lower() == "true"
DISABLE_INTRADAY = os.environ.get("DISABLE_INTRADAY", "true").lower() == "true"
# Fully autonomous: research → allocate → execute without human click.
# Override / halt still works via emergency halt API.
FUND_AUTONOMY = os.environ.get("FUND_AUTONOMY", "true").lower() == "true"
# When autonomy on, approval is not required (still can force-approve via API).
REBALANCE_APPROVAL_REQUIRED = (
    os.environ.get(
        "REBALANCE_APPROVAL_REQUIRED",
        "false" if FUND_AUTONOMY else "true",
    ).lower()
    == "true"
)
COMPOSITE_FLOOR = float(os.environ.get("FUND_COMPOSITE_FLOOR", "7.0"))
MAX_NAME_PCT = 0.20
MAX_THEME_PCT = 0.35
INVESTED_BUDGET_PCT = float(os.environ.get("FUND_INVESTED_BUDGET_PCT", "0.95"))
FUND_REBALANCE_DAYS = int(os.environ.get("FUND_REBALANCE_DAYS", "30"))
FUND_DRIFT_BAND = float(os.environ.get("FUND_DRIFT_BAND", "0.25"))
DISCOVERY_ENABLED = os.environ.get("DISCOVERY_ENABLED", "false").lower() == "true"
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
# Prefer multi-sleeve union via fund.sleeves.all_universe_tickers() in FundEngine.
