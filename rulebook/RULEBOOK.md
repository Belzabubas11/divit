# Divit rule book (draft 0.1, 2026-12-20)

What a professional analyst checks when reading a company: equity research, investment banking, credit/rating agencies, hedge funds and forensic accountants. It is written so the Statements page (phase 1) and the rule engine (phase 2) can be built straight from it.

| File | What it holds |
|---|---|
| `metrics.json` | 192 metrics: formula, inputs, unit, which way is good, data source, who uses it, why |
| `rules.json` | 128 red / amber / green flag rules with thresholds, severity, evidence grade, sector scope + data guards |
| `events.json` | 36 chart events for the morning scanner (volume records, 200-day bounce, flags, gaps…) |
| `DATA_MAP.md` | Where every input comes from, and SEC coverage measured on 44 S&P 500 companies |
| `SOURCES.md` | Every paper, methodology and page used, with links, and what was verified |
| `COVERAGE.md` | Research coverage per ring, what is not covered, confidence |
| `validate.py` | Checks the three JSON files agree (ids, fields, grades) |
| `check_coverage.py` | Re-measures SEC data coverage |
| `calibrate.py` → `sp500_metrics.json`, `benchmarks_sp500.json`, `flag_rates.json` | Metrics for 389 S&P 500 non-financials, sector percentiles, how often each rule fires |
| `test_failures.py` → `failure_test.json` | Distress rules on 46 bankruptcies (last report before filing) |
| `fraud_test.py` → `fraud_test.json` | Manipulation scores on 20 enforcement cases, as-first-reported numbers |
| `bank_calibrate.py` → `bank_test_*.json` | Bank rules on S&P banks + SVB, PacWest, Schwab, NYCB |
| `event_test.py` → `event_test.json` | Chart-event pilot study, S&P 500 2005–26 |
| `ohlson_test.py` → `ohlson_test.json` | Ohlson O on bankrupt, S&P 500 and random samples; three asset-unit readings, cutoffs 0.5 and 0.038 |
| `liquidity_test.py` → `liquidity_test.json` | Runway and refinancing-wall rules on the same three groups |
| `broad_sample.py` → `broad_sample.json`, `benchmarks_broad.json` | Fire rates and percentiles by revenue bucket on 400 random non-financial SEC filers |
| `period_tests.py` → `stability_test.json`, `quarterly_test.json` | The distress rules on the last 3 fiscal years and on the latest quarter × 4 |
| `going_concern_test.py` → `going_concern_test.json` | Going-concern wording in 10-K text (EDGAR full-text search) on the three groups |
| `ch11_date_check.json` | Chapter 11 dates checked against 8-K Item 1.03 (one-off EDGAR check) |
| `fetch_damodaran.py` → `damodaran_us.json`, `gics_to_damodaran.json` | Industry benchmark snapshot (Jan 2026, 9 tables × 96 industries), with all 128 S&P sub-industries mapped |

---

## 1. How analysts actually read a company

The order a sell-side or buy-side analyst works in, and the order the page should follow:

1. **Is it growing?** Revenue YoY and quarter-vs-year-ago, 3/5-year CAGR, acceleration, organic vs bought, consensus next year.
2. **Does growth make money?** Gross → EBITDA → operating → net margin, incremental margin, margin vs own history and vs industry (Damodaran tables).
3. **Is capital used well?** ROIC vs cost of capital (the value-creation test), ROE split by DuPont (margin × turnover × leverage), ROA, gross profit / assets.
4. **Are profits real?** OCF / net income, accruals, receivables and inventory vs sales, one-off gains, stock comp, adjusted-vs-GAAP gap.
5. **Can it survive?** Liquidity (current, quick, cash runway), leverage the way S&P measures it (debt/EBITDA, FFO/debt), interest cover, maturities.
6. **What does it do with cash?** Capex vs depreciation, buybacks vs dilution, dividends and cover, acquisitions.
7. **What is it worth?** P/E, EV/EBITDA, EV/Sales, P/FCF, FCF yield vs own 5-year range and vs peers; DCF and reverse DCF.
8. **What is the market saying?** Momentum, 52-week high, estimate revisions, earnings surprises, short interest, insiders, activists.
9. **Industry KPIs**: banks, insurers, REITs, SaaS, retail, energy, airlines, telecom, semis, pharma, autos each have their own numbers (section 5).
10. **Filings that are events**: auditor change, restatement, late filing, going concern, material weakness, sudden CEO/CFO exit.

**Same-goal tools surveyed** (ring 2):
- **Simply Wall St** publishes its full check list. Six checks each in valuation, growth, past performance, health and dividends, plus management checks.
- **Seeking Alpha Quant** uses five factor grades (value, growth, profitability, momentum, EPS revisions), sector-relative and daily.
- **Stockopedia** ranks quality, value and momentum as percentiles.
- **TrendSpider and Finviz** offer pre-built chart scans.

**Correction after checking (ring 3):** combining the forensic models is *not* new.
- GuruFocus already shows Piotroski, Altman and Beneish as "severe warnings", next to Sloan-ratio and debt-issuance flags.
- Stock Rover and Old School Value have similar grades.

What I did not find in any tool:
- each flag graded by the strength of its research evidence;
- thresholds calibrated in the open on real data;
- S&P-style credit bands;
- a morning chart-event scan;
- a cited analyst note, all on one page.

That is the realistic gap (see section 8). Three searches to disprove it found partial overlaps only: ChartMill, New Constructs, Tickeron, Seeking Alpha Quant.

## 2. The metric families (full list in `metrics.json`)

