# Data audit — 2026-12-21 09:05 UTC

Mode: random sample of 300 (seed 1). Companies: 300. Run time: 232 s.

| Outcome | Companies |
|---|---|
| Checked (SEC statements) | 160 |
| No usable statements in SEC data (funds, shells, new listings) | 92 |
| Foreign filer (site uses Yahoo, not audited) | 48 |

Of 160 checked: **77 pass every check** (48.1%); 56,236 individual tests, 390 failed (0.69%). Failed values are not shown on the site (fail-closed).

## Failures by cause (fix the cause, not the ticker)

| Status | Cause | Companies | Cells | Examples |
|---|---|---|---|---|
| fail | EPS | 58 | 144 | CHRD FY2025: EPS 0.74 x 57,852,000 diluted shares = 42,810,480 vs net income 44,459,000<br>ABUS Q4 2025: EPS -0.01 x 191,599,600 diluted shares = -1,915,996 vs net income -3,756,000<br>RIG Q4 2023: EPS -0.11 x 768,000,000 diluted shares = -84,480,000 vs net income -104,000,000 (to common -104,000,000) |
| fail | SHR | 38 | 161 | CHRD FY2019: shares outstanding 321,231,319 vs diluted shares 21,000,133 (x15.30)<br>APSI FY2012: shares outstanding 8,951,351 vs diluted shares 59,066,942 (x0.15)<br>VPRB FY2022: shares outstanding 578,723 vs diluted shares 88,804,035 (x0.01) |
| fail | BAL | 12 | 24 | PED FY2022: assets 116,110,000 vs liabilities + equity 117,361,000 (gap -1.1%)<br>RWAX Q2 2024: assets 3,336,850 vs liabilities + equity 3,625,396 (gap -8.6%)<br>SCTH FY2023: assets 24,217 vs liabilities + equity 321,959 (gap -1229.5%) |
| fail | SIGN · Revenue | 6 | 8 | PRSU Q4 2023: Revenue is negative (-596,716,000)<br>SNTL Q4 2024: Revenue is negative (-4,025,410)<br>ZICX Q1 2026: Revenue is negative (-2,287) |
| fail | PART · Current Liabilities | 6 | 32 | LDDD FY2021: Current Liabilities 858,834 > Total Liabilities 848,002<br>SNTL FY2024: Current Liabilities 5,082,615 > Total Liabilities 4,889,260<br>ANIX FY2018: Current Liabilities 1,265,111 > Total Liabilities 1,013,734 |
| fail | SIGN · COGS | 5 | 6 | ATOS Q4 2015: COGS is negative (-3,243,660)<br>ERNA Q3 2024: COGS is negative (-60,000)<br>ALDS Q3 2024: COGS is negative (-1) |
| fail | PART · Total Debt | 3 | 4 | NGTF FY2021: Total Debt 2,511,214 > Total Liabilities 462,703<br>GWSO FY2022: Total Debt 600,000 > Total Liabilities 432,855<br>NIKA FY2023: Total Debt 203,490 > Total Liabilities 101,745 |
| fail | PART · Inventory | 2 | 2 | NGTF FY2023: Inventory 276,202 > Current Assets 175,410<br>SRCO FY2022: Inventory 8,422 > Current Assets 317 |
| fail | PART · Goodwill | 2 | 4 | ALDS FY2026: Goodwill 2,696,018 > Total Assets 69,827<br>UCB FY2024: Goodwill 907,090,000,000 > Total Assets 27,720,258,000 |
| fail | PART · Equity | 1 | 2 | SCTH FY2023: Equity 148,871 > Total Assets 24,217 |
| fail | QSUM · Depreciation | 1 | 1 | SPB Q4 2023, Q1 2024, Q2 2024, Q3 2024: Depreciation: quarters Q4 2023, Q1 2024, Q2 2024, Q3 2024 add up to 57,200,000, FY2024 is 101,800,000 (-43.8%) |
| fail | QSUM · Revenue | 1 | 1 | JANL Q4 2023, Q1 2024, Q2 2024, Q3 2024: Revenue: quarters Q4 2023, Q1 2024, Q2 2024, Q3 2024 add up to 171,801,000, FY2024 is 159,958,000 (+7.4%) |
| fail | QSUM · COGS | 1 | 1 | CDNL Q1 2025, Q2 2025, Q3 2025, Q4 2025: COGS: quarters Q1 2025, Q2 2025, Q3 2025, Q4 2025 add up to 348,994,904, FY2025 is 359,897,579 (-3.0%) |
| warn | OI | 9 | 18 | RWAX Q4 2023: operating income 943,259 > revenue 721,488<br>NGTF Q2 2024: operating income 177,948 > revenue 78,849<br>WLKP FY2020: operating income 352,988,000 > revenue 78,425,000 |
| warn | NEGREV | 4 | 6 | STEP FY2023: revenue filed as negative (-67,574,000)<br>UCB Q3 2026: revenue filed as negative (-11,966,000)<br>MGAM FY2022: revenue filed as negative (-1,101,684) |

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
