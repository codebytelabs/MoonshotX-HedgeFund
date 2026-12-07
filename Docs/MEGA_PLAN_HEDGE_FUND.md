# Mega Plan 2: `MoonshotX-HedgeFund v2.0` — Institutional Multi-Pod AI Hedge Fund OS

> **Repository:** `codebytelabs/MoonshotX-HedgeFund` (clean standalone fork)
> **Target Runtime:** VM5 (`http://212.147.232.52:8889`, `:8001` API) + Alpaca / IBKR Core Account
> **Mission:** Long-horizon research-to-portfolio hedge fund OS (75–85% core capital barbell) combining institutional Multi-Manager Pod Shop architecture (Citadel / Millennium / FinCon), `FriendsStrategy-1` v8.3 anti-hallucination discipline, and zero-cost SEC EDGAR / 13F / Congress / Tax-Lot engines from `Jakeschincariol/trader-skill`.

---

## 1. Executive Pitch & Core Thesis

The existing `backend/fund/` prototype already nails the right skeleton: multi-sleeve factor ranking, PyPortfolioOpt `HRPOpt`, notional drift-band rebalancing, and thesis-decay monitoring. Today it underperforms its potential because `llm_fn=None` forces 50% of factors onto `news_count` heuristics, `fundamentals.py` relies on static `yfinance` proxies instead of real SEC filings, `sleeves.py` collides 8 megacaps across Core and Value, and `allocator.py` drops budget into cash via per-sleeve `max()` merges.

**`MoonshotX-HedgeFund v2.0` turns that prototype into a true institutional Multi-Pod OS:**
1. **100% Real Primary Filing Data at $0 API Bloat:** Replace `yfinance` proxies with already-installed `trader-skill` stdlib modules (`sec-xbrl-analyst/facts.py`, `sec-13f-copycat/edgar13f.py`, `congress-ptr-tracker/ptr.py`, `sec-8k-news/news.py`) plus SEC Form 4 cluster-buy parsing.
2. **5 Style-Isolated Pods Tuned for Dec 2026 Tightening & Rotation:** Eliminate megacap overlap, capture Financials/Industrials/Energy/Value rotation, enforce positive FCF in Disruptors, add a dedicated `Smart Money & Catalyst` pod, and gate `TLT` duration risk behind a 200-SMA trend filter (defaulting defensive cash to `BIL`/`SHY` T-bill yield + `GLD` + `XLE` while the Fed is hiking).
3. **Adversarial IC Swarm Only Where It Pays Off:** Factor-screen the ~150-stock universe down to the Top 25 candidates deterministically, then run `ic_investment_committee.yaml` (`Bull_PM` vs `Forensic_Short_Bear` -> `Section S` + `Section F` KPI Card + Scenario Ladder -> `CRO_Risk_Committee`) for `< $0.50/week`.
4. **Full-Book Covariance + Tax-Aware Rebalancing:** Deduplicate pods before covariance, optimize across the unified **252-day Ledoit-Wolf shrinkage matrix via Black-Litterman + `HRPOpt`**, and execute via **HIFO tax lots + 30-day IRS wash-sale blocking + December TLH**.

---

## 2. System Architecture

```mermaid
flowchart TD
    L1["Layer 1: Verified Public Data Lake (SEC XBRL, 13F-HR, Form 4, House PTRs, 8-K Atom, OHLCV)"] --> L2
    L2["Layer 2: 5 Style-Isolated Pods (Core 40%, Value 25%, Disrupt 15%, SmartMoney 10%, MacroDef 10%+)"] --> SCREEN["Cross-Sectional Z-Score Screen (Top 25 Shortlist)"]
    SCREEN --> L3["Layer 3: Multi-Agent IC Swarm (Quant/XBRL || 13F/Insider -> Bull vs Forensic Bear -> Section S + CRO)"]
    L3 --> L4["Layer 4: Full-Book Portfolio Construction (Dedup -> Black-Litterman Views + LedoitWolf HRPOpt + 14% Vol Target)"]
    L4 --> L5["Layer 5: Tax-Aware Rebalancer (HIFO Lots + 30d Wash-Sale Guard + Dec TLH Sweep)"]
    L5 --> MON["24/7 Sentinel (Daily 8-K Atom Monitor + Weekly Thesis-Decay Rescore -> Emergency IC)"]
    L5 --> NAV["Monthly NAV Tie-Out & Quarterly FinCon Thesis Postmortem"]
    NAV -.->|Updates Pod Budgets & Factor Weights| L2
```

