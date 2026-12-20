# Data map: where each input comes from

| Source | Cost | Gives | Metrics that need it |
|---|---|---|---|
| **Engine today** (SEC XBRL, 20 lines) | free | revenue, COGS, operating income, interest, net income, D&A, cash, receivables, inventory, current assets, PP&E, total assets, current liabilities, total debt, total liabilities, equity, retained earnings, diluted shares, OCF, capex | 82 (`data: have`) |
| **More SEC XBRL tags** | free | SG&A, R&D, SBC, pre-tax income, tax, dividends, DPS, buybacks, issuance, payables, goodwill, intangibles, leases, interest paid, acquisitions, RPO, deferred revenue, AOCI | 34 (`sec+`) |
| **Prices** (Yahoo now; paid feed later) | free / ~$30–100 per month | daily OHLCV, market cap | 31 (`price`), all chart events |
| **Estimates** (Yahoo consensus now) | free, patchy | EPS/revenue consensus, revisions, dispersion, surprises | 7 (`est`) |
| **EDGAR filings & ownership** | free | Form 4 insiders ([SEC insider-transaction data sets](https://www.sec.gov/data-research/sec-markets-data/insider-transactions-data-sets), quarterly bulk TSV), 13F ([data sets](https://www.sec.gov/data-research/sec-markets-data/form-13f-data-sets)), 13D/G, 8-K items, NT filings, comment letters; [FINRA short interest](https://www.finra.org/finra-data/browse-catalog/equity-short-interest/data) (twice a month); 10-K text via [EDGAR full-text search](https://www.sec.gov/edgar/search/) | 9 (`own`) |
| **Text: releases, 10-K, calls** | free to read, AI cost to parse | segment data, KPIs (ARR, NRR, comps, CET1, combined ratio, load factor…), adjusted EPS, guidance, going-concern / material-weakness text | 29 (`kpi`) |

## Measured SEC coverage of the extra tags

The `check_coverage.py` test ran on 2026-12-20. It counted companies that have a value for a period ending on or after 2025-01-01, out of 44 S&P 500 companies (4 per GICS sector, spread alphabetically). Output is in `coverage_result.json`.

| Input | Coverage | Who is missing (and why) |
|---|---|---|
| Operating lease liability | 100 % | — |
| AOCI | 100 % | — |
| Pre-tax income | 95 % | LITE, INVH (tag variants: add more PRETAX tags) |
| Income tax | 95 % | REITs (pay little tax) |
| Stock-based comp | 91 % | KMI, CB, EME, DLR (other tag names) |
| Interest paid (cash) | 91 % | AAPL, DDOG, RDDT |
| Goodwill | 89 % | E&P, utilities, Apple (genuinely none or not split out) |
| Lease cost | 89 % | |
| SG&A | 86 % | utilities, PGR (different income-statement format) |
| Intangibles | 84 % | |
| Debt issued | 82 % | net-cash companies (none issued: correct) |
| Accounts payable | 80 % | insurers, REITs (combined lines) |
| Debt due < 1 year | 77 % | none due, or custom tags |
| Dividends paid / DPS | 75 % / 73 % | non-payers (correct) |
| Buybacks | 75 % | non-buyers (correct) |
| Debt repaid | 66 % | |
| Deferred revenue | 66 % | consumer staples, energy, insurers (not material) |
| Acquisitions | 59 % | no deals that year (correct) |
| Change in receivables / inventory | 59 % / 57 % | mixed tag names; compute from the balance sheet instead |
| Gross PP&E | 57 % | **thin.** Montier/Beneish depreciation tests fall back to D&A / net PP&E |
| Stock issued | 55 % | use the diluted share-count change instead (already have) |
| R&D | 48 % | only companies that do R&D (correct) |
| Preferred stock | 48 % | most have none (correct) |
| Advertising | 36 % | **thin.** Mohanram's advertising signal will be missing for most |
| RPO (backlog) | 25 % | software / industrials only (correct) |
| Sales & marketing (separate line) | 18 % | most report one SG&A line; the SaaS magic number is limited to software |
| Shares outstanding (cover page) | 82 % | multi-class (META, FOX, ABNB…): the class split is in dimensions the company-facts API drops; use diluted shares |

"Correct" means the company genuinely has nothing to report: missing is the right answer, and the rule simply skips.

## Engine gaps found while testing the scores

1. **Custom debt tags.**
   - Problem: Ford reports its debt under its own namespace, so `Total Debt` reads 0.
   - Fix (phase 1): fall back to `ProceedsFromIssuanceOfLongTermDebt`/`RepaymentsOfLongTermDebt` to detect the gap, and read the company's own `f:`-namespace debt tags. Until then the D-rules carry a `debt_known` guard.
2. **Lines a company stops reporting.**
   - Problem: Apple no longer shows interest expense.
   - Fix: treat it as missing, not zero.
3. **Delisted companies.**
   - Problem: they drop out of SEC's ticker list (WBA after going private; BBBY, RAD, WE).
   - Fix: keep a CIK map for history and backtests. The test used CIKs 886158, 84129 and 1813756.
4. **Re-registered holding companies.**
   - Problem: the SEC ticker map now points XOM to *ExxonMobil Holdings Corp* (CIK 2115436) and SYY to *Sysco Holdings Corp* (CIK 2134688). These are new registrants with almost no XBRL history (Sysco's has no us-gaap facts at all), so `from_sec` returns None and the page falls back to Yahoo.
   - Fix: keep a predecessor-CIK map and merge the old CIK's facts. Found in the S&P 500 calibration run on 2026-12-20.
5. **False bank detection.**
   - Problem: `is_bank()` only checks that `Deposits` and `InterestIncomeExpenseNet` were tagged in the last 2 years. Zebra Technologies tagged both in 2024 (a small deposits asset), so ZBRA is analysed as a bank with FY2014–15 data.
   - Fix: also require deposits > 30 % of liabilities, or a loans tag.
6. **APA**: no annual revenue tag the engine recognises. E&P companies may use other tags; check before phase 1.
7. **Banks** already use a separate path, but:
   - **Uninsured deposits and CRE concentration** are not in XBRL for any of the 13 S&P banks tested. They come from FDIC call reports: free [FDIC BankFind API](https://api.fdic.gov/banks/docs/) — tested: `financials` endpoint, fields DEPUNINS/DEP/ASSET by CERT, quarterly, per bank subsidiary, so they need mapping to the holding company.
   - **CET1** is also not in us-gaap XBRL. It is in the 10-K text and in FR Y-9C (FFIEC NIC, free).
   - **Silvergate** returned no bank frame: some banks need extra tag variants.
8. **Insurers** (17 S&P insurers, 7 large P&C checked by hand):
   - Premiums are tagged for 100 %; losses, acquisition costs, reserves and investment income for 94 %.
   - **The combined ratio cannot be rebuilt from tags.** Expense tags vary; Travelers computed at 81.1 % vs 92.5 % reported ([Business Wire](https://www.businesswire.com/news/home/20250120457726/en/Travelers-Reports-Exceptional-Fourth-Quarter-and-Full-Year-Results)). Take the reported figure from the earnings 8-K.
   - Prior-year reserve development is in Schedule VI tags for 5 of 7.
9. **SaaS KPIs** (EDGAR full-text search, latest 10-Ks of 25 S&P 500 software and internet companies):
   - Net revenue retention is disclosed in 20 % of them. ARR is in 36 %. RPO appears in the text of 88 % (the XBRL tag covers only 25 %).
   - NRR mostly lives in earnings slides, not filings.
10. **REITs** (30 S&P REITs):
   - FFO/AFFO tagged: 0 %. Occupancy: 3 %. Dividends per share: 87 %.
   - Real-estate D&A: 80 %. Gains on sale: 37 %.
   - Build our own NAREIT-style FFO where possible; otherwise extract it from text.
   - Insurers and REITs also have no gross margin, and their payables are combined with other lines.
11. **Foreign filers (20-F / 40-F)**, measured on 20 large ones:
    - 16 tag in `ifrs-full`. The other 4 (ASML, ARM, MELI, SE) use us-gaap.
    - IFRS line coverage (FY2024+): net income, cash, total assets, operating cash flow and receivables 100 %; current assets/liabilities, equity, debt and interest 94 %; revenue and shares 88 %; operating profit 81 %; inventory 75 %; depreciation 69 %; COGS 62 % (many present expenses by nature); capex 44 % (tag variants to add).
    - Values come in the reporting currency (TWD, DKK, EUR, GBP…).
    - **Phase 1:** an `ifrs-full` tag map could replace Yahoo for most 20-F filers. That would add filing links and the same point-in-time history as US companies.

## Point-in-time rule (needed for phase 3/6)

- Every stored value keeps its `filed` date from company facts. A backtest may use a number only from the day after it was filed. Restated numbers do not overwrite old ones.
- **Proven needed (fraud test, 2026-12-20).** `sec_loader._latest` keeps the latest-filed value for each period, so engine frames show restated numbers. A fraud or backtest run on those would see the corrected history, not what investors saw. `rulebook/fraud_test.py` shows the fix: read every value from the accession of the original 10-K (`values(facts, accn)`), using the comparatives in that same filing.
- Corollary: the Statements page should show *latest* numbers (correct for analysis) and mark years that were restated. A restatement flag is cheap: the same period carrying different values in two 10-Ks. **Tested:** it catches 12 of 20 enforcement cases vs 4.8 % of the S&P 500 (rule F09). Guard against ×1000 tag-scaling errors.
- Consensus and short-interest data need the same as-of stamp. Free Yahoo data has no history of past consensus, so phase 6 revision tests need a paid estimates history or our own daily snapshots starting now.