| Group | Count | Examples | Main users |
|---|---|---|---|
| Growth | 20 | revenue YoY / QoQ / 3y & 5y CAGR, acceleration, EPS, EBITDA, FCF, BVPS growth, ROE change, incremental margin, backlog | everyone |
| Margins | 13 | gross, EBITDA, EBIT, pre-tax, net, OCF, FCF margins; R&D, SG&A, SBC, capex % of sales; tax rate | equity, IB |
| Returns | 12 | ROE, ROA, ROIC, ROIC − WACC, ROCE, cash ROIC, GP/assets, 3- and 5-step DuPont | equity, hedge funds |
| Efficiency | 10 | asset & fixed-asset turnover, DSO, DIO, DPO, cash conversion cycle, NWC %, capex/D&A | equity, credit |
| Liquidity | 6 | current, quick, cash ratio, OCF/current liabilities, defensive interval, cash runway | credit |
| Leverage & coverage | 17 | D/E, debt/capital, net debt/EBITDA, S&P core (FFO/debt, debt/EBITDA) and supplementary ratios, interest & fixed-charge cover, 12-month maturities | credit, IB |
| Earnings quality | 11 | OCF/NI, FCF/NI, Sloan accruals, Beneish TATA, receivables & inventory vs sales, SBC/FCF, goodwill share, adjusted-vs-GAAP | forensic, hedge funds |
| Capital return | 9 | dividend yield, payout, FCF payout, buyback & shareholder yield, dilution, reinvestment rate, acquisitions, asset growth | equity |
| Per share | 7 | EPS, BVPS, TBVPS, FCF/OCF/revenue per share, DPS | equity |
| Valuation | 19 | market cap, EV, P/E (TTM & fwd), PEG, EV/EBITDA, EV/EBIT, EV/Sales, EV/GP, P/S, P/B, P/TBV, P/FCF, FCF & earnings yield, vs history, vs peers, DCF, reverse DCF | equity, IB |
| Market & flows | 13 | beta, volatility, drawdown, 12-1 momentum, relative strength, liquidity, short interest, insiders, 13F, 13D, earnings surprise, revisions, dispersion | hedge funds |
| Scores | 11 | Piotroski F, Altman Z / Z'', Ohlson O, Beneish M, Dechow F, Montier C, Mohanram G, magic formula, quality (QMJ), Rule of 40 | all |
| Sector KPIs | 36 | banks 11, insurance 5, REITs 4, SaaS 5, retail 2, energy 2, airlines 2, telecom, semis, industrials, pharma, autos | equity |
| Filing events | 8 | 8-K items 4.01 / 4.02 / 5.02, NT 10-K, going concern & material weakness text, SEC comment letters, proxy pay | forensic |

**Conventions** (to keep numbers comparable):
- Flows use the trailing 12 months. Balance-sheet items use the latest quarter end. Returns use average capital.
- Multiples must match numerator and denominator: EV goes with EBITDA, EBIT or sales; price/market cap goes with net income or book.
- EV = market cap + debt + preferred + minority interest − cash and short-term investments (+ leases if EBITDA is before lease cost).
- Ratios with a zero or negative denominator show "n/m", never a number.

## 3. Scoring models (verified formulas)