### Non-Executive Risk Contract
- Remove `FUND_MODE` / `DISABLE_INTRADAY` toggles and all intraday scalping code (`position_manager.py`, `breakout.py`, 15:45 ET force-flat).
- Replace `TradingLoop` with a dedicated `FundScheduler`:
  - **Daily 07:30 ET & 16:30 ET:** SEC 8-K Atom sentinel + thesis-decay check (`monitor.py`).
  - **Weekly (Sunday 18:00 ET):** Full 5-pod ingestion, factor scoring, Top-25 IC Swarm debate, allocation proposal (`pending_approval` or autonomous).
  - **Monthly (or on `drift > 5%` / `regime == extreme_fear`):** Tax-lot-aware rebalance execution (`rebalancer.py`).

---

## 3. Exact Algorithm & Factor Upgrades (`backend/fund/`)

### 3.1 Kill Fake Proxies in `fund/fundamentals.py`
Replace static `yfinance` percentages with four verified filing streams:
1. **`fundamentals_qoq` (`~/skills/sec-xbrl-analyst/facts.py`):** Pull SEC EDGAR `CompanyFacts` JSON directly (`User-Agent` compliant, zero API cost). Compute trailing 4-quarter vs prior-year GAAP revenue growth, operating margin expansion (`OpInc / Rev`), FCF conversion (`(OCF - CapEx) / NetIncome`), and **SBC-adjusted FCF yield** (critical in late-2026 higher-rate regimes where share dilution destroys real yield).
2. **`insider` (SEC Form 4 Parser):** Parse Form 4 XML transaction codes `P` (open-market purchase) vs `S`/`M` (ignore automated 10b5-1 option exercises). Score cluster buys (`>= 2` distinct C-suite/director open-market buyers within 45 days) as `8.0–10.0`; heavy unscheduled insider dumping without 10b5-1 penalizes `-1.5`.
3. **`institutional_political` (`~/skills/sec-13f-copycat/edgar13f.py` + `~/skills/congress-ptr-tracker/ptr.py`):**
   - **13F-HR Superinvestor Flow (`edgar13f.py`):** Track QoQ holdings delta across a curated roster of 15 concentrated institutional filers (e.g., Berkshire, Baupost, Appaloosa, Pershing Square, Coatue, Duquesne, Scion). Score new initiations and `>= 25%` QoQ share additions highest.
   - **Congressional PTR Alpha (`ptr.py`):** Parse House Clerk PTR PDFs; weight committee-relevant purchases `> $50k` within 30 days of disclosure.

### 3.2 Wire Live IC Swarm Into `fund/narrative.py` & `fund/engine.py`
Currently `loop.py:180` passes `llm_fn=None`, locking `narrative.py` into `_heuristic()`.
- **Fix (Two-Stage Funnel to Preserve Cost):**
  1. Run quantitative ingest + `fundamentals.py` + `_technical_score` (12-1 month momentum + 6M Sharpe + volatility quality) across the full ~150-stock universe **for $0**.
  2. Select the **Top 25 deterministic shortlist** (top 5–7 per equity sleeve) and pass them to `SwarmEngine.run("ic_investment_committee")`.
  3. Cache IC memos in MongoDB `fund_ic_memos` for 7 days unless a material **SEC 8-K** invalidates the cache. Weekly LLM spend remains **`< $0.50/week`**.

