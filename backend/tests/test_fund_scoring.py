"""Unit tests for fund composite scoring and ranking."""
from fund.scoring import composite_score, rank_candidates
from fund.config import FACTOR_WEIGHTS


def _full_scores(val: float = 8.0) -> dict:
    return {k: val for k in FACTOR_WEIGHTS}


def test_composite_all_eights():
    assert composite_score(_full_scores(8.0)) == 8.0


def test_composite_weighted():
    scores = {k: 0.0 for k in FACTOR_WEIGHTS}
    scores["fundamentals_qoq"] = 10.0  # weight 0.16
    scores["narrative"] = 10.0  # weight 0.15
    # All others 0 → total = 1.0*0.16 + 1.0*0.15 wait scores are 10
    expected = 10.0 * (0.16 + 0.15)
    assert abs(composite_score(scores) - expected) < 1e-6


def test_composite_missing_renormalizes():
    # Only one factor present → should equal that factor's value after renormalize
    assert composite_score({"narrative": 7.0}) == 7.0


def test_composite_empty():
    assert composite_score({}) == 0.0


def test_composite_clamps():
    assert composite_score({"narrative": 15.0, **{k: 5.0 for k in FACTOR_WEIGHTS if k != "narrative"}}) <= 10.0


def test_rank_filters_floor():
    cands = [
        {"ticker": "A", "factor_scores": _full_scores(9.0)},
        {"ticker": "B", "factor_scores": _full_scores(5.0)},
        {"ticker": "C", "factor_scores": _full_scores(7.5)},
    ]
    ranked = rank_candidates(cands, floor=7.0)
    assert [c["ticker"] for c in ranked] == ["A", "C"]
    assert ranked[0]["composite"] >= ranked[1]["composite"]


def test_rank_uses_existing_composite():
    cands = [
        {"ticker": "X", "composite": 8.2, "factor_scores": _full_scores(1.0)},
        {"ticker": "Y", "composite": 6.0, "factor_scores": _full_scores(10.0)},
    ]
    ranked = rank_candidates(cands, floor=7.0)
    assert len(ranked) == 1
    assert ranked[0]["ticker"] == "X"