| Model | Formula / signals | Read | Evidence |
|---|---|---|---|
| **Piotroski F** (2000) | 9 × 0/1: ROA > 0; CFO > 0; ΔROA > 0; CFO > ROA; Δ(LT debt / avg assets) < 0; Δcurrent ratio > 0; no equity issued; Δgross margin > 0; Δasset turnover > 0 | 8–9 strong, 0–2 weak | Among cheap (high book-to-market) stocks 1976–96, long high / short low F earned 23 % a year; signal definitions read in the paper (Chicago GSB Selected Paper 84). The +13.4 % / −9.6 % split comes from the Chicago Booth Review summary. |
| **Altman Z** (1968) | 1.2 WC/TA + 1.4 RE/TA + 3.3 EBIT/TA + 0.6 MVE/TL + 1.0 Sales/TA | > 2.99 safe, 1.81–2.99 grey, < 1.81 distress | 72 % accurate 2 years before failure in the original; overstates power on new data. Manufacturers only. |
| **Altman Z''** | 6.56 X1 + 3.26 X2 + 6.72 X3 + 1.05 BookEquity/TL (+ 3.25 emerging-market version) | > 2.6 safe, 1.1–2.6 grey, < 1.1 distress | Non-manufacturers. Coefficients and +3.25 read in Altman (2000, p. 27). The 1.1 / 2.6 zones are not in that text; they come from two secondary sources (Wikipedia, WardsAuto). Primary anchor: Altman's Table 7 (2000) maps EM score = Z'' + 3.25 to bond ratings. On that map Z'' 1.1 sits between B+ and B, and Z'' 2.6 is BBB (investment-grade edge). The zones are the junk / investment-grade line, and our bankruptcy test (§7) supports them. The page can show a rating equivalent: AAA 4.90, BBB 2.60, BB 1.70, B 0.90, CCC −0.75, D −3.25 (Z''). |
| **Ohlson O** (1980) | −1.32 − 0.407 log(TA/GNP-deflator) + 6.03 TL/TA − 1.43 WC/TA + 0.0757 CL/CA − 1.72 [TL>TA] − 2.37 NI/TA − 1.83 FFO/TL + 0.285 [2-yr loss] − 0.521 ΔNI/(\|NI\|+\|NI₋₁\|); P = eᴼ/(1+eᴼ) | P > 0.038 (Ohlson's error-minimising cutoff, p. 126) | Coefficients read in the 1980 paper (Table 4, scan via archive.org). Assets are 'as reported in dollars' (p. 118). **Unit trap:** with assets in $ millions, as many calculators do, it calls 57 % of the S&P 500 'likely default'. Read correctly, it catches 86 % of bankrupt firms (paper: 88 %) vs 7.6 % of the S&P 500 (§7). |
| **Beneish M** (8-var) | −4.84 + 0.92 DSRI + 0.528 GMI + 0.404 AQI + 0.892 SGI + 0.115 DEPI − 0.172 SGAI + 4.679 TATA − 0.327 LVGI | > −1.78 likely manipulator (some use −2.22) | Coefficients verified in Beneish, Lee & Nichols 2013 (FAJ, same author; accruals = (NI − CFO)/TA, as we use). Original holdout: flagged 13 % of companies, which held about half of manipulators. Our test (§7): 29 % of 14 enforcement cases on one year only (they count any year of the violation period), 3.9 % of the S&P 500. |
| **Dechow F** (2011, Model 1) | PV = −7.893 + 0.790 rsst_acc + 2.518 ch_rec + 1.191 ch_inv + 1.979 soft_assets + 0.171 ch_cs − 0.932 ch_roa + 1.029 issue; F = [eᴾⱽ/(1+eᴾⱽ)] / 0.0037 | > 1 above normal; > 1.85 substantial; > 2.45 high risk (paper's bands) | Read from the paper: F > 2.45 = 18.8 % of misstaters vs 5 % of others; F > 1 caught 68.6 % with 36 % false alarms. Enron 2000 = 2.76. On large caps its 'issue' term inflates it (§7). |
| **Montier C** (2008) | 6 × 0/1: NI−CFO gap growing; DSO up; inventory days up; other current assets/sales up; depreciation/gross PP&E down; asset growth > 10 % | 5–6 danger (some say 4–6) | Read in Montier's note (SG, 30 Jun 2008): US high scorers −8 %/yr vs market 1993–2007; with price/sales > 2, −4 %/yr absolute. The '> 10 %' asset-growth line is GMT Research's; Montier gives no number. |
| **Mohanram G** (2005) | 8 × 0/1 vs industry median: ROA; CFO/assets; CFO > NI; low ROA variance; low sales-growth variance; R&D, capex, advertising intensity | for expensive (low B/M) stocks; low = avoid | 1979–99: low scorers −17.5 % size-adjusted next year. Best as a short signal. |
| **Greenblatt** | rank EBIT/EV + rank EBIT/(NWC + net PP&E) | top decile | Practitioner. |
| **Quality (QMJ)** | percentile average of profitability, growth, safety, payout | high = quality | Asness, Frazzini & Pedersen 2019: quality earned high risk-adjusted returns, junk negative. |

**Tested on real SEC data (second pass).** These numbers come from the engine's own annual rows:

| Company | Piotroski | Z'' | Montier C | Reads as |
|---|---|---|---|---|
| Apple FY2026 | 9 | 3.2 | 3 | strong / safe |
| Microsoft FY2026 | 6 | 4.6 | 2 | safe |
| Bed Bath & Beyond FY2023 (bankrupt) | 2 | −12.8 | 1 | distress |
| Rite Aid FY2023 (bankrupt) | 3 | −2.9 | 1 | distress |
| WeWork FY2022 (bankrupt 2023) | 4 | −4.3 | 1 | distress |
| Boeing FY2025 | 6 | 1.33 | 2 | grey, 8.7× debt/EBITDA |

- **What this shows works:** the distress models separate the bankrupt companies cleanly.
- **What it shows the scores get wrong, and what changed:**
  - Nvidia gets Montier 5/6 and Piotroski 4 simply from hyper-growth. Montier is now amber, not red, when revenue growth is above 25 %; Beneish is red only if it stays above −1.78 with sales growth neutralised (§7).
  - Costco lands in Z'' grey (2.83) because of thin working capital. The grey zone is never red now.
  - Intel's OCF/NI came out at −36 on a tiny loss. Ratios now show "n/m" on tiny or negative denominators.
  - Ford's debt reads as 0 because it uses its own XBRL tags. Debt rules now switch off in that case.

## 4. Flag rules (full list in `rules.json`)

Every rule carries:
- **flag:** red, amber or green.
- **severity:** 3 can break the case alone, 2 is important, 1 is context.
- **test type:** fixed threshold, trend, vs own history, vs peers/industry, score, or event.
- **evidence grade:**
  - A: peer-reviewed, replicated and still working.
  - B: peer-reviewed or agency methodology, but decayed or narrow.
  - C: practitioner rule of thumb.
  - D: folklore, shown as information only.

| Family | Rules | Red examples | Green examples |
|---|---|---|---|
| G Growth | 10 | sales shrinking; cash falling while profit rises | accelerating; operating leverage |
| M Margins | 10 | gross margin falling; op margin at 5-year low; operating loss; capex surge | margin at 5-year high; well above industry |
| R Returns | 7 | ROIC below cost of capital | ROIC > WACC + 2 pts; high gross profitability |
| E Efficiency | 6 | receivables or inventory piling up | asset turnover rising |
| L Liquidity | 7 | refinancing wall; cash runway < 12 months | net cash |
| D Debt | 10 | debt/EBITDA > 5× (> 6× utilities; 4–5× amber); FFO/debt < 20 %; EBIT/interest < 1.5× | debt/EBITDA < 2×; D/E < 40 %; OCF > 50 % of debt |
| Q Quality | 8 | OCF/NI < 0.8 for 2 of 3 years | cash above profit |
| S Scores | 14 | Distress pattern (2 of Altman + debt/EBITDA + coverage), Altman distress, Ohlson > 0.038, Beneish > −1.78 ex-growth, Dechow > 2.45 (context only), Montier 6, Piotroski ≤ 2 | Piotroski ≥ 8, Altman safe, Rule of 40 |
| C Capital | 8 | dilution > 10 %; dividend not covered; payouts funded by debt | buybacks; 10-year dividend growth |
| V Valuation | 8 | price implies heroic growth | cheap vs history/peers, > 20 % below DCF, PEG 0–1, FCF yield > 6 % |
| T Market | 11 | estimates falling; earnings miss | momentum top 20 %; near 52-week high; insiders buying; estimates rising |
| K Banks | 11 | thin CET1; unrealised bond losses > 75 % of tangible equity (amber 25–75 %); deposits running | ROTCE > 15 % |
| I/REIT/X sectors | 9 | combined ratio > 100 %; dividend > AFFO; NRR < 100 %; comps negative; patent cliff | — |
| F Filings | 9 | restatement (8-K 4.02), past profit rewritten in a later 10-K (XBRL), going concern, material weakness, auditor change, late filing | — |

**S&P credit bands** (verified from *Corporate Methodology*, 7 January 2024, Table 17, standard volatility):

| Band | FFO/debt | Debt/EBITDA | FFO/cash int. | EBITDA/int. | CFO/debt | FOCF/debt | DCF/debt |
|---|---|---|---|---|---|---|---|
| Minimal | 60 %+ | < 1.5× | > 13× | > 15× | > 50 % | 40 %+ | 25 %+ |
| Modest | 45–60 | 1.5–2 | 9–13 | 10–15 | 35–50 | 25–40 | 15–25 |
| Intermediate | 30–45 | 2–3 | 6–9 | 6–10 | 25–35 | 15–25 | 10–15 |
| Significant | 20–30 | 3–4 | 4–6 | 3–6 | 15–25 | 10–15 | 5–10 |
| Aggressive | 12–20 | 4–5 | 2–4 | 2–3 | 10–15 | 5–10 | 2–5 |
| Highly leveraged | < 12 | > 5 | < 2 | < 2 | < 10 | < 5 | < 2 |

Medial-volatility bands (Table 18) and low-volatility bands (Table 19, regulated utilities) are looser: debt/EBITDA for "aggressive" is 4.5–5.5× medial and 5–6× low. The D-rules use the right table by sector.

**How flags roll up.**
- The page shows at most 3 red and 3 green flags: severity first, then evidence, then newest.
- Any severity-3 red flag is always on top. After the broad-sample test, these are: severe distress (S13, 3 of 3), cash runway under 12 months for pre-profit companies, the bank capital/bond-loss/deposit-run rules, restatement and going concern. Altman alone, Ohlson, Beneish and the refinancing wall are severity 2.
- A 0–100 health score is the severity-weighted share of green minus red.
- Rules with missing inputs are listed as "not checked", never scored as passes.

**Thresholds have three layers.**
1. **Absolute**: from the source, e.g. S&P bands, Altman zones, Simply Wall St checks.
2. **Own history**: the company's 5-year percentile, e.g. margin at a 5-year low.
3. **Peers / industry**: the median of its competitors (`data/competitors.json`) or Damodaran's industry tables.

The same number can be fine for a utility and alarming for software, so layer 3 matters most once phase 3 has data for every company.

## 5. Industry KPIs

| Sector | Must-have KPIs | Red lines used |
|---|---|---|
| Banks | NIM, efficiency ratio, ROTCE, CET1, loans/deposits, NPL, NCO, credit cost, allowance cover, deposit mix, AOCI | efficiency > 65 %; ROTCE < 8 %; LDR > 110 %; NPL > 2 %; unrealised losses > 75 % tangible equity; uninsured deposits > 50 % (FDIC data) |
| Insurance | loss, expense, combined ratio, reserve development, premium growth | combined > 100 % (reported figure, not rebuildable from XBRL); adverse development 2 years running |
| REITs | Nareit FFO, AFFO, P/FFO, occupancy, same-store NOI | dividend > AFFO; occupancy −2 pts |
| Software / SaaS | ARR, NRR, RPO/cRPO, magic number, deferred revenue, Rule of 40, SBC | NRR < 100 %; Rule of 40 < 20 |
| Retail / restaurants | comparable sales, store count, sales per sq ft, inventory turns | comps < 0 two quarters |
| Energy | production, reserve life, cost per boe, breakeven oil price | — |
| Airlines | load factor, RASM − CASM-ex | — |
| Telecom / media / subscriptions | ARPU, churn, net adds | — |
| Semiconductors | book-to-bill, inventory days | book-to-bill < 1 or DIO > 1.3× average |
| Industrials / defence | backlog, orders, book-to-bill | — |
| Pharma / biotech | pipeline by phase, patent cliff, cash runway | > 25 % revenue losing exclusivity in 4 years |
| Autos | deliveries, average selling price | — |

Most of these are not in XBRL and come from earnings releases, the 10-K text or the call (`data: kpi`). Phase 5's text reader is what unlocks them.

## 6. Chart events (full list in `events.json`)

All of these run after each US close on daily bars, so results are ready before the next open. Stocks under $5M daily dollar volume are skipped.

| Event | Definition (short) | Evidence |
|---|---|---|
| Volume record since COVID | volume > every day since 2020-03-23 | B: high-volume return premium (Gervais, Kaniel & Mingelgrin 2001) |
| Unusual volume | > 3× 50-day average | B |
| 200-day bounce | rising 200-SMA touched within 1 % (or pierced < 2 %), close back above and above yesterday's high | C: MA rules decayed after the 1990s (Brock et al. 1992 and later tests) |
| Golden / death cross | 50-SMA crosses 200-SMA | D: S&P since 1950, 34 of each; 126-day avg 6.4 % vs 3.8 % (CXO); death-cross forward returns still positive on average |
| New 52-week high / within 2 % | close above / near the 252-day high | A: George & Hwang 2004 |
| Breakout from base | above 60-day high after a < 20 % range, on 1.5× volume | C |
| Gaps (up, down, breakaway, earnings) | ≥ 3 % gap; breakaway leaves a 40-day range on 2× volume | C; earnings gaps B (post-earnings drift, weaker now) |
| Bull flag / high-tight flag | pole ≥ 15 % in ≤ 15 bars then 5–20-bar flag; HTF pole ≥ 90 % in ≤ 40 bars | D: Bulkowski about 44 % of flags fail; HTF about 15 % fail, about 39 % average rise |
| Bollinger squeeze | BandWidth at a 6-month low or < 4 % of price | D (ChartSchool definition) |
| RSI / MACD | RSI(14) 30/70; MACD(12,26,9) signal cross | D (Wilder; Appel) |
| Momentum leader | 12-1 month return top 10 % | A: Jegadeesh & Titman 1993, decades out of sample, crash-prone |
| Insider cluster buy | ≥ 2 insiders buying in 10 days | A: Cohen, Malloy & Pomorski 2012 |

**Honest read of the evidence:**
- The signals with the best support are momentum, nearness to the 52-week high, high-volume days, estimate revisions and opportunistic insider buying.
- Classic patterns (flags, crosses, RSI) are mostly folklore at single-stock level. They are useful for "what happened today", not for prediction.
- Published anomalies lose about **26 % of their return out of sample and 58 % after publication** (McLean & Pontiff 2016, 97 predictors, read from the paper).
- 65 % of 452 anomalies fail a basic t > 1.96 test once microcaps are handled properly (Hou, Xue & Zhang 2020).
- So phase 6 must re-test every signal on our own point-in-time data before calling anything predictive.

## 7. Calibration and tests on real data (second pass)

All 389 non-financial S&P 500 companies were run through the formulas on their latest fiscal year from SEC data. The rule was that a severity-2/3 red flag should fire on about 2–10 % of large caps. Anything firing on 15 %+ is noise.

| Rule | As first written | Fired | Calibrated | Fires | Caught |
|---|---|---|---|---|---|
| Altman distress | Z'' < 1.1 | 20.3 % | + a stress sign (EBIT/int < 1.5, FCF < 0, debt/EBITDA > 5 or EBITDA ≤ 0); utilities excluded | 3.9 % | CVS, Ford, Kraft Heinz, Oracle, NCLH, TransDigm, Viatris |
| Montier C | ≥ 5 | 13.4 % | red at 6 with growth < 25 %, or ≥ 5 with price/sales > 2 (Montier's pairing, needs prices); 5 = amber | ≤ 3.1 % (without the P/S branch) | Broadcom, Garmin, KLA, Lululemon… |
| Debt/EBITDA | > 4× | 18.5 % | > 5× (> 6× utilities), or EBITDA ≤ 0 with debt > 10 % of assets; 4–5× amber | 8.8 % | Boeing, Albemarle, Baxter, Dow, CVS |
| Under-investing | capex/D&A < 0.8 | 35 % | only if PP&E > 25 % of assets | 5.1 % | IP, Ball, Las Vegas Sands, E&Ps |
| OCF covers debt (green) | > 20 % | 68.6 % | > 50 % (S&P minimal band) | 29.6 % | — |
| Liquidity tight | CR < 1 & QR < 0.5 | 8.5 % | excl. utilities and negative-working-capital models | 6.7 % | — |
| Piotroski weak / strong | ≤ 2 / ≥ 8 | 0.5 % / 22.4 % | added amber at 3–4; no-COGS companies use operating margin for the margin signal | 7.0 % amber | — |
| Op margin < 50 % of industry (vs Damodaran) | as written | 16.3 % | competitor-set median first; Damodaran fallback = amber context only | — | distributors (CAH, COR), BBY, DELL: business-model mismatch |
| Op margin > 1.5× industry (green) | 3 years | 25.6 % on 1 year | keep the 3-year requirement | — | — |

- The Piotroski distribution in the S&P 500 is centred on 6–7. Montier C is centred on 2–3.
- **Bug found by reading Piotroski's paper against our code:** companies with no COGS line (24 % of the S&P 500) lost the margin point automatically. They now use operating margin; the data guard is `piotroski_no_cogs`.
- Sector percentiles for every metric are in `benchmarks_sp500.json`. These become the "vs sector" threshold layer next to Damodaran's industry medians.

**Stability across years** (`stability_test.json`, S&P 500 non-financials):

| Fiscal year | Altman red | Debt/EBITDA red | Coverage red | S13 2 of 3 | S13 3 of 3 | F ≥ 8 | F ≤ 4 | Montier ≥ 5 |
|---|---|---|---|---|---|---|---|---|
| latest | 3.9 % | 8.8 % | 5.7 % | 5.9 % | 1.5 % | 23 % | 7.5 % | 13.4 % |
| latest − 1 | 3.9 % | 13.1 % | 6.5 % | 7.1 % | 1.3 % | 23 % | 11.9 % | 5.8 % |
| latest − 2 | 5.3 % | 13.5 % | 7.7 % | 8.2 % | 3.2 % | 25 % | 11.3 % | 6.4 % |

The thresholds hold across three years. Montier's jump in the latest year is the AI-boom growth effect, the reason for the growth guard on S08.

**Quarterly view** (`quarterly_test.json`, 372 S&P 500 non-financials, latest quarter × 4 as the site's Quarterly switch annualises):

| | Altman red | Debt/EBITDA red | Coverage red | S13 2 of 3 |
|---|---|---|---|---|
| Annual (latest FY) | 3.8 % | 8.9 % | 5.6 % | 5.9 % |
| Latest quarter × 4 | 3.8 % | 8.6 % | 4.3 % | 4.0 % |

- The totals are similar, but **27 names (7 %) flip their S13 result**: CVS, KHC and VTRS go from 3-of-3 to 0, and Biogen, Humana and MGM go from 0 to 2.
- Part of that is a different period. Most of it is one quarter's impairment or seasonality being multiplied by 4.
- **Rule for phase 2:** flags run on trailing-12-month sums (the last 4 quarters), never on a single quarter × 4. The quarter × 4 view stays a display option only.

### Out-of-sample test on real bankruptcies

`test_failures.py` ran on 46 US Chapter 11 filers from 2015–2024. They include:
- the 2015–16 coal and shale bust;
- the 2017–20 retail collapses (Sears, Pier 1, Fred's);
- telecom and media (Windstream, iHeart, Frontier);
- PG&E, Hertz, J.C. Penney, WeWork, Rite Aid, Spirit and others.

Only the last annual report an investor could have read before the filing was used (year-end + 75 days). Two cases had no usable data (Ultra Petroleum, Cumulus).

| Rule | Bankrupt firms flagged (46) | S&P 500 | All SEC filers (random 400) |
|---|---|---|---|
| Altman distress + stress sign (S03 red) | 85 % | 3.9 % | 40 % |
| Debt/EBITDA > 5×, or EBITDA ≤ 0 with debt > 10 % of assets (D01 red) | 89 % | 8.8 % | 26 % |
| EBIT/interest < 1.5× (D04 red) | 74 % | 5.7 % | 40 % |
| **S13 amber: 2 of those 3** | **89 % (41/46)** | 5.9 % | 33.5 % (> $1B revenue 21.5 %, < $100M 46 %) |
| **S13 red (severity 3): all 3** | **61 %** | **1.5 %** (Centene, CVS, International Paper, Kraft Heinz, Take-Two, Viatris) | 13.8 % (> $1B 8.5 %, < $100M 17 %) |
| Piotroski ≤ 2 / ≤ 4 | 28 % / 67 % | 0.5 % / 7.5 % | 8.8 % / 36 % |
| Revenue shrinking | 65 % | 14.9 % | 35 % |

The random-sample column has no utility exception, which matters little: there are few utilities in a random draw. Financials (SIC 6000–6799) are excluded.

**What the average SEC filer looks like** (`benchmarks_broad.json`, medians by revenue bucket):

| Revenue | Companies | Op margin | Z'' | Piotroski | Operating loss |
|---|---|---|---|---|---|
| < $100M | 161 | −128 % | −5.1 | 4 | 85 % |
| $100M–1B | 109 | 0.5 % | 2.2 | 5 | 49 % |
| > $1B | 130 | 7.4 % | 2.2 | 5.5 | 20 % |

A typical small filer is a cash-burning company: pre-revenue biotech, early-stage tech, shells that survived the SIC filter. Ratio rules built for going concerns say little about these. Their real question is cash runway (rule L-family), so the page should lead with runway when revenue is under $100M and EBITDA is negative.

**The broad sample changed the design.** On the S&P 500 alone, "2 of 3" looked like a clean severity-3 flag (5.9 % with the utility rules). On a random draw of all non-financial SEC filers it fires on a third, because many small listed companies are loss-making and leveraged, and many genuinely are weak. So there are now two tiers (amber at 2 of 3, red at 3 of 3), and the page shows how often the flag fires for companies of the same size.

**Ohlson O on the same groups** (`ohlson_test.py`, three unit readings):

| Reading | Bankrupt (44) | S&P 500 | Random filers |
|---|---|---|---|
| **Paper's: dollars, P > 0.038** | **86 %** (paper: 87.6 %) | **7.6 %** | 49 % |
| dollars, P > 0.5 | 20 % | 1.3 % | 23 % |
| $ thousands, P > 0.5 (earlier workaround) | 82 % | 5.2 % | 43 % |
| $ millions, P > 0.5 (common online) | 100 % | 57 % | 84 % |

- The paper's reading reproduces Ohlson's own hit rate almost exactly.
- The paper's Figure 1 shows failed firms' P spread widely, many below 0.2. That matches the dollars reading (our bankrupt median P 0.24), not $ thousands (0.84).

**Liquidity rules on the same groups** (`liquidity_test.py`):

| Rule | Bankrupt | S&P 500 | Random filers |
|---|---|---|---|
| Runway < 12 months (L06) | 33 % | 5.1 % | 27 % |
| Debt due in 12 months > cash and FCF can't cover it (L04) | 29 % | 8.8 % | 14 % |
| Either, plus weak debt metrics | 48 % | 5.9 % | 19 % |

Neither is a case-breaker alone; large companies roll short-term debt routinely. L06 stays severity 3 only for pre-profit companies, where it is a fact about financing need.

**Going-concern wording in the 10-K** (`going_concern_test.py`, EDGAR full-text search):

| Test | Bankrupt (46, last 15 months) | S&P 500 (147) | Random filers (145) |
|---|---|---|---|
| Exact auditor wording: 'raise(s) substantial doubt about its / the Company's / our ability to continue as a going concern' (F04) | 21.7 % | 0.7 % (EchoStar) | 15.2 % |
| 'Substantial doubt' and 'going concern' anywhere | 43.5 % | 2.7 % | 26.2 % |

- F04 is rare but close to certain, so it keeps severity 3. It does not carry recall: most large bankrupt firms filed without a going-concern note.
- The loose match catches risk-factor boilerplate (TKO, Sempra), so it is not used.
- **Literature check:** about 60 % of bankruptcies in 2000–10 had a going-concern audit opinion first (Carson et al. 2013), and 39 % of bankrupt firms discussed it in MD&A (Mayew et al. 2015), both via [U of T teaching notes](https://utm.utoronto.ca/pac/media/394/download). Our lower 22 % fits a sample of large, debt-heavy filers, but it also means phrase search misses wordings. Phase 2 should parse the auditor's opinion paragraph rather than match fixed phrases.
- Phase 2 reads the auditor's report section and checks for 'alleviated' wording.

**Misses and what they taught:**
- **Hertz:** no current/non-current split, so Altman can't run. There is now a data guard.
- **Bed Bath & Beyond (Z'' 6.0) and Pier 1 (Z'' 2.9):** decades of old retained earnings hid buyback- and loss-driven decay. There is now a treasury-stock adjustment guard. Pier 1 still scored Piotroski 1, so the headline would have shown that red.
- **Sanchez Energy and Aeropostale:** just under the lines (Sanchez 4.3× EBITDA, 1.6× coverage).
- **PG&E:** in production, utilities skip Altman, so PG&E would trip only debt/EBITDA (6.6× vs the 6× utility line), which means 40/46 at amber. Wildfire liability is the kind of risk ratios cannot see.

**Limits:**
- 46 cases is still small and skews to energy and retail.
- Bankruptcy dates were checked against each company's own 8-K Item 1.03 on EDGAR (`ch11_date_check.json`): 46 of 48 match within 0–5 days. PG&E's 14 Jan 2019 8-K announced the intent; the filing date of 29 Jan is correct. Gymboree had no 8-K.
- Alpha Natural's last usable year was 2011, which makes that case weak.

Phase 6 should repeat this on every delisting since 2010.

### Manipulation scores on real fraud and restatement cases

`fraud_test.py` covers 20 SEC enforcement and restatement cases from 2011–2021:
- Kraft Heinz, Under Armour, Hertz, MiMedx, Osiris, Tangoe, Granite, Plug Power, Iconix, Pareteum;
- Roadrunner, GE, Celadon, SAExploration, Synchronoss, Groupon, Mattel, Ebix, Diamond Foods, Weatherford.

It uses the numbers **as first reported in the original 10-K**, before the restatement. The engine's frames hold restated values, so a naive test would be unfair. The control group is each S&P 500 non-financial's latest 10-K.

| Test | Fraud / restatement cases | S&P 500 (and broad control) |
|---|---|---|
| Beneish M > −1.78 | 29 % (4/14) | 3.9 % |
| … and still > −1.78 with sales growth neutralised (new S06 red) | 21 % (3/14) | 1.4 % |
| Dechow F > 1.4 (old S07) | 67 % | **44 %**: useless |
| Dechow F > 1.85 / > 2.45 (paper's bands, new S07) | 25 % / 0 % | 13.4 % / 1.3 % |
| Sloan accruals > 10 % | 0 % | 0.8 % |
| *Broad control: 278–286 random SEC filers* | | Beneish ex-growth **12.2 %** (small 22.5 %, mid 4.9 %, large 7.4 %); Dechow > 2.45 **4.5 %**, > 1.85 11.9 % |

What this shows:
- **Beneish is the better screen** (AUC 0.72 vs 0.65). Its flags in today's S&P 500 are mostly AI-boom chip makers whose sales jumped. Hence the growth-neutralised version, which still flags Super Micro.
- **Dechow at the top-quintile line flags almost every large cap.** Big companies all issue debt or equity, which trips its "issue" term. Moved to the paper's own risk bands, which match the paper's reported rates for normal firms (10 % / 5 %). Severity lowered to 1.
- **The code reproduces the papers.** On random filers, Beneish flags 12.2 % (Beneish's holdout: 13 %) and Dechow > 2.45 flags 4.5 % (paper: 5 %). But that makes the lift over a size-matched control only about 3–4×, so **S06 is now severity 2**: a reason to read the notes, not a verdict.
- **Recall is low.** About 3 of 4 frauds pass every score in their first misstated year. Beneish's own tests count a hit in any year of the violation period, so they report about half. A clean score must never be shown as "no manipulation".
- **Not tested:** Diamond Foods and Weatherford (no original 10-K for those years in XBRL). Only 12–14 cases had full data, which is a small sample.

**Restatements are visible in XBRL.** If a past year's net income changes by more than 1 % between two 10-Ks, that catches 12 of the 20 enforcement cases, against 4.8 % of the S&P 500. The S&P hits are mostly recasts for discontinued operations. One false hit (Groupon) was a ×1000 tagging error. This became rule F09 (amber).

### Bank rules on real data

`bank_calibrate.py` ran on the 13 S&P 500 banks and on 2023 stress cases, as of FY2022, the year bond losses peaked.

| Bank | Unrealised bond losses / tangible equity | What happened |
|---|---|---|
| Charles Schwab | 241 % | deposit flight in 2023, survived |
| **SVB** | **110 %** | **failed, March 2023** |
| US Bancorp, Truist, KeyCorp, BofA | 64–71 % | fine |
| **PacWest** | **37 %** | **sold under stress, 2023** |
| PNC, Fifth Third, Citi, Wells, Citizens, Regions | 34–44 % | fine |
| JPMorgan / M&T | 23 % / 12 % | fine |

- **The original 25 % red line was wrong.** It fired on 11 of 13 healthy banks. Recalibrated: red above 75 %, amber 25–75 %, red at any level when deposits are also running.
- **What really separated SVB is the uninsured-deposit share**: 86 % in SVB's Dec-2022 FDIC call report (the often-quoted ~94 % uses a different base). No bank in the test tags it in XBRL, so it must come from FDIC call reports (free API). Without it, PacWest is indistinguishable from US Bancorp.
- **NYCB** (troubled in Jan 2024) shows no bond-loss problem. Its risk was commercial real estate concentration. The FY2023 data flags it on cost (86 % efficiency) and returns (ROTCE < 0), but by then the trouble was public. A CRE-concentration rule needs call-report data.

### Chart events: pilot test, survivorship-biased

`event_test.py` ran a daily event study on 499 current S&P 500 members, 2005–2026 (Yahoo adjusted prices). Each return is the excess over the average member on the same day.

| Event | Events | 21-day excess | t |
|---|---|---|---|
| Gap up > 5 % on 2× volume | 5,866 | +0.76 % | 3.9 |
| Gap down > 5 % on 2× volume | 6,112 | +0.73 % | 1.7 |
| New 52-week high | 83,451 | −0.17 % | −5.7 |
| New 52-week low | 18,050 | +0.56 % | 2.3 |
| Golden cross / death cross | 7,076 / 7,206 | −0.11 % / −0.15 % | −1.5 / −1.5 |
| 200-day bounce | 33,655 | −0.34 % | −5.5 |
| 1-year volume record (up day) | 4,686 | −0.20 % | −0.6 |
| RSI crosses up through 30 | 25,040 | −0.12 % | 0.0 |
| Bollinger squeeze breakout | 8,308 | −0.20 % | −1.4 |
| 12-1 momentum, top vs bottom decile (monthly) | 262 months | −0.02 %/month | 0.0; −54 % crash in Mar-2009 |

**How to read it:**
- The universe is today's members only. Stocks that crashed and left the index are missing, so bad-news events look too good and good-news events look too weak. This is why 52-week lows "beat" highs. The test therefore **cannot confirm or refute** the A-grade findings (momentum, 52-week-high proximity, insider buying). Their grades stay literature-based.
- **What is robust is the size.** No event moved large-cap returns by more than about 1 % over a month. Mirror pairs (gap up vs gap down, golden vs death cross) are near zero.
- **Product rule:** the morning scanner shows what happened ("hit a 1-year volume record"). It never says "buy".
- **Phase 6** needs survivorship-free prices with delisted names. Norgate, Sharadar and EODHD have them, all paid.

## 8. Competitors and the gap

| Tool | Does | Doesn't (as far as found) |
|---|---|---|
| GuruFocus | GF Score (5 ranks), GF Value, Piotroski/Altman/Beneish, severe/medium warning signs | evidence grades, chart events |
| Simply Wall St | 30+ open-rule checks (snowflake), DCF | forensic models, credit bands |
| Seeking Alpha Quant | 5 factor grades, sector-relative, daily | rule-level explanations |
| InvestingPro | Financial Health (5 components, percentile vs sector), fair value | published weights |
| Stockopedia / Stock Rover | Quality/Value/Momentum ranks; grades and warnings | US depth (Stockopedia), chart events |
| TrendSpider / Finviz / ChartMill / Tickeron | chart scans and patterns, some fundamentals | forensic and credit view |
| New Constructs | forensic-accounting-adjusted ratings | charts, retail price point |
| Macroaxis | Piotroski, Altman, Beneish plus its own 0–100 'Financial Distress Score' (stated not to be a bankruptcy probability) | evidence grades, calibration shown |
| Old School Value / Fintel | F, Z and M scores (OSV: 50,000+ stocks); Fintel quant ranks on Capital IQ data | rule-level flags with evidence, chart events |
| Koyfin / TIKR / Finbox | terminal-style data, screeners (Koyfin: 500+ metrics), charts | rule-level red/green flags |
| AI notes (PineGap, Hudson Labs, Brightwave, Fiscal.ai, AlphaSense, **Fintool**, **Perplexity Finance**) | AI research notes, transcript summaries, mostly institutional | free / retail-friendly with rule-based flags |
| Lithuania / Baltics | **Lightyear AI** (Estonian broker, used in LT; launched 27 Jul 2025: bull/bear summaries, news on big moves, 'why did it move' on the chart); MEXEM broker AI; Enlight Research free Baltic coverage; Nasdaq Baltic fact sheets | no rule-based flags, scores or filing analysis found; no local analysis startup found |

## 9. What this means for the build

- **Phase 1 (Statements page)** can show about 82 metrics from the 20 lines the engine already reads.
  - Another 34 need XBRL tags we can add for free: SG&A, R&D, SBC, dividends, buybacks, goodwill, leases, payables, RPO and more (see `DATA_MAP.md`).
  - Valuation needs prices, and estimates need Yahoo/consensus.
- **Phase 2 rule engine:** the rules file is ready to code against. Tests should include the bankrupt names above plus Wirecard-type cases (non-US, not in SEC data).
- **Known engine gaps found here, to fix in phase 1:**
  - Ford-style custom debt tags;
  - Apple dropping interest expense;
  - cover-page shares missing for multi-class companies (META, FOX);
  - XOM and SYY now map to new holding-company CIKs with no history (follow the predecessor CIK);
  - ZBRA is misread as a bank (`is_bank` needs a materiality test);
  - APA's revenue tag is not recognised;
  - frames hold restated values: fine for the page, but backtests must use as-first-reported values (DATA_MAP point-in-time);
  - 20-F filers could move from Yahoo to SEC `ifrs-full` data (16 of 20 tested have it; DATA_MAP §11).