### 3.3 5-Pod Style-Isolated Sleeve Architecture (`fund/sleeves.py`)
Fix the 8-ticker duplication between `CORE_UNIVERSE` and `VALUE_UNIVERSE` by assigning each ticker a **primary home sleeve** and adding two institutional pods:

| Sleeve ID | Base Budget | Regime Range | Universe & Factor Tilt (Dec 2026 Fit) | Single-Name Cap |
|---|---|---|---|---|
| `core` | **40%** | 35%–50% (excl. `extreme_fear`) | Mega/Large-cap Compounders (`MSFT`, `AAPL`, `NVDA`, `GOOGL`, `AMZN`, `META`, `AVGO`, `LLY`, `V`, `MA`, `COST`). Highest weight on ROIC, GAAP FCF consistency, 12-1 momentum. | 10.0% |
| `value` | **25%** | 20%–35% | **Deduplicated** Value & Cyclical Rotation (`BRK-B`, `JPM`, `GS`, `XOM`, `CVX`, `UNH`, `JNJ`, `PG`, `KO`, `CAT`, `DE`, `LMT`, `RTX`, `LIN`, `ABBV`). Tilted to **EV/FCF vs 5Y avg**, shareholder yield, `XLF`/`XLI`/`XLE` leadership. | 8.0% |
| `disrupt` | **15%** | 0%–18% (`0%` in `bear`/`extreme_fear`) | Next-gen secular growth (`PLTR`, `CRWD`, `PANW`, `NET`, `DDOG`, `NOW`, `CEG`, `VST`, `ISRG`, `VRTX`, `RKLB`, `DUOL`). **Hard Gate:** positive gross margin > 55% + positive or inflecting FCF (rejects rate-sensitive cash burners). | 5.0% |
| `smart_money_catalyst` (**NEW**) | **10%** | 0%–15% | Dynamic pool populated automatically each week from top **13F new initiations**, **Form 4 cluster buys**, **Congress PTR buys**, and **XBRL post-earnings margin inflections**. | 4.0% |
| `macro_defensive` (**NEW**) | **10%** | **10%–100%** (expands automatically in `fear`/`bear_mode`/`extreme_fear`) | **Rate-Aware Ballast:** `BIL`/`SHY` (short T-bills ~4.5–5% yield), `GLD`, `XLE`, `XLP`, and **200-SMA trend-gated `TLT`** (allocates to `TLT` *only* when `TLT > 200-SMA`; otherwise holds `BIL` so Fed rate hikes never bleed bond duration). | 35% (ETFs) / 100% `BIL` |

### 3.4 Fix `fund/allocator.py`: Deduplicated Black-Litterman + Full-Book `HRPOpt`
Replace per-sleeve `HRPOpt` + `max()` merge (which leaks budget into cash and ignores cross-sleeve correlation):
1. **Cross-Pod Budget Merge (Before Optimization):** Aggregate target conviction priors across pods into a single unified candidate vector $\mathbf{w}_{\text{prior}}$ (capped by sleeve caps and sector concentration `<= 30%` per GICS sector).
2. **Unified Covariance Matrix:** Fetch 252 trading days of daily log-returns for all shortlisted tickers + ETFs (`pandas`) and compute **Ledoit-Wolf shrinkage covariance** $\Sigma_{\text{LW}}$ (`pypfopt.risk_models.CovarianceShrinkage`) to eliminate noisy sample-correlation blowups.
3. **Black-Litterman View Tilt + Full-Book HRP:**
   - Blend $\mathbf{w}_{\text{prior}}$ with IC Swarm `Scenario Ladder` expected returns $\mathbf{Q}$ (weighted by IC `confidence` and capped `+/- 25%` tilt around prior).
   - Run `HRPOpt` across the **entire deduplicated portfolio** (splitting risk across Equity vs `macro_defensive` clusters first, then sector/stock clusters).
