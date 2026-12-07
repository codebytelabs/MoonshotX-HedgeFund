"""Unit tests for fund rebalance planner."""
from fund.rebalancer import plan_targets, MIN_NOTIONAL


def test_plan_sells_extras_then_buys():
    weights = {"AAPL": 0.5, "MSFT": 0.45, "CASH": 0.05}
    prices = {"AAPL": 100.0, "MSFT": 100.0, "NVDA": 100.0}
    current = {"NVDA": 10.0, "AAPL": 2.0}
    # budget 0.95 * 10000 = 9500 → AAPL ~4750, MSFT ~4275
    actions = plan_targets(weights, 10_000, prices, current, invested_budget_pct=0.95, drift_band=0.01)
    sells = [a for a in actions if a["side"] == "sell"]
    buys = [a for a in actions if a["side"] == "buy"]
    assert any(a["symbol"] == "NVDA" and a.get("qty") == 10.0 for a in sells)
    assert any(a["symbol"] == "AAPL" and a["side"] == "buy" and "notional" in a for a in buys)
    assert any(a["symbol"] == "MSFT" and a["side"] == "buy" and "notional" in a for a in buys)


def test_plan_force_cash_via_zero_budget():
    actions = plan_targets(
        {"CASH": 1.0}, 10_000, {"AAPL": 100.0}, {"AAPL": 5.0}, invested_budget_pct=0.0
    )
    assert actions == [{"symbol": "AAPL", "side": "sell", "qty": 5.0, "reason": "not_in_target"}]


def test_plan_inside_drift_band_no_action():
    weights = {"AAPL": 1.0}
    # target = 9500; have 95 shares * $100 = $9500 → no drift
    actions = plan_targets(weights, 10_000, {"AAPL": 100.0}, {"AAPL": 95.0}, invested_budget_pct=0.95)
    assert actions == []


def test_five_k_book_expensive_megacap_gets_notional_buy():
    """$5k book, $900 price, ~$267 target MUST produce non-zero notional buy."""
    weights = {"NVDA": 0.0534}  # ~5.34% of invested budget
    prices = {"NVDA": 900.0}
    current = {}
    # budget = 5000 * 0.95 = 4750; target ≈ 253.65
    actions = plan_targets(weights, 5_000, prices, current, invested_budget_pct=0.95, drift_band=0.25)
    buys = [a for a in actions if a["side"] == "buy" and a["symbol"] == "NVDA"]
    assert len(buys) == 1
    assert buys[0]["notional"] >= MIN_NOTIONAL
    assert buys[0]["notional"] > 200  # not zeroed by int-share truncation


def test_small_drift_ignored():
    weights = {"AAPL": 0.5}
    prices = {"AAPL": 100.0}
    # target $4750, have $4500 (5.3% drift < 25% band)
    current = {"AAPL": 45.0}
    actions = plan_targets(weights, 10_000, prices, current, invested_budget_pct=0.95, drift_band=0.25)
    assert actions == []
