# Data audit — 2026-12-21 10:03 UTC

Mode: random sample of 300 (seed 1). Companies: 300. Run time: 276 s.

| Outcome | Companies |
|---|---|
| Checked (SEC statements) | 160 |
| No usable statements in SEC data (funds, shells, new listings) | 92 |
| Foreign filer (site uses Yahoo, not audited) | 48 |

Of 160 checked: **82 pass every check** (51.2%); 56,239 individual tests, 360 failed (0.64%). Failed values are not shown on the site (fail-closed).

## Failures by cause (fix the cause, not the ticker)

| Status | Cause | Companies | Cells | Examples |
|---|---|---|---|---|
| fail | EPS | 57 | 148 | CHRD FY2025: EPS 0.74 x 57,852,000 diluted shares = 42,810,480 vs net income 44,459,000<br>ABUS Q4 2025: EPS -0.01 x 191,599,600 diluted shares = -1,915,996 vs net income -3,756,000<br>RIG Q4 2023: EPS -0.11 x 768,000,000 diluted shares = -84,480,000 vs net income -104,000,000 (to common -104,000,000) |
| fail | SHR | 38 | 157 | CHRD FY2019: shares outstanding 321,231,319 vs diluted shares 21,000,133 (x15.30)<br>APSI FY2012: shares outstanding 8,951,351 vs diluted shares 59,066,942 (x0.15)<br>VPRB FY2022: shares outstanding 578,723 vs diluted shares 88,804,035 (x0.01) |
| fail | PART · Current Liabilities | 5 | 31 | LDDD FY2021: Current Liabilities 858,834 > Total Liabilities 848,002<br>SNTL FY2024: Current Liabilities 5,082,615 > Total Liabilities 4,889,260<br>ANIX FY2018: Current Liabilities 1,265,111 > Total Liabilities 1,013,734 |
| fail | SIGN · Revenue | 5 | 6 | ZICX Q1 2026: Revenue is negative (-2,287)<br>ALDS Q2 2024: Revenue is negative (-1,170)<br>SCNX Q4 2025: Revenue is negative (-168,699) |
| fail | SIGN · COGS | 4 | 5 | ATOS Q4 2015: COGS is negative (-3,243,660)<br>ERNA Q3 2024: COGS is negative (-60,000)<br>ALDS Q3 2024: COGS is negative (-1) |
| fail | PART · Total Debt | 3 | 4 | NGTF FY2021: Total Debt 2,511,214 > Total Liabilities 462,703<br>GWSO FY2022: Total Debt 600,000 > Total Liabilities 432,855<br>NIKA FY2023: Total Debt 203,490 > Total Liabilities 101,745 |
| fail | PART · Inventory | 2 | 2 | NGTF FY2023: Inventory 276,202 > Current Assets 175,410<br>SRCO FY2022: Inventory 8,422 > Current Assets 317 |
| fail | BAL | 2 | 2 | SNTL Q2 2024: assets 2,975,866 vs liabilities + equity 3,162,062 (gap -6.3%)<br>FIP FY2021: assets 2,478,399,000 vs liabilities + equity 3,151,061,000 (gap -27.1%) |
| fail | PART · Cash | 1 | 1 | PLAG FY2022: Cash 93,487,000 > Current Assets 13,834,973 |
| fail | PART · Goodwill | 1 | 2 | ALDS FY2026: Goodwill 2,696,018 > Total Assets 69,827 |
| fail | QSUM · Depreciation | 1 | 1 | SPB Q4 2023, Q1 2024, Q2 2024, Q3 2024: Depreciation: quarters Q4 2023, Q1 2024, Q2 2024, Q3 2024 add up to 57,200,000, FY2024 is 101,800,000 (-43.8%) |
| fail | QSUM · COGS | 1 | 1 | CDNL Q1 2025, Q2 2025, Q3 2025, Q4 2025: COGS: quarters Q1 2025, Q2 2025, Q3 2025, Q4 2025 add up to 348,994,904, FY2025 is 359,897,579 (-3.0%) |
| warn | NEGREV | 4 | 6 | STEP FY2023: revenue filed as negative (-67,574,000)<br>UCB Q3 2026: revenue filed as negative (-11,966,000)<br>MGAM FY2022: revenue filed as negative (-1,101,684) |
| warn | OI | 4 | 7 | RWAX Q4 2023: operating income 943,259 > revenue 721,488<br>FIP Q1 2025: operating income 121,762,000 > revenue 96,161,000<br>MLM Q1 2024: operating income 1,421,000,000 > revenue 1,056,000,000 |

Check definitions:

- **BAL** (fail): Total assets = total liabilities + equity (within 1 %)
- **PART** (fail): A part is not bigger than its whole (cash, receivables, inventory <= current assets <= total assets...)
- **SIGN** (fail): Values that cannot be negative are not negative (revenue, assets, shares, capex)
- **NEGREV** (warn): Negative revenue as filed (possible for asset managers reversing fees)
- **QSUM** (fail): The four quarters add up to the fiscal year (revenue, income, cash flow lines)
- **EPS** (fail): Diluted EPS x diluted shares = net income to common shareholders (cent rounding + 2 %)
- **SHR** (fail): Shares outstanding within 3x of the diluted share count (share-class / scale errors)
- **OI** (warn): Operating income is not bigger than revenue

Not covered: values the site fills from Yahoo, foreign (20-F/40-F) filers, prices and market data.