4. **Portfolio Volatility Targeting:** Scale total invested equity weight so ex-ante annualized volatility $\sqrt{\mathbf{w}^T \Sigma_{\text{LW}} \mathbf{w}} \le 14\%$ (excess weight sweeps automatically into `BIL` / `CASH`, paying T-bill yield instead of sitting idle at 0%).

### 3.5 Tax-Lot, Wash-Sale & HIFO Rebalancer (`fund/rebalancer.py` + `lots.py`)
Integrate `/Users/vishnuvardhanmedara/skills/tax-lot-harvester/lots.py`:
- **Lot Ledger (`db.fund_tax_lots`):** Sync every buy fill as a dated lot `(ticker, qty, cost_basis, acquired_at, order_id)`.
- **HIFO Sell Selection:** When trimming an overweight holding or rotating out, rank lots by highest cost basis (or long-term `>365d` lots when net gains exist) to minimize short-term tax drag.
- **30-Day IRS Wash-Sale Guard:** Before executing any `buy` action in `plan_targets()`, query `db.fund_tax_lots` for any realized loss on `ticker` within the trailing **30 calendar days** (`+30d` window). If blocked, automatically substitute the **next highest-ranked eligible stock in the same sleeve** (e.g., `CVX` -> `XOM`, `MA` -> `V`) and log `wash_sale_prevented`.
- **Year-End Tax-Loss Harvesting Sweep (Active in Dec 2026):** Scan open positions with unrealized loss `>= $100` (or `>= 5%` loss) held `<365` days; swap into an uncorrelated sector ETF or peer for 31 days to capture tax alpha.

### 3.6 Event-Driven 24/7 Surveillance (`fund/monitor.py`)
- Poll `~/skills/sec-8k-news/news.py` twice daily (`07:30 ET`, `16:30 ET`) across all held tickers + Top 25 watchlist.
- **Instant Escalation Rule:** If an 8-K reports **Item 4.02 (Non-Reliance / Restatement)**, **Item 5.02 (CEO/CFO departure)**, or **Item 2.02 negative guidance surprise**, immediately trigger an out-of-cycle `ic_investment_committee` review and flag `thesis_decay` in `db.fund_monitor_flags` without waiting for Sunday's pipeline.

---

## 4. Multi-Agent Investment Committee Specification

### 4.1 `ic_investment_committee.yaml` (Swarm Preset)
1. **Layer 0 (Parallel Specialists):**
   - `xbrl_forensic_analyst` (reads `facts.py` + `8-K` diff): verifies GAAP vs Non-GAAP reconciliation, SBC dilution, FCF margin trend.
   - `smart_money_analyst` (reads `edgar13f.py` + Form 4 + `ptr.py`): scores institutional conviction and insider alignment.
   - `valuation_macro_analyst` (reads 5Y average multiples `Fwd P/E`, `EV/FCF`, `FCF Yield` + sector rotation vs `XLF/XLK/XLE` + Fed rate sensitivity).
2. **Layer 1 (Adversarial Debate):**
   - `bull_pm`: builds upside thesis + catalyst timeline (`📌 Confirmed` / `🎯 Mgmt Guided` / `⚠️ Est.`).
   - `forensic_short_bear`: tries to kill the thesis (balance-sheet debt maturities, customer concentration, priced-in 30d Pre-Print Drift, multiple compression risk).
3. **Layer 2 (Structured Synthesis & Anti-Hallucination Gate):**
   - `cro_ic_chair`: enforces **`FriendsStrategy-1` v8.3** rules (`equity/anti-hallucination` + `equity/section-s-snapshot` + `equity/kpi-thresholds`):
     - Requires **3-source price tolerance <= 2%** (Alpaca / yfinance / Stooq), explicit primary citation URLs, and **bans** fabricated `"sentiment %"` or `"confidence %"` phrases.
     - Emits a **Scenario Ladder** (`Bull`, `Base`, `Bear` probabilities summing to `100%`, `Base >= 50%`, explicit expected returns and falsification triggers).
     - Pre-commits **Section F KPI Hard Thresholds** before upcoming quarterly earnings so `monitor.py` can grade print-day beats/misses objectively.

