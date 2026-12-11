# Divit — three finance tools + a library

Three tools covering equity valuation, financial statement analysis and FP&A forecasting,
each with an Excel deliverable and unit tests, served as one website with a coffee-style design,
plus a library of 79 finance concepts.
Tests: `pytest tests -q` (22 passing: the guide's 18 + 4 for the extensions).

## Run it
```
python -m venv .venv && .venv\Scripts\activate
pip install -r requirements.txt
python server.py                                       # website: http://localhost:8520
python 01_research_terminal/terminal.py --offline      # or: terminal.py KO PEP KDP MNST
python 02_statement_engine/engine.py                   # or: engine.py KO   /  engine.py my_statements.csv
python 03_fpa_engine/fpa.py
pytest tests -q
```
`streamlit run app.py` still starts the first (dark) version.

## The website (`server.py` + `web/`)
- **Landing:** intro animation, then a 3-card carousel. ← → keys, mouse click, swipe or horizontal scroll move a card to the centre;
  the centre card is larger and glows, and the page colour follows it. Each card has its own animated background
  (candlesticks, ledger + stacked bars, forecast fan). Click the centre card to zoom into the project.
- **Equity:** TradingView Lightweight Charts (candles, volume, SMA 50/200, log scale, DCF/bear/bull price lines) and a
  "TradingView Pro" tab with the free TradingView Advanced Chart widget (indicators, drawing tools; real tickers only).
  The assumptions are an "Assumption studio": a dial for each input with a plain-English meaning, its source, and a glow when it differs from the default,
  plus a live chain Rf + β·ERP → Ke → WACC → value.
- **Library (`#/library`):** built by `tools/build_library.py` from the earliest Finance KB (`finance-kb.html`, 22 Mar 2026; 56 cards and their calculators)
  plus 23 new cards in `tools/library_extra.py` for ideas the tools use that the KB lacked. Underlined terms anywhere open the card in a side drawer.
  Rebuild: `python tools/build_library.py path/to/finance-kb.html`.
- **API:** `GET /api/equity`, `POST /api/statements` (ticker / upload / samples), `POST /api/fpa`, each with an `/excel` download.

## 1. Equity Research Terminal
**Question:** What is [COMPANY] worth, and which assumption drives that answer?
**Data:** yfinance prices and statements, pulled [DATE]; risk-free rate [X]% (FRED DGS10, [DATE]); ERP [Y]% (Damodaran, [DATE]).
**Method:** two-stage DCF, WACC from CAPM, peer median multiples, WACC × g sensitivity, bear/base/bull paths, reverse DCF.
**Outputs:** price chart (SMA 50/200), football field, tear sheet, `TICKER_valuation.xlsx` with **live Excel formulas**
(change WACC inputs in Excel and the value recalculates).
**Result:** [DCF value vs price; terminal value share; peer range]
**Limitations:** growth path is my assumption; peers chosen by hand; Yahoo data not audited; Yahoo beta is noisy (override in the app).

## 2. Financial Statement Analysis Engine
**Question:** What do [COMPANY]'s statements say about earnings quality and risk?
**Input:** one sheet, 20 line items as rows, fiscal years as columns (template downloadable in the app), or a ticker.
**Method:** validation (missing rows, blank cells, A = L + E within 1%), 13 ratios, YoY + CAGR, DuPont,
Altman Z (**book equity**, not market), Piotroski F, 9 red-flag rules:

| Rule | Threshold |
|---|---|
| Receivables days | DSO up > 15% vs prior year |
| Inventory days | DIO up > 20% vs prior year |
| Earnings quality | CFO / net income < 0.8 |
| Liquidity | Current ratio < 1.0 |
| Interest coverage | Operating income / interest < 3x |
| Gross margin | Down > 3 percentage points |
| Free cash flow | Turned negative |
| Receivables vs revenue | Receivables growth > 1.25x revenue growth |
| Altman Z | Below 1.8 |

**Limitations:** not valid for banks or insurers; thresholds are conventions; Yahoo gives ~4 years.

## 3. FP&A Forecasting Engine
**Question:** How sensitive is [BUSINESS]'s profit to its drivers, and where is it off budget?
**Method:** driver-based 12-month P&L, worst/base/best + editable Live case, tornado, Monte Carlo, break-even,
budget-vs-actual with exception flags, rolling forecast, auto commentary.
**Excel:** `fpa_model.xlsx` — the *Scenario manager* sheet has a dropdown and formula-driven P&L.
**Limitations:** constant churn; no cash-flow link; budget not flexed for volume; drivers are placeholders until calibrated.

## Fixes found on the first live run (good interview stories)
- yfinance's per-user SQLite cache was corrupted → cache moved into the project (`yf_setup.py`).
- KO's balance sheet "didn't balance" by $1.5–2.1B → Yahoo's liabilities exclude minority interest; loader adds it back.
- Yahoo dropped the `Total Revenue` label for KO → fallback to `Operating Revenue`.
- KO DCF came out far below price: latest FCF is depressed and Yahoo beta is 0.26 → added 3-year average FCF and a beta override.

## Verified
- Offline outputs match the build guide to the cent (DCF 86.12, sensitivity grid, Piotroski 8/9, 6 flags, EBIT −72%).
- Excel formulas recalculated in Microsoft Excel give the same numbers as Python (value/share 86.12; FP&A worst/base/best EBIT −83,531 / 27,653 / 139,737).

Anything named "synthetic" or "SynthCo" is invented data. *Educational project, not investment advice.*
