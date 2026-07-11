# MoonshotX-HedgeFund

Research-to-portfolio hedge fund OS. Successor to MoonshotX (intraday sunset).

**Find → Verify → Rank → Allocate → Monitor** on the MoonshotX chassis (Alpaca dual-account, risk rails, React PM UI, VM deploy).

## Product

| Stage | What |
|-------|------|
| 1 Ingest | Universe prices / returns (`fund/ingest.py`) |
| 2 Narrative | Theme / thesis scores (`fund/narrative.py`) |
| 3 Fundamentals | QoQ / insider proxies + EdgarTools when installed |
| 4 Score | 8-factor composite, floor 7.0 |
| 5–6 Risk + Alloc | HRP / inverse-vol, 20% name cap, human approve |
| 7 Monitor | Thesis-decay flags |

Intraday entries **disabled** (`FUND_MODE` / `DISABLE_INTRADAY`). Core book holds overnight. Swing book enabled by default (95% budget, weekly cadence).

## Dual accounts

- **Account 2** — leader research brain + larger paper book  
- **Account 3** — consumer / smaller book (same research, different size)

## Quick start

```bash
cd backend
pip install -r requirements.txt
export FUND_MODE=true DISABLE_INTRADAY=true ENABLE_SWING_BOOK=true
uvicorn server:app --port 8001
```

API: `/api/fund/status`, `POST /api/fund/pipeline/run`, `/api/fund/allocation`, `POST /api/fund/allocation/approve`

UI: Portfolio · Holdings · Research · Allocation · Theses · Performance · Watchlist

## Deploy (VM5)

```bash
./scripts/vm5.sh deploy
# http://212.147.232.52:8889
```

## Repo

https://github.com/codebytelabs/MoonshotX-HedgeFund
