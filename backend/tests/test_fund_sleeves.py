"""Tests for multi-sleeve policy and allocation merge."""
from fund.sleeves import SLEEVES, all_universe_tickers, regime_scaled_budgets, passes_mcap_gate
from fund.allocator import allocate_multi_sleeve
from fund.scoring import sleeve_composite, composite_score


def test_four_sleeves_defined():
    assert set(SLEEVES) == {"core", "value", "disrupt", "discovery"}


def test_universe_union_broader_than_megacaps():
    u = all_universe_tickers()
    assert len(u) > 40
    assert "PLTR" in u or "SHOP" in u
    assert "UPST" in u or "CELH" in u


def test_fear_shrinks_risk_sleeves():
    n = regime_scaled_budgets("neutral")
    f = regime_scaled_budgets("fear")
    assert f["disrupt"] < n["disrupt"]
    assert f["discovery"] == 0.0
    assert f["core"] >= n["core"]


def test_mcap_gates():
    assert passes_mcap_gate(SLEEVES["discovery"], 1e9)
    assert not passes_mcap_gate(SLEEVES["discovery"], 50e9)
    assert passes_mcap_gate(SLEEVES["core"], 200e9)


def test_value_weights_prefer_fundamentals():
    scores = {k: 5.0 for k in SLEEVES["value"].factor_weights}
    scores["fundamentals_qoq"] = 10.0
    scores["innovation"] = 0.0
    v = sleeve_composite(scores, "value")
    d = sleeve_composite(scores, "disrupt")
    assert v > d


def test_allocate_multi_sleeve_merge():
    short = {
        "core": [{"ticker": "AAPL", "volatility": 0.2}, {"ticker": "MSFT", "volatility": 0.2}],
        "discovery": [{"ticker": "CELH", "volatility": 0.4}],
    }
    budgets = {"core": 0.5, "discovery": 0.1, "value": 0.0, "disrupt": 0.0}
    caps = {"core": 0.1, "discovery": 0.025, "value": 0.08, "disrupt": 0.04}
    w, detail = allocate_multi_sleeve(short, budgets, caps, returns_df=None)
    assert "CASH" in w
    assert w.get("AAPL", 0) > 0 or w.get("MSFT", 0) > 0
    assert detail["core"]["invested"] > 0
