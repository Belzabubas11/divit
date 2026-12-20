# Research coverage: rule book, phase 0 (2026-12-20)

## Covered, by ring

**Ring 1: direct (what analysts compute)**
- 192 metrics in 25 groups. Sources:
  - CFA curriculum ratio families;
  - sell-side and credit practice;
  - S&P corporate methodology (Tables 17–19, verified);
  - Simply Wall St's open rule set (verified);
  - Damodaran industry data (Jan 2026).
- Scoring models were checked against primary papers or two secondary sources:
  - primary: Piotroski, Altman Z'', Beneish (Beneish-Lee-Nichols 2013), Dechow F, Montier C, Ohlson O, McLean-Pontiff;
  - secondary only: Mohanram G (Stockopedia, CXO; free copy found only on an unofficial host, not used), Sloan.
- Industry KPIs: banks, insurers, REITs, SaaS, retail, energy, airlines, telecom, semis, industrials, pharma, autos.

**Ring 2: same goal, different method**
- Chart-event scanning: TrendSpider scan definitions, ChartSchool defaults, CXO cross stats, Bulkowski (secondary).
- Factor-decay evidence (McLean-Pontiff, from the paper), used to grade every rule A–D.
- Filing events: 8-K item 4.01, 4.02 and 5.02, NT 10-K, CORRESP.

**Ring 3: adjacent tools**
- Scoring tools: GuruFocus (GF Score, warning signs), Simply Wall St, Seeking Alpha Quant, InvestingPro Financial Health, Stockopedia, Stock Rover.
- Chart tools: TrendSpider, Finviz, ChartMill, Tickeron.
- Forensic and AI tools: New Constructs; AI-note tools PineGap, Hudson Labs, Brightwave, Fiscal.ai, AlphaSense and Bloomberg ASKB.

**Ring 4: small, local and early**
- Lithuania:
  - university theses (VU, VLE);
  - broker tools (MEXEM, Revolut, Admiral);
  - Startup Lithuania and Invest Lithuania fintech overviews (231 Vilnius fintechs);
  - Nasdaq Baltic research (Enlight Research free coverage, EBRD SME reports, Morningstar fact sheets).