### 4.2 Quarterly `FinCon` Thesis Postmortem & `NAV Tie-Out`
- Every quarter (or on full exit), a `fund_postmortem` swarm compares the entry `Scenario Ladder` + `Section F` card against realized XBRL print + total return, saving durable sector/valuation lessons to SQLite FTS5 (`data/sessions.db`).
- Monthly **`nav-tieout`** audit job reconciles Alpaca/IBKR account cash, dividends, margin/T-bill interest, and cost-basis lots line-by-line against MongoDB `fund_nav_history` (`0` ledger tolerance).

---

## 5. Frontend Hedge Fund PM OS (`frontend/src/pages/`)

Upgrade existing React pages (`Portfolio` / `Dashboard.jsx`, `Allocation.jsx`, `Theses.jsx`, `Settings.jsx`) into an institutional PM workstation:
1. **`Theses.jsx` (IC Memo & Anti-Hallucination Viewer):** Render each position's `Section S Snapshot`, Bull vs Forensic Bear arguments, `Scenario Ladder` probability bar, pre-committed `Section F` KPI thresholds, and clickable EDGAR citation links.
2. **`Allocation.jsx` (5-Pod Risk & Covariance View):** Show Target vs Live Sleeve Weights (`Core`, `Value`, `Disrupt`, `SmartMoney`, `MacroDef`), sector exposure vs `RSP`/`SPY`, ex-ante portfolio volatility gauge, and **13F / Form 4 / Congress Radar** drawer.
3. **Tax-Lot & Surveillance Drawer (`Positions` / `Performance`):** Display per-lot unrealized short/long-term gains, active 30-day Wash-Sale blocks, December TLH candidates, live **SPY + RSP Dual Benchmark Chart**, and 1-click **NAV Tie-Out CSV/Markdown Export**.

---

## 6. 6-Week Build & Go-Live Roadmap + Validation Gates

| Weeks | Deliverables | Hard Verification Gate |
|---|---|---|
| **Weeks 1–2: Fork + Real Filing Lake** | Execute Git fork into `MoonshotX-HedgeFund`, remove intraday scalping/EOD-flatten dead code, integrate `facts.py`, `edgar13f.py`, `ptr.py`, `news.py`, and Form 4 XML parser into `fund/fundamentals.py`; deduplicate `sleeves.py` + add `smart_money_catalyst` & `macro_defensive`. | `pytest` green; 0 `yfinance` proxy fallbacks on S&P 500 names; 0 duplicate tickers between `core` and `value`; `TLT` gated cleanly on 200-SMA. |
| **Weeks 3–4: IC Swarm + Full-Book HRP + Tax Rebalancer** | Wire Top-25 `ic_investment_committee.yaml` into `FundEngine`, rewrite `allocator.py` (Ledoit-Wolf + Black-Litterman + full-book `HRPOpt` + 14% vol target), integrate `lots.py` HIFO + 30d wash-sale guard into `rebalancer.py`, upgrade `monitor.py` with 8-K Atom alerts. | IC memo validation rejects any output missing Scenario Ladder (`sum == 100`, `base >= 50`) or citations; wash-sale unit test blocks `<30d` loss rebuy and picks sleeve peer; weekly IC cost `< $0.50`. |
| **Weeks 5–6: 5-Year Walk-Forward + Paper Burn-In** | Backtest unified 5-pod + vol-targeted model across **2021–2026** (covering 2022 rate hikes, 2023–2025 AI bull, and 2026 Q4 rotation/tightening) via `research/walk_forward.py` & `monte_carlo.py`; run 2–4 weeks live paper rebalance + `nav-tieout` on VM5; promote to live Core Book. | **Benchmark vs `SPY` & `RSP`:** `Probabilistic Sharpe > 0.85`, `Max Drawdown < 12%` (out-of-sample), `Monthly Turnover < 35%`, `0` NAV reconciliation breaks. |
