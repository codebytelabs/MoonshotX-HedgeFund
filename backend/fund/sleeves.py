"""Multi-sleeve portfolio policy — Core / Value / Disruptors / Discovery.

Budgets scaled for small long-only US equity books (~$3k–$50k), informed by
multi-strategy risk-budget practice: liquid core as ballast, smaller risk
sleeves for style diversification (not megacap-only).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

# Regime → multiply disrupt + discovery budgets (remainder to core/cash)
REGIME_RISK_SCALE = {
    "bull": 1.15,
    "neutral": 1.0,
    "choppy": 0.7,
    "fear": 0.4,
    "bear_mode": 0.25,
    "extreme_fear": 0.0,
}


@dataclass(frozen=True)
class SleeveSpec:
    id: str
    label: str
    budget: float          # fraction of invested book (pre-regime scale)
    max_names: int
    max_name_pct: float    # of *total* portfolio
    min_mcap: float        # USD
    max_mcap: Optional[float]
    floor: float           # composite floor
    factor_weights: dict[str, float]
    universe: tuple[str, ...]


# ── Universes (curated, liquid, style-distinct) ───────────────────────────────
CORE_UNIVERSE = (
    "NVDA", "MSFT", "AAPL", "GOOGL", "META", "AMZN", "AVGO", "JPM",
    "UNH", "XOM", "COST", "WMT", "SPY", "QQQ", "V", "MA", "LLY", "BRK-B",
)

VALUE_UNIVERSE = (
    "BRK-B", "JPM", "XOM", "CVX", "UNH", "JNJ", "PG", "KO", "PEP", "WMT",
    "COST", "HD", "CAT", "DE", "LMT", "RTX", "BAC", "WFC", "GS", "MS",
    "V", "MA", "AXP", "LIN", "ABBV", "MRK", "PFE", "T", "VZ", "CMCSA",
    "IBM", "CSCO", "INTC", "GE", "HON", "UPS", "FDX", "MO", "PM",
)

DISRUPT_UNIVERSE = (
    "TSLA", "PLTR", "SHOP", "SNOW", "CRWD", "PANW", "NET", "DDOG", "ZS",
    "ARM", "SMCI", "COIN", "HOOD", "UBER", "ABNB", "DASH", "RBLX", "PATH",
    "IONQ", "AI", "MDB", "HUBS", "TEAM", "NOW", "CRM", "ADBE", "MRNA",
    "ISRG", "VRTX", "ENPH", "FSLR", "CEG", "VST", "RKLB", "SOFI",
)

DISCOVERY_UNIVERSE = (
    "UPST", "AFRM", "BILL", "TOST", "DUOL", "APP", "CELH", "CAVA", "HIMS",
    "OSCR", "ASTS", "JOBY", "LUNR", "RIVN", "LCID", "NIO", "SOUN", "BBAI",
    "RXRX", "CRSP", "BEAM", "NTLA", "DNA", "PACB", "U", "GFS", "ONTO",
    "FORM", "ACLS", "WOLF", "ALAB", "CRDO", "FN", "CIEN", "INDI", "VRT",
)

SLEEVES: dict[str, SleeveSpec] = {
    "core": SleeveSpec(
        id="core",
        label="Core (liquid mega)",
        budget=0.52,
        max_names=5,
        max_name_pct=0.12,
        min_mcap=50e9,
        max_mcap=None,
        floor=6.5,
        factor_weights={
            "narrative": 0.06,
            "innovation": 0.05,
            "partnerships": 0.05,
            "relative_market": 0.06,
            "fundamentals_qoq": 0.22,
            "insider": 0.14,
            "institutional_political": 0.10,
            "technical": 0.32,
        },
        universe=CORE_UNIVERSE,
    ),
    "value": SleeveSpec(
        id="value",
        label="Value / quality (Berkshire-style)",
        budget=0.33,
        max_names=3,
        max_name_pct=0.10,
        min_mcap=5e9,
        max_mcap=None,
        floor=6.0,
        factor_weights={
            "narrative": 0.05,
            "innovation": 0.03,
            "partnerships": 0.05,
            "relative_market": 0.05,
            "fundamentals_qoq": 0.35,
            "insider": 0.18,
            "institutional_political": 0.12,
            "technical": 0.17,
        },
        universe=VALUE_UNIVERSE,
    ),
    "disrupt": SleeveSpec(
        id="disrupt",
        label="Disruptors (next-gen / ARK-style)",
        budget=0.15,
        max_names=3,
        max_name_pct=0.05,
        min_mcap=5e9,
        max_mcap=200e9,
        floor=6.5,
        factor_weights={
            "narrative": 0.08,
            "innovation": 0.10,
            "partnerships": 0.06,
            "relative_market": 0.06,
            "fundamentals_qoq": 0.18,
            "insider": 0.12,
            "institutional_political": 0.06,
            "technical": 0.34,
        },
        universe=DISRUPT_UNIVERSE,
    ),
    "discovery": SleeveSpec(
        id="discovery",
        label="Discovery (darkhorse)",
        budget=0.0,
        max_names=0,
        max_name_pct=0.025,
        min_mcap=300e6,
        max_mcap=8e9,
        floor=6.0,
        factor_weights={
            "narrative": 0.10,
            "innovation": 0.12,
            "partnerships": 0.08,
            "relative_market": 0.08,
            "fundamentals_qoq": 0.22,
            "insider": 0.16,
            "institutional_political": 0.06,
            "technical": 0.18,
        },
        universe=DISCOVERY_UNIVERSE,
    ),
}


def all_universe_tickers() -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for spec in SLEEVES.values():
        for t in spec.universe:
            if t not in seen:
                seen.add(t)
                out.append(t)
    return out


def regime_scaled_budgets(regime: str | None = None) -> dict[str, float]:
    """Return sleeve budgets that sum to <= 1 after risk-sleeve scaling."""
    scale = REGIME_RISK_SCALE.get((regime or "neutral").lower(), 1.0)
    raw = {sid: s.budget for sid, s in SLEEVES.items()}
    # Scale only risk sleeves
    for sid in ("disrupt", "discovery"):
        raw[sid] = raw[sid] * scale
    # Boost core with freed budget (not value — keep quality sleeve stable)
    freed = (SLEEVES["disrupt"].budget + SLEEVES["discovery"].budget) * (1.0 - scale)
    raw["core"] = raw["core"] + freed * 0.7
    # leftover freed → cash via allocator (don't force into value)
    total = sum(raw.values())
    if total > 0.95:
        scale_all = 0.95 / total
        raw = {k: v * scale_all for k, v in raw.items()}
    return {k: round(v, 4) for k, v in raw.items()}


def passes_mcap_gate(spec: SleeveSpec, market_cap: float | None) -> bool:
    if market_cap is None:
        # Allow ETFs / missing mcap only in core
        return spec.id == "core"
    if market_cap < spec.min_mcap:
        return False
    if spec.max_mcap is not None and market_cap > spec.max_mcap:
        return False
    return True