- Baltic: Estonian and Latvian searches (2). The nearest player is [Lightyear AI](https://lightyear.com/en-eu/blog/ai-powered-market-intelligence-for-every-investor) (Estonian broker, July 2025): AI bull/bear and news summaries, but no flags, scores or filing analysis. Latvian results were theses only ([LU](https://dspace.lu.lv/handle/7/66360)).
- **"No Lithuanian startup does this":** 6 searches tried to disprove it, 2 of them in Lithuanian ("akcijų analizės platforma dirbtinis intelektas…", "lietuviška programėlė akcijų vertinimas Piotroski Altman…"). None found a counter-example. The only hits were theses ([KTU](https://epubl.ktu.edu/object/elaba:16109213/16109213.pdf), [VU](https://epublications.vu.lt/object/elaba:277672529/)) and non-finance AI startups. Fintel already shows Piotroski for Baltic names such as [Artea bankas](https://fintel.io/sps/de/zh5). It stays a claim, not a fact.

## Tested on real data (second pass)

| Test | Result | File |
|---|---|---|
| 389 S&P 500 non-financials, ~45 metrics | sector percentiles; 9 noisy rules re-thresholded | `benchmarks_sp500.json`, `flag_rates.json` |
| 46 US bankruptcies 2015–24, last report before filing | distress pattern (2 of 3) catches 89 %, severe (3 of 3) 61 %; fires 5.9 % / 1.5 % on the S&P 500 | `failure_test.json` |
| 13 S&P banks + SVB, PacWest, Schwab, NYCB | bond-loss rule recalibrated (25 % → 75 %); uninsured deposits need FDIC data | `bank_test_FY2022.json`, `bank_test_latest.json` |
| 20 SEC enforcement / restatement cases, numbers as first reported | Beneish recalibrated (growth-neutral), Dechow moved to paper's risk bands; most frauds pass every score | `fraud_test.json` |
| 13 chart events + 2 monthly factors, 499 S&P 500 stocks, 2005–26 | all < ~1 % over 21 days; survivorship-biased, so no regrading | `event_test.json` |
| Ohlson O, three unit readings, on bankrupt / S&P 500 / random | the paper's reading (dollars, P > 0.038) gives 86 % / 7.6 % / 49 %, matching Ohlson's own 87.6 % | `ohlson_test.json` |
| L04 / L06 liquidity on the 3 groups | weak alone; re-severitied | `liquidity_test.json` |
| F04 going concern via EDGAR full-text search | see RULEBOOK §7 | `going_concern_test.json` |
| Going-concern wording (F04) on bankrupt / S&P 500 / random | exact wording 21.7 % / 0.7 % / 15.2 %; loose match is boilerplate | `going_concern_test.json` |
| Same rules on the latest quarter × 4 | rates similar, 7 % of names flip, so use trailing 12 months | `quarterly_test.json` |
| Same rules on the S&P 500 for the latest 3 fiscal years | stable within a few points; Montier jumps in the latest year | `stability_test.json` |
| 400 random non-financial SEC filers | 2-of-3 distress fires on 33.5 % (small caps 46 %), which led to the 2-tier S13 | `broad_sample.json` |
| SEC tag coverage, 44 companies × 11 sectors | 29 extra tags measured | `coverage_result.json` |

### Cross-check against an independent site (GuruFocus, public pages, snapshot dates vary, trailing 12 months)

| | Our Piotroski | GuruFocus | Our Beneish M | GuruFocus |
|---|---|---|---|---|
| Apple FY2026 | 9 | 9 | −2.52 | −2.47 / −2.48 |
| Coca-Cola FY2025 | 7 | 8 | −2.35 | −2.68 (13-year range −2.99 to −2.37) |

- Apple matches.
- Coca-Cola differs by 1 F point and 0.3 on M. The likely causes are a different period (fiscal year vs trailing 12 months) and different variable choices. This is unverified: GuruFocus does not publish its inputs.
- Sources: [AAPL M-score](https://www.gurufocus.com/term/mscore/AAPL), [AAPL summary](https://www.gurufocus.com/stock/AAPL/summary), [KO M-score](https://gurufocus.com/term/mscore/KO), [KO summary](https://m.gurufocus.com/stock/KO/summary).

## Errors found and fixed by the second pass

1. Simply Wall St's reserves check is provisions vs write-offs, not allowance vs NPL (K07).
2. Simply Wall St's insider check is sales > purchases, not 1 % of shares (T10).
3. Six metric-group counts in the book were wrong.
4. The Damodaran ROC page is dated Jan 2025, not 2026.
5. The bank bond-loss threshold of 25 % fired on 85 % of healthy banks in 2022.
6. Five rules fired on 11–75 % of the S&P 500. All were re-thresholded.
7. The "first with combined forensic scores" claim was false: GuruFocus has it.
8. SVB's uninsured share is 86 % in the FDIC call report, against the commonly quoted ~94 %. The discrepancy is flagged.
9. Dechow F at the top-quintile line (1.4) fired on 44 % of the S&P 500. It was moved to the paper's own risk bands (1.85 / 2.45).
10. A first bank run showed 0 % bond losses for every bank. It was a tag bug in my test script, found and fixed.
11. In `calibrate.py`, ROIC's prior-year invested capital did not subtract investments. Fixed and re-run: 110 ROIC values moved slightly; the only rate that moved was R01, 62.0 → 62.2 %.
12. Altman Z'' coefficients are now read in the primary source (Altman 2000). The 1.1 / 2.6 zones are not in that paper's text. Its Table 7 rating map (EM = Z'' + 3.25) puts them at about B+/B and BBB, so they are now anchored to a primary table rather than to secondary sources alone.
13. Reading Piotroski's paper against our code showed that companies with no COGS line lost the margin point automatically (24 % of the S&P 500). Fixed; the S&P strong-F rate went from 18.5 to 22.4 %, and bankrupt firms with F ≤ 4 from 70 to 67 %.
14. The distress rule looked clean on the S&P 500 but fired on 33.5 % of a random SEC sample. It was split into amber (2 of 3) and red (3 of 3). The test also counted 'EBITDA ≤ 0' as a debt red with no debt; it now needs debt > 10 % of assets, matching the rule text.
15. On random SEC filers our Beneish and Dechow code reproduces the papers' base rates (12.2 % vs 13 %; 4.5 % vs 5 %), but Beneish's lift is only about 3–4×. S06 was lowered from severity 3 to 2.
16. Ohlson O's asset unit. With $ millions it flags 57 % of the S&P 500. **Corrected again after reading the paper itself:** assets are in dollars and the cutoff is 0.038. That catches 86 % of bankrupt firms (Ohlson: 87.6 %) and 7.6 % of the S&P 500. My first fix ($ thousands at 0.5) was a workaround, not the model. The rule stays at severity 2.
17. The liquidity rules L04 and L06 were severity 3 but caught only 29–33 % of bankrupt firms and fired on 5–9 % of the S&P 500. L04 is now severity 2, and L06 is severity 3 only for pre-profit companies.
18. The claim in DATA_MAP that a restatement flag is cheap has now been tested: a recast of past net income catches 12/20 enforcement cases vs 4.8 % of the S&P 500. Added as rule F09.
19. Montier's own note gives no number for 'high asset growth' (the 10 % is GMT's), and it recommends pairing the score with P/S > 2. S08 now uses that.
20. Audit of the 8 evidence-A rules: the estimate-revision rules (T04/T05) had no source listed. Added Chan, Jegadeesh & Lakonishok 1996 (abstract level, ◐).
21. Link check of the 99 URLs in SOURCES.md (2026-12-20): 76 return 200. 17 refuse scripts (403: SEC, S&P, GuruFocus, Alpha Architect…; all read earlier in a browser or a fetch). 5 timed out (FRED, Business Wire, VU repository, WallStreetMojo). 1 returns 404: the Herb Greenberg post. It is still indexed by search with the same 38-crosses figure, so the link stays.
22. KO Piotroski 7 (ours) vs 8 (GuruFocus) was traced signal by signal. A hand recompute gives 7 too. The two misses are accruals (FY2025 operating cash flow below net income) and asset turnover. GuruFocus likely uses trailing-12-month or quarterly data, which can flip one borderline signal. This is not a bug.
23. Chapter 11 dates were second-sourced against EDGAR 8-K Item 1.03: 46 of 48 match within 5 days, and the 2 exceptions are explained (RULEBOOK §7 limits).
24. The 20 fraud cases were second-sourced on EDGAR. 16 filed an 8-K Item 4.02 (non-reliance) or a restating 10-K/A. The other 4 match their case notes: Under Armour and GE were SEC disclosure charges with no restatement, Groupon fixed Q4 2011 before its first 10-K, and Ebix was an auditor resignation. An independent recount of F09 (my own simpler window, net income only) gives 11/20 instead of 12/20:
    - 10 of the 16 true restaters are caught. The 1 non-restater hit is GE (a recast for discontinued operations).
    - Missed restaters: Osiris, Tangoe and Celadon (delisted before a restated 10-K was filed), Diamond Foods (no XBRL), and Kraft Heinz and Hertz (restated through other lines or tags).
    - So F09 is a restatement detector at about 60 % recall. It is not a fraud detector.
25. Name check of competitors: Macroaxis, Koyfin, TIKR, Finbox, Fintool and Perplexity Finance were missing and are now added (§8). Danelfin returned nothing useful. Macroaxis is the closest to the rule book (it shows all three scores plus a distress score), but it publishes no calibration or evidence grades.
26. The going-concern test first missed the 'our ability' wording, which is common. Adding it raised the bankrupt hit rate from 17.4 % to 21.7 % (Linn Energy, iHeartMedia). F04 is now defined by exact wording, because the loose match is risk-factor boilerplate (2.7 % of the S&P 500).
27. The going-concern rates were compared with the literature (about 60 % of bankruptcies preceded by a going-concern opinion, Carson et al. 2013). Ours are lower (22 % exact, 44 % loose), which shows the limits of phrase search. F04 stays a precision flag, and parsing the opinion paragraph is a phase-2 item.

## Not covered

- **Sources I could not reach:**
  - The S&P and Bulkowski originals were blocked (403). S&P was verified via KY PSC testimony instead; Bulkowski stays secondary. Piotroski was later found on a university mirror and read.
  - FactSet's methodology returned 404.
  - Paywalled: Morningstar moat methodology, Zacks Rank details, MSCI/Moody's credit models, Bloomberg/FactSet field definitions.
- **Not yet tested on data:**
  - SaaS KPIs are now measured in 10-K text: NRR 20 %, ARR 36 %, RPO 88 % of S&P software companies. Extraction itself is not built yet. Insurers and REITs were tag-checked: the combined ratio, FFO and occupancy are not usable from XBRL (DATA_MAP §8–10).
  - Chart events on survivorship-free data: the pilot used current members only and is biased; the grades stay literature-based.
- **Not done:**
  - A survivorship-free universe (delisted companies since 2010).
  - Rules calibrated on non-US filers (IFRS tag coverage itself is now measured: 16 of 20 large foreign filers, most lines 80–100 %; DATA_MAP §11).
  - Full quarterly calibration. A first check is done: quarter × 4 matches annual rates overall but flips 7 % of names, so flags must use trailing 12 months (`quarterly_test.json`).
- **Search languages:** English, Lithuanian, Estonian, Latvian and German, one search each for the last three. The German search found explainers ([DeltaValue](https://www.deltavalue.de/piotroski-f-score/)) and English tools ([Fintel quant models](https://fintel.io/de/quant-models), [Old School Value](https://www.oldschoolvalue.com/piotroski-score/)), but no German tool combining flags. Old School Value and Fintel were not in §8 and are now added.

## Engine bugs found (not fixed: the engine is phase 1)

- XOM and SYY map to new holding-company CIKs with no history.
- APA has no revenue tag the engine recognises.
- ZBRA is read as a bank (the only one of 389 S&P 500 non-financials; checked).
- Silvergate returns no bank frame.
- Hertz has no classified balance sheet.
- HONA, SKYD and VYLR have no annual data.

## Confidence

| Part | Confidence | Why |
|---|---|---|
| Formulas and model coefficients | High | Piotroski, Altman Z'', Beneish (via Beneish-Lee-Nichols 2013), Dechow, Montier, Ohlson and McLean-Pontiff read in primary sources |
| S&P bands, Simply Wall St rules | High | primary documents |
| Calibrated thresholds | Medium | three fiscal years checked for stability; S&P 500 + 400 random filers as controls; 46 bankruptcies; 14–18 usable fraud cases |
| Evidence grades A–D | Medium | abstracts and papers; replication literature mixed |
| Chart-event evidence | Low–medium | mostly practitioner sources (C/D grades) |
| Competitor map | Medium | public pages only; no paid trials |
| Lithuanian / Baltic gap | Medium–low | absence of evidence, not proof |
