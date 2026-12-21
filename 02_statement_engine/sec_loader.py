"""Statements straight from SEC filings: the XBRL 'company facts' every 10-Q and 10-K carries
(https://www.sec.gov/search-filings/edgar-application-programming-interfaces). Free, official, ~5 years of
quarters and years. Output: the engine's 20 rows x periods (raw currency units), like yf_loader.

The SEC requires a contact in the User-Agent of automated requests ("Name email@domain"). It is read from the
SEC_USER_AGENT environment variable; without it from_sec() raises SecUnavailable and the caller uses Yahoo.
"""
import gzip
import json
import os
import tempfile
import re
import time
import urllib.parse
import urllib.request
from datetime import date, timedelta

import numpy as np
import pandas as pd

TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"
SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
NAME_SEARCH_URL = "https://efts.sec.gov/LATEST/search-index?keysTyped={q}"   # EDGAR's company-name lookup
CACHE_DIR = os.path.join(tempfile.gettempdir(), "divit_sec")
CACHE_HOURS = 12
N_QUARTERS, N_YEARS = 12, 6        # 12 quarters = 3 TTM years for the metrics; the page shows 8

# engine row -> priority-ordered XBRL tags (first tag with a value for a period wins, period by period)
FLOW = {
    "Revenue": ["RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "SalesRevenueNet",
                "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueGoodsNet",
                "Revenue", "RevenueFromContractsWithCustomers"],
    "COGS": ["CostOfRevenue", "CostOfGoodsAndServicesSold", "CostOfGoodsSold", "CostOfSales",
             "CostOfGoodsAndServiceExcludingDepreciationDepletionAndAmortization"],
    "Operating Income": ["OperatingIncomeLoss", "ProfitLossFromOperatingActivities"],
    "Interest Expense": ["InterestExpense", "InterestExpenseNonoperating", "InterestExpenseDebt",
                         "InterestAndDebtExpense", "FinanceCosts"],
    # attributable to the company's shareholders first; ProfitLoss (incl. minority interests) only as a last resort
    "Net Income": ["NetIncomeLoss", "ProfitLossAttributableToOwnersOfParent",
                   "NetIncomeLossAvailableToCommonStockholdersBasic", "ProfitLoss"],
    "Depreciation": ["DepreciationDepletionAndAmortization", "DepreciationAmortizationAndAccretionNet",
                     "DepreciationAndAmortization", "Depreciation", "DepreciationAndAmortisationExpense"],
    "Operating Cash Flow": ["NetCashProvidedByUsedInOperatingActivities",
                            "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",
                            "CashFlowsFromUsedInOperatingActivities"],
    "Capex": ["PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets",
              "PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities",
              "PaymentsToExploreAndDevelopOilAndGasProperties", "PaymentsToAcquireOilAndGasPropertyAndEquipment"],
}
# a blank line is only "not reported" (= 0) if no tag mentions it; otherwise the company reports it under another
# tag (Exxon: energy inventory + parts; Sysco: net interest) and Yahoo fills it
HINTS = {"Inventory": "Inventor", "Interest Expense": "InterestPaid"}
GROSS_PROFIT = ["GrossProfit"]
# single-step income statements whose revenue line carries the company's own tag (APA "Total revenues and other"):
# revenue = costs and expenses + pre-tax income
COSTS_AND_EXPENSES = ["CostsAndExpenses"]
# companies that report no operating-income line (Eli Lilly): pre-tax income + interest expense stands in
PRETAX = ["IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
          "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments",
          "IncomeLossFromContinuingOperationsBeforeIncomeTaxesDomestic"]
SHARES = ["WeightedAverageNumberOfDilutedSharesOutstanding", "WeightedAverageNumberOfSharesOutstandingBasic"]
INVESTMENTS = ["MarketableSecuritiesCurrent", "ShortTermInvestments", "AvailableForSaleSecuritiesDebtSecuritiesCurrent",
               "OtherShortTermInvestments"]
STOCK = {
    "Cash": ["CashAndCashEquivalentsAtCarryingValue", "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents",
             "CashAndCashEquivalents"],
    "Receivables": ["AccountsReceivableNetCurrent", "ReceivablesNetCurrent", "AccountsNotesAndLoansReceivableNetCurrent",
                    "TradeAndOtherCurrentReceivables"],
    "Inventory": ["InventoryNet", "InventoryFinishedGoodsNetOfReserves", "Inventories"],
    "Current Assets": ["AssetsCurrent", "CurrentAssets"],
    "PP&E": ["PropertyPlantAndEquipmentNet",
             "PropertyPlantAndEquipmentAndFinanceLeaseRightOfUseAssetAfterAccumulatedDepreciationAndAmortization",
             "PropertyPlantAndEquipment"],
    "Total Assets": ["Assets"],
    "Current Liabilities": ["LiabilitiesCurrent", "CurrentLiabilities"],
    "Equity": ["StockholdersEquity", "EquityAttributableToOwnersOfParent",
               "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"],
    "Retained Earnings": ["RetainedEarningsAccumulatedDeficit", "RetainedEarnings"],
}
LIABILITIES = ["Liabilities"]
EQUITY_INCL_NCI = ["StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest", "Equity"]
NCI = ["MinorityInterest"]
LIAB_AND_EQUITY = ["LiabilitiesAndStockholdersEquity"]
TEMP_EQUITY_ALL = ["TemporaryEquityCarryingAmountIncludingPortionAttributableToNoncontrollingInterests"]
TEMP_EQUITY_PARTS = [["TemporaryEquityCarryingAmountAttributableToParent", "TemporaryEquityCarryingAmount"],
                     ["RedeemableNoncontrollingInterestEquityCarryingAmount",
                      "RedeemableNoncontrollingInterestEquityCommonCarryingAmount"]]
DEBT_NONCURRENT = ["LongTermDebtNoncurrent", "LongTermDebtAndCapitalLeaseObligations", "NoncurrentPortionOfNoncurrentBorrowings",
                   "ConvertibleDebtNoncurrent", "ConvertibleNotesPayableNoncurrent"]      # convertibles only (Snowflake)
DEBT_CURRENT = ["LongTermDebtCurrent", "LongTermDebtAndCapitalLeaseObligationsCurrent", "DebtCurrent",
                "ConvertibleDebtCurrent", "ConvertibleNotesPayableCurrent"]
DEBT_TOTAL = ["LongTermDebt", "DebtLongtermAndShorttermCombinedAmount"]          # some filers tag only the total
DEBT_SHORT = ["ShortTermBorrowings", "CommercialPaper", "ShorttermBorrowings"]
# companies with no long-term-debt total (REITs such as Realty Income: notes + term loans + mortgages): one tag per group
DEBT_PARTS = [["NotesPayable", "SeniorNotes", "UnsecuredDebt", "LongTermNotesPayable"], ["LoansPayable", "UnsecuredLongTermDebt"],
              ["SecuredDebt", "SecuredLongTermDebt"], ["ConvertibleNotesPayable"]]


# extra lines for the rule book's metrics (data = 'sec+'): optional, a blank stays blank (the metric shows —).
# Tag lists as measured in rulebook/check_coverage.py on 44 S&P 500 companies.
EXTRA_FLOW = {
    "Pre-tax Income": PRETAX + ["IncomeLossFromContinuingOperationsBeforeIncomeTaxesForeign"],
    "Income Tax": ["IncomeTaxExpenseBenefit"],
    "R&D": ["ResearchAndDevelopmentExpense", "ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost"],
    "SG&A": ["SellingGeneralAndAdministrativeExpense", "GeneralAndAdministrativeExpense"],
    "Sales & Marketing": ["SellingAndMarketingExpense", "SellingExpense"],
    "Advertising": ["AdvertisingExpense", "MarketingAndAdvertisingExpense"],
    "Stock-based Comp": ["ShareBasedCompensation", "AllocatedShareBasedCompensationExpense"],
    "Dividends Paid": ["PaymentsOfDividends", "PaymentsOfDividendsCommonStock", "PaymentsOfOrdinaryDividends"],
    "Buybacks": ["PaymentsForRepurchaseOfCommonStock"],
    "Stock Issued": ["ProceedsFromIssuanceOfCommonStock", "ProceedsFromStockOptionsExercised",
                     "ProceedsFromIssuanceOfCommonStockAndWarrants"],
    "Debt Issued": ["ProceedsFromIssuanceOfLongTermDebt", "ProceedsFromIssuanceOfDebt",
                    "ProceedsFromIssuanceOfSeniorLongTermDebt", "ProceedsFromDebtNetOfIssuanceCosts"],
    "Debt Repaid": ["RepaymentsOfLongTermDebt", "RepaymentsOfDebt", "RepaymentsOfSeniorDebt"],
    "Interest Paid": ["InterestPaidNet", "InterestPaid"],
    "Acquisitions": ["PaymentsToAcquireBusinessesNetOfCashAcquired", "PaymentsToAcquireBusinessesGross"],
    "Lease Cost": ["OperatingLeaseCost", "LeaseCost"],
    "Dividends per Share": ["CommonStockDividendsPerShareDeclared", "CommonStockDividendsPerShareCashPaid"],
    "EPS Diluted": ["EarningsPerShareDiluted", "EarningsPerShareBasicAndDiluted"],
    "Net Income to Common": ["NetIncomeLossAvailableToCommonStockholdersDiluted",
                             "NetIncomeLossAvailableToCommonStockholdersBasic"],
}
EXTRA_STOCK = {
    "Accounts Payable": ["AccountsPayableCurrent", "AccountsPayableAndAccruedLiabilitiesCurrent"],
    "Goodwill": ["Goodwill"],
    "Intangibles": ["IntangibleAssetsNetExcludingGoodwill", "FiniteLivedIntangibleAssetsNet"],
    "Gross PP&E": ["PropertyPlantAndEquipmentGross"],
    "Long-term Debt": DEBT_NONCURRENT,
    "Short-term Debt": ["LongTermDebtCurrent", "LongTermDebtAndCapitalLeaseObligationsCurrent", "DebtCurrent"],
    "Short-term Borrowings": ["ShortTermBorrowings", "CommercialPaper"],
    "Lease Liabilities": ["OperatingLeaseLiability", "OperatingLeaseLiabilityNoncurrent"],
    "Backlog (RPO)": ["RevenueRemainingPerformanceObligation"],
    "Deferred Revenue": ["ContractWithCustomerLiabilityCurrent", "ContractWithCustomerLiability", "DeferredRevenueCurrent"],
    "AOCI": ["AccumulatedOtherComprehensiveIncomeLossNetOfTax"],
    "Preferred Stock": ["PreferredStockValue"],
    "Minority Interest": ["MinorityInterest"],
    "Shares Outstanding": ["CommonStockSharesOutstanding", "SharesOutstanding"],
}
EXTRA_ROWS = list(EXTRA_FLOW) + list(EXTRA_STOCK)

STATEMENT_FORMS = ("10-K", "10-Q", "20-F", "40-F", "10-KT", "10-QT")


class SecUnavailable(Exception):
    """No SEC contact configured, or the SEC did not answer: the caller falls back to Yahoo."""


# ------------------------------------------------------------------ fetching
def _ua():
    ua = os.environ.get("SEC_USER_AGENT", "").strip()
    if "@" not in ua:
        raise SecUnavailable("SEC contact not set (SEC_USER_AGENT)")
    return ua


def _get(url, name):
    path = os.path.join(CACHE_DIR, name)
    try:
        if os.path.exists(path) and time.time() - os.path.getmtime(path) < CACHE_HOURS * 3600:
            with open(path, encoding="utf-8") as f:
                return json.load(f)
    except OSError:
        pass
    req = urllib.request.Request(url, headers={"User-Agent": _ua(), "Accept-Encoding": "gzip"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read()
            if r.headers.get("Content-Encoding") == "gzip":
                raw = gzip.decompress(raw)
    except Exception as e:                                     # 403 / 404 / timeout
        if getattr(e, "code", None) == 404:
            return None
        raise SecUnavailable(f"SEC did not answer ({e})")
    data = json.loads(raw)
    try:
        os.makedirs(CACHE_DIR, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(raw.decode("utf-8"))
    except OSError:                                            # read-only disk: memory only
        pass
    return data


def lookup_cik(ticker):
    t = ticker.upper().replace(".", "-")
    for row in (_get(TICKERS_URL, "tickers.json") or {}).values():
        if row["ticker"].upper() == t:
            return int(row["cik_str"]), row["title"]
    return None, None


# ------------------------------------------------------------------ XBRL helpers
def _d(s):
    return date.fromisoformat(s)


def _days(a, b):
    return (_d(b) - _d(a)).days


def _points(facts, tag, ccy):
    for ns in ("us-gaap", "ifrs-full", "dei"):
        node = facts.get("facts", {}).get(ns, {}).get(tag)
        if node:
            units = node.get("units", {})
            for u in (ccy, "shares", f"{ccy}/shares"):
                if u in units:
                    return units[u]
            return []
    return []


def _currency(facts):
    """Reporting currency = the money unit with the most revenue facts (20-F filers add a few USD translations)."""
    counts = {}
    for t in FLOW["Revenue"]:
        for ns in ("us-gaap", "ifrs-full"):
            for u, v in facts.get("facts", {}).get(ns, {}).get(t, {}).get("units", {}).items():
                if "/" not in u and u != "shares":
                    counts[u] = counts.get(u, 0) + len(v)
    return max(counts, key=counts.get) if counts else "USD"


ANNUAL_FORMS = ("10-K", "20-F", "40-F")


def _rank(f, duration):
    """Which of several facts for the same period to keep: the most recently filed (restatements win), except that a
    12-month figure comes from an annual report when there is one. A 10-Q covers 3, 6 or 9 months, so a 12-month value
    in it is a tagging slip (Comfort Systems' Q1 2026 10-Q tags its Q1 2025 revenue with full-year 2025 dates)."""
    annual = duration and 350 <= _days(f["start"], f["end"]) <= 380
    return (str(f.get("form", "")).startswith(ANNUAL_FORMS) if annual else True, f.get("filed", ""))


def _latest(points, duration):
    """Keep one value per period (see _rank)."""
    out = {}
    for f in points:
        if f.get("val") is None or ("start" in f) != duration:
            continue
        if not str(f.get("form", "")).startswith(STATEMENT_FORMS):   # e.g. a proxy (DEF 14A) quoting it in thousands
            continue
        key = (f["start"], f["end"]) if duration else f["end"]
        if key not in out or _rank(f, duration) > _rank(out[key], duration):
            out[key] = f
    return out


def _flows(points, additive=True):
    """{end: fact} for 3-month quarters and 12-month years. 10-Q cash flows are year-to-date, so a missing
    quarter = YTD minus the YTD one quarter shorter (Q4 = FY - 9M). Averages (share counts) are not additive."""
    latest = _latest(points, True)
    q, a = {}, {}
    for (s, e), f in latest.items():
        n = _days(s, e)
        if 80 <= n <= 120:                    # 12- to 16-week quarters (Costco, PepsiCo: Q4 = 16 weeks)
            q[e] = f
        elif 350 <= n <= 380:
            a[e] = f
    if additive:
        versions = {}                         # every value filed for a period, oldest filing first
        for f in sorted((f for f in points if f.get("val") is not None and "start" in f and
                         str(f.get("form", "")).startswith(STATEMENT_FORMS)), key=lambda f: f.get("filed", "")):
            vs = versions.setdefault((f["start"], f["end"]), [])
            if not vs or vs[-1]["val"] != f["val"]:
                vs.append(f)
        for (s, e), f in sorted(latest.items(), key=lambda kv: _days(*kv[0])):
            if e in q or not 160 <= _days(s, e) <= 380:     # 24-week half years (Costco) are 168 days
                continue
            for (s2, e2), f2 in latest.items():
                if s2 == s and 80 <= _days(e2, e) <= 120:
                    # both on the same basis: if only the longer period was restated later (Andersons' FY2023 in its
                    # 2026 10-K), take its original value, the one the shorter period was filed with
                    long = f
                    if len(versions.get((s, e), [])) > 1 and len(versions.get((s2, e2), [])) == 1:
                        long = versions[(s, e)][0]
                    q[e] = {**long, "val": long["val"] - f2["val"], "derived": True}
                    break
    return q, a


_BS_KEYS = {}


def _balance_sheets(facts):
    """{(filing, date)} of the balance sheets in the filings: where the filing reports its balance-sheet total for that date.
    A 10-Q / 10-K shows a balance sheet only for its own period end and the prior year end; other dated values come
    from notes and equity tables (MicroStrategy's 2026 10-Qs open their equity table at 31 Dec 2024 restated for the
    bitcoin fair-value rule: $31.0B vs $18.2B on the balance sheet; Sirius XM's 2025 10-K, goodwill at end-2022 of the
    merged company)."""
    k = id(facts)
    if k not in _BS_KEYS:
        keys = set()
        # the bottom line of a balance sheet ('total liabilities and equity') appears nowhere else; total assets can
        # (ESCO's 2026 10-Q: assets at March 2025 in a note on the business it sold): used only if the first is not tagged
        for tag in ("LiabilitiesAndStockholdersEquity", "EquityAndLiabilities", "Assets"):
            for ns in ("us-gaap", "ifrs-full"):
                for pts in facts.get("facts", {}).get(ns, {}).get(tag, {}).get("units", {}).values():
                    keys |= {(p.get("accn"), p["end"]) for p in pts if "start" not in p}
            if keys:
                break
        _BS_KEYS.clear()                      # one company at a time: keep the cache small
        _BS_KEYS[k] = (facts, keys)
    return _BS_KEYS[k][1]


def _split_events(pts):
    """Stock splits the company itself shows: the same date's share count restated in a later filing by a whole split
    ratio (Tesla: 1,033M at end-2021 in its filings until July 2022, 3,100M from October 2022 = 3-for-1).
    -> [(filed date of the first restating filing, ratio)]"""
    by_end = {}
    for p in pts:
        if p.get("val") and "start" not in p and str(p.get("form", "")).startswith(STATEMENT_FORMS):
            by_end.setdefault(p["end"], []).append(p)
    events = {}
    for ps in by_end.values():
        ps.sort(key=lambda p: p.get("filed", ""))
        for a, b in zip(ps, ps[1:]):
            r = b["val"] / a["val"]
            k = next((float(k) for k in SPLITS if abs(r / k - 1) < 0.005), None) or \
                next((1.0 / k for k in SPLITS if abs(r * k - 1) < 0.005), None)
            if k:
                key = (round(k, 6), b["filed"][:7])           # one event per ratio and month
                events[key] = min(events.get(key, b["filed"]), b["filed"])
    return sorted((f, k) for (k, _), f in events.items())


def _split_adjust(f, events):
    """A count filed before a split's restatement and dated before it: on today's basis."""
    k = 1.0
    for filed, r in events:
        if f.get("filed", "") < filed and f["end"] < filed:
            k *= r
    return f if k == 1.0 else {**f, "val": f["val"] * k, "split_adj": k}


def _series(facts, tags, ccy, kind, additive=True):
    """Merge tags in priority order -> (quarters {end: fact}, years {end: fact}) or instants {end: fact}."""
    if kind == "stock":
        bs = _balance_sheets(facts)
        out = {}
        for t in tags:
            pts = _points(facts, t, ccy)
            # share counts are the exception: later equity tables restate them for stock splits (Tesla's 2020 count
            # in its FY2022 10-K, after the 3-for-1 split), which is what the per-share figures need
            on_bs = [p for p in pts if (p.get("accn"), p["end"]) in bs] if "Shares" not in t else []
            best = _latest(on_bs, False)
            for e, f in _latest(pts, False).items():      # dates no balance sheet covers (cover-page counts): as before
                best.setdefault(e, f)
            if "Shares" in t:
                ev = _split_events(pts)
                if ev:
                    best = {e: _split_adjust(f, ev) for e, f in best.items()}
            for e, f in best.items():
                out.setdefault(e, f)
        return out
    q, a = {}, {}
    for t in tags:
        qq, aa = _flows(_points(facts, t, ccy), additive)
        for e, f in qq.items():
            q.setdefault(e, f)
        for e, f in aa.items():
            a.setdefault(e, f)
    if additive and len(tags) > 1:            # a company switched tags between 10-Qs (Alphabet's dividends, 2026):
        merged = []                           # derive the missing quarters from all tags' year-to-date figures
        for t in tags:
            merged += _points(facts, t, ccy)
        qq, _ = _flows(merged, additive)
        for e, f in qq.items():
            q.setdefault(e, f)
    return q, a


def _at(series, end):
    """Balance-sheet value on the period end (or up to 10 days before it)."""
    if end in series:
        return series[end]["val"]
    c = [k for k in series if 0 <= _days(k, end) <= 10]
    return series[max(c)]["val"] if c else np.nan


def _val(series, end):
    f = series.get(end)
    return f["val"] if f else np.nan


def quarter_label(end):
    """Calendar quarter that holds the middle of the 3-month period: Nvidia's Aug-Oct quarter (ends 26 Oct)
    is Q3, Apple's quarter ending 27 Dec is Q4, a quarter ending 31 Mar is Q1."""
    from datetime import timedelta
    mid = _d(end) - timedelta(days=45)
    return f"Q{(mid.month - 1) // 3 + 1} {mid.year}"


def _labeler(ends, quarterly):
    """Column labels. Quarters: the calendar quarter holding the period's middle; a company whose fiscal quarters
    straddle calendar quarters so that two land in one (Costco: 12-12-12-16 weeks) is labelled by end month instead."""
    from datetime import timedelta
    if not quarterly:
        return lambda e: f"FY{(_d(e) - timedelta(days=15)).year}"   # 52/53-week years ending early Jan = the year before
    if len({quarter_label(e) for e in ends}) == len(ends):
        return quarter_label
    return lambda e: f"{_d(e):%b %Y}"


def _non_equity(lse, liab, eq, nci, fallback):
    """Everything on the right side of the balance sheet that is not shareholders' equity: liabilities + minority
    interests + temporary (mezzanine) equity. Taken as the filed 'liabilities and equity' total minus equity, so parts a
    company tags with its own labels are not lost (StepStone's minority interests, Celsius's convertible preferred) and
    a minority interest already inside equity is not counted twice. Returns (value, used_total). The filed parts must
    agree: a negative remainder (other than a negative minority interest) or equity filed with the wrong sign
    (liabilities - equity = total) keeps the plain sum, so the balance check fails and the values stay blank."""
    if np.isnan(lse) or np.isnan(liab) or np.isnan(eq):
        return fallback, False
    resid = lse - liab - eq
    flip = eq < 0 and abs(liab - eq - lse) <= 0.005 * abs(lse)
    neg_nci_ok = not np.isnan(nci) and nci < 0 and abs(resid - nci) <= 0.01 * abs(lse)
    if flip or not (resid >= -0.0005 * abs(lse) or neg_nci_ok):
        return fallback, False
    return liab + resid, resid > 0.005 * abs(lse)


def _contiguous(ends):
    run = []
    for e in sorted(ends):
        if run and not 80 <= _days(run[-1], e) <= 125:     # 16-week quarters (PepsiCo, Costco) are ~112 days
            run = []
        run.append(e)
    return run


def _extras(facts, ccy, i, ends, lab):
    """The rule book's extra lines for these period ends: {line: {label: value}}."""
    extras = {}
    derived = {}
    for k, tags in EXTRA_FLOW.items():
        ser = _series(facts, tags, ccy, "flow")[i]
        extras[k] = {lab(e): float(ser[e]["val"]) for e in ends if e in ser}
        if k in ("EPS Diluted", "Dividends per Share"):
            derived[k] = [lab(e) for e in ends if e in ser and ser[e].get("derived")]
    extras["_derived"] = derived
    for k, tags in EXTRA_STOCK.items():
        ser = _series(facts, tags, ccy, "stock")
        extras[k] = {lab(e): float(v) for e in ends if not np.isnan(v := _at(ser, e))}
    for k in ("Dividends Paid", "Buybacks", "Acquisitions", "Debt Repaid", "Interest Paid"):   # outflows as positive
        extras[k] = {c: abs(v) for c, v in extras[k].items()}
    # no balance-sheet share count -> the cover-page count of the filing for that period, with its own date
    # (the metrics then use the close on that date, so the market cap is exact for that day)
    dates = {}
    cover = [p for p in _points(facts, "EntityCommonStockSharesOutstanding", ccy) if p.get("form") in ("10-K", "10-Q")]
    for e in ends:
        if lab(e) in extras["Shares Outstanding"]:
            continue
        near = [p for p in cover if 0 < _days(e, p["end"]) <= 120]
        if near:
            first = min(p["end"] for p in near)
            same = [p for p in near if p["end"] == first]
            if len({p["accn"] for p in same}) == 1 and len(same) == 1:     # one class only: several -> leave blank
                extras["Shares Outstanding"][lab(e)] = float(same[0]["val"])
                dates[lab(e)] = first
    extras["_shares_date"] = dates
    # several share classes (Berkshire A/B, Alphabet A/B/C): only then can one statement share be worth several quoted
    # shares. The SEC's company facts leave out values split by class, so a multi-class company has no plain cover-page
    # count in its recent filings, while a single-class one files one every quarter (its share ratio is always 1).
    last = max(str(e)[:10] for e in ends)
    cutoff = (_d(last) - timedelta(days=400)).isoformat()
    extras["_multi_class"] = not any(p["end"] >= cutoff for p in cover)
    return extras


# ------------------------------------------------------------------ banks
BANK_FLOW = {
    "Net Interest Income": ["InterestIncomeExpenseNet"],
    "Noninterest Income": ["NoninterestIncome"],
    "Revenue": ["RevenuesNetOfInterestExpense", "Revenues"],
    "Interest Expense": ["InterestExpenseOperating", "InterestExpense"],
    "Provision for Credit Losses": ["ProvisionForLoanLeaseAndOtherLosses", "ProvisionForCreditLosses",
                                    "FinancingReceivableExcludingAccruedInterestCreditLossExpenseReversal",
                                    "ProvisionForLoanAndLeaseLosses"],
    "Noninterest Expense": ["NoninterestExpense"],
    "Pre-tax Income": ["IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
                       "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments"],
    "Net Income": ["NetIncomeLoss", "ProfitLoss"],
    "Operating Cash Flow": FLOW["Operating Cash Flow"],
}
BANK_STOCK = {
    # total cash incl. deposits at the Fed and other banks ("cash and due from banks" alone is a small slice)
    "Cash": ["CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents", "CashAndCashEquivalentsAtCarryingValue",
             "CashAndDueFromBanks"],
    "Loans": ["FinancingReceivableExcludingAccruedInterestAfterAllowanceForCreditLoss",
              "LoansAndLeasesReceivableNetReportedAmount"],
    "Deposits": ["Deposits"],
    "Total Assets": ["Assets"],
    "Equity": STOCK["Equity"],
    "Retained Earnings": STOCK["Retained Earnings"],
}


def is_bank(facts):
    """A deposit-taking lender: reports deposits and net interest income in the last two years."""
    g = facts.get("facts", {}).get("us-gaap", {})
    recent = lambda t: t in g and max((p["end"] for p in g[t]["units"].get("USD", [])), default="") >= str(date.today().year - 2)
    if not (recent("Deposits") and recent("InterestIncomeExpenseNet")):
        return False
    dep = max((p for p in g["Deposits"]["units"].get("USD", []) if p.get("val") is not None), key=lambda p: p["end"])
    assets = [p["val"] for p in g.get("Assets", {}).get("units", {}).get("USD", []) if p["end"] == dep["end"]]
    return bool(assets) and dep["val"] > 0.1 * max(assets)          # a lender funds itself with deposits


def bank_from_facts(facts, cik=None, quarterly=False):
    ccy = _currency(facts)
    i = 0 if quarterly else 1
    fl = {k: _series(facts, t, ccy, "flow")[i] for k, t in BANK_FLOW.items()}
    st = {k: _series(facts, t, ccy, "stock") for k, t in BANK_STOCK.items()}
    sh = _series(facts, SHARES, ccy, "flow", additive=False)
    liab, nci = _series(facts, LIABILITIES, ccy, "stock"), _series(facts, NCI, ccy, "stock")
    lse_s = _series(facts, LIAB_AND_EQUITY, ccy, "stock")
    nii = fl["Net Interest Income"]
    ends = _contiguous(nii)[-N_QUARTERS:] if quarterly else sorted(nii)[-N_YEARS:]
    if not ends:
        return None
    cols, liab_derived, sh_stand_in = {}, [], []
    for e in ends:
        c = {k: _val(fl[k], e) for k in BANK_FLOW}
        if not np.isnan(c["Noninterest Income"]):        # net revenue = net interest income + fees and other income
            c["Revenue"] = c["Net Interest Income"] + c["Noninterest Income"]
        elif not np.isnan(c["Revenue"]):
            c["Noninterest Income"] = c["Revenue"] - c["Net Interest Income"]
        for k in BANK_STOCK:
            c[k] = _at(st[k], e)
        lv = _at(liab, e)
        nv = _at(nci, e)
        c["Total Liabilities"] = _non_equity(_at(lse_s, e), lv, c["Equity"], nv, lv + (0.0 if np.isnan(nv) else nv))[0] \
            if not np.isnan(lv) else c["Total Assets"] - c["Equity"]
        if np.isnan(lv):
            liab_derived.append(e)
        c["Shares"] = _val(sh[i], e)
        if np.isnan(c["Shares"]) and quarterly:      # Q4: the year's average, marked not reported for the metrics
            c["Shares"] = _val(sh[1], e)
            if not np.isnan(c["Shares"]):
                sh_stand_in.append(e)
        c["Interest Expense"] = abs(c["Interest Expense"]) if not np.isnan(c["Interest Expense"]) else np.nan
        cols[e] = c
    import bank as B
    out = pd.DataFrame(cols).reindex(B.REQUIRED)
    lab = _labeler(list(out.columns), quarterly)
    notes = ["Bank: analysed with bank ratios (net interest income, efficiency, capital, credit cost); "
             "cost of sales, inventory, Altman Z and Piotroski F do not apply"]
    for row in B.OPTIONAL:
        if out.loc[row].isna().all():
            notes.append(f"{row} not tagged in this bank's filings: ratios that use it show —")
    filings = []
    for e in out.columns:
        f = nii.get(e, {})
        acc = f.get("accn", "")
        filings.append({"period": lab(e), "form": f.get("form", ""), "filed": f.get("filed", ""),
                        "derived": bool(f.get("derived")),
                        "url": f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace('-', '')}/{acc}-index.htm"
                        if cik and acc else ""})
    ends_ = {lab(e): str(e)[:10] for e in out.columns}
    extras = _extras(facts, ccy, i, out.columns, lab)
    out.columns = [lab(e) for e in out.columns]
    out.attrs.update(notes=notes, filings=filings, currency=ccy, kind="bank", optional=list(B.OPTIONAL), ends=ends_, extras=extras,
                     source="SEC EDGAR · 10-Q / 10-K filings", liab_derived=[lab(e) for e in liab_derived])
    if sh_stand_in:
        out.attrs["filled"] = {"Shares": [lab(e) for e in sh_stand_in]}
    return out


SPLITS = (2, 3, 4, 5, 8, 10, 15, 20, 25, 30, 40, 50, 100)


def split_ratio(r):
    """Share count jumped by a split ratio (within 3 %): k-for-1 -> k, 1-for-k reverse split -> 1/k, else None."""
    for k in SPLITS:
        if abs(r / k - 1) < 0.03:
            return float(k)
        if abs(r * k - 1) < 0.03:
            return 1.0 / k
    return None


def _split_text(k):
    return f"{int(round(k))}-for-1" if k >= 1 else f"1-for-{int(round(1 / k))} reverse"


def _mentions(facts, word, since):
    """Any non-zero fact since `since` under a tag whose name contains `word`."""
    for ns in ("us-gaap", "ifrs-full"):
        for t, v in facts.get("facts", {}).get(ns, {}).items():
            if word in t and any(p.get("end", "") >= since and p.get("val") for pts in v.get("units", {}).values() for p in pts):
                return True
    return False


# ------------------------------------------------------------------ main
def from_facts(facts, cik=None, quarterly=False):
    if is_bank(facts):
        return bank_from_facts(facts, cik, quarterly)
    ccy = _currency(facts)
    flows = {k: _series(facts, tags, ccy, "flow") for k, tags in FLOW.items()}
    # revenue from contracts with customers (ASC 606) is only part of revenue when a company also earns trading,
    # derivative or lease revenue (Andersons 2023: $3.2B of $14.75B): the filed total wins when it is bigger
    total = _series(facts, ["Revenues"], ccy, "flow")
    for j in (0, 1):
        for e, f in total[j].items():
            cur = flows["Revenue"][j].get(e)
            if cur is not None and f["val"] > cur["val"] * 1.001:
                flows["Revenue"][j][e] = f
    gp = _series(facts, GROSS_PROFIT, ccy, "flow")
    pt = _series(facts, PRETAX, ccy, "flow")
    sh = _series(facts, SHARES, ccy, "flow", additive=False)
    shares_out = _series(facts, ["CommonStockSharesOutstanding", "EntityCommonStockSharesOutstanding"], ccy, "stock")
    stock = {k: _series(facts, tags, ccy, "stock") for k, tags in STOCK.items()}
    invest = _series(facts, INVESTMENTS, ccy, "stock")
    extra = {n: _series(facts, t, ccy, "stock") for n, t in
             (("liab", LIABILITIES), ("eq_nci", EQUITY_INCL_NCI), ("nci", NCI), ("lse", LIAB_AND_EQUITY), ("d_nc", DEBT_NONCURRENT),
              ("d_c", DEBT_CURRENT), ("d_tot", DEBT_TOTAL), ("d_s", DEBT_SHORT))}
    parts = [_series(facts, grp, ccy, "stock") for grp in DEBT_PARTS]
    mezz_all = _series(facts, TEMP_EQUITY_ALL, ccy, "stock")
    mezz_parts = [_series(facts, grp, ccy, "stock") for grp in TEMP_EQUITY_PARTS]
    carrying = _series(facts, ["DebtInstrumentCarryingAmount"], ccy, "stock")   # cross-check for a mis-tagged total
    debt_from_parts = []
    i = 0 if quarterly else 1
    rev = dict(flows["Revenue"][i])
    ce = _series(facts, COSTS_AND_EXPENSES, ccy, "flow")[i]
    derived_rev = []
    for e, f in ce.items():                     # revenue under the company's own tag: costs + pre-tax income
        if e not in rev and e in pt[i]:
            rev[e] = {**f, "val": f["val"] + pt[i][e]["val"]}
            derived_rev.append(e)
    flows["Revenue"] = (rev, rev) if quarterly else (flows["Revenue"][0], rev)
    ends = _contiguous(rev)[-N_QUARTERS:] if quarterly else sorted(rev)[-N_YEARS:]
    if not ends:
        return None
    notes, cols, derived_oi, liab_derived, mezz_used, sh_stand_in = [], {}, [], [], [], []
    for e in ends:
        c = {k: _val(flows[k][i], e) for k in FLOW}
        if np.isnan(c["COGS"]) and not np.isnan(_val(gp[i], e)):                  # cost = revenue - gross profit
            c["COGS"] = c["Revenue"] - _val(gp[i], e)
        if np.isnan(c["Operating Income"]) and not np.isnan(_val(pt[i], e)):
            c["Operating Income"] = _val(pt[i], e) + (0.0 if np.isnan(c["Interest Expense"]) else abs(c["Interest Expense"]))
            derived_oi.append(e)
        c["Shares"] = _val(sh[i], e)
        if np.isnan(c["Shares"]) and quarterly:     # Q4: the 10-K gives only the 12-month average: kept for the
            c["Shares"] = _val(sh[1], e)            # engine's ratios, but marked not reported (metrics show blank)
            if np.isnan(c["Shares"]):
                c["Shares"] = _at(shares_out, e)
            if not np.isnan(c["Shares"]):
                sh_stand_in.append(e)
        for k in STOCK:
            c[k] = _at(stock[k], e)
        x = {n: _at(s, e) for n, s in extra.items()}
        nz = lambda v: 0.0 if np.isnan(v) else v
        pv = [v for v in (_at(ps, e) for ps in parts) if not np.isnan(v)]
        if not np.isnan(x["d_nc"]):
            debt = x["d_nc"] + nz(x["d_c"])
        elif not np.isnan(x["d_tot"]):                 # a total (incl. the current part) beats a lone current portion
            debt = x["d_tot"]
            ca_ = _at(carrying, e)
            if not np.isnan(ca_) and debt < 0.3 * ca_:    # Prologis FY2021: LongTermDebt 0.2 bn vs 17.8 bn of notes
                debt = ca_
        elif pv:
            debt = float(sum(pv))
            debt_from_parts.append(e)
        elif not np.isnan(x["d_c"]):
            debt = x["d_c"]
        else:
            debt = np.nan
        c["Total Debt"] = (nz(debt) + nz(x["d_s"])) if not (np.isnan(debt) and np.isnan(x["d_s"])) else np.nan
        # liabilities as the engine needs them: everything that is not shareholders' equity (incl. minority
        # interest), so assets = liabilities + equity holds
        mz = _at(mezz_all, e)
        if np.isnan(mz):
            mp = [v for v in (_at(m, e) for m in mezz_parts) if not np.isnan(v)]
            mz = float(sum(mp)) if mp else np.nan
        if not np.isnan(x["liab"]):
            c["Total Liabilities"], between = _non_equity(x["lse"], x["liab"], c["Equity"], x["nci"],
                                                          x["liab"] + nz(x["nci"]) + nz(mz))
            if between:
                mezz_used.append(e)
        elif not np.isnan(c["Total Assets"]) and not np.isnan(c["Equity"]):
            c["Total Liabilities"] = c["Total Assets"] - c["Equity"]
            liab_derived.append(e)
        else:
            c["Total Liabilities"] = np.nan
        cols[e] = c
    out = pd.DataFrame(cols)
    order = ["Revenue", "COGS", "Operating Income", "Interest Expense", "Net Income", "Depreciation", "Cash",
             "Receivables", "Inventory", "Current Assets", "PP&E", "Total Assets", "Current Liabilities", "Total Debt",
             "Total Liabilities", "Equity", "Retained Earnings", "Shares", "Operating Cash Flow", "Capex"]
    out = out.reindex(order)
    lab = _labeler(list(out.columns), quarterly)
    if any(e in derived_rev for e in out.columns):
        notes.append(f"Revenue for {', '.join(lab(e) for e in out.columns if e in derived_rev)} = costs and expenses + pre-tax "
                     "income: the company tags its revenue line with its own label, which the SEC's standard data leaves out")
    if debt_from_parts:
        notes.append(f"Total debt for {', '.join(lab(e) for e in debt_from_parts)} = notes + loans + secured debt: "
                     "the company tags no long-term-debt total")
    if mezz_used:
        notes.append(f"Total liabilities for {', '.join(lab(e) for e in mezz_used)} = the filed 'liabilities and equity' "
                     "total minus shareholders' equity: they include minority interests and temporary equity (redeemable "
                     "preferred stock), which sit between liabilities and shareholders' equity")
    if derived_oi:
        notes.append(f"Operating income not reported for {', '.join(lab(e) for e in derived_oi)}: pre-tax income + interest expense used")
    # lines a company simply does not report separately: 0 is the honest value, and the page says so
    soft = {}
    for row, why in (("Inventory", "no inventory reported"), ("Interest Expense", "interest expense not reported separately"),
                     ("Total Debt", "no debt reported")):
        blank = out.loc[row].isna()
        if blank.any() and (row != "Total Debt" or blank.all()):       # a debt gap in one period is a real gap
            if row in HINTS and _mentions(facts, HINTS[row], min(out.columns)):
                soft[row] = why                                            # left blank for Yahoo; 0 only if it has none
                continue
            notes.append(f"{row} set to 0 for {', '.join(lab(e) for e in out.columns[blank])}: {why}")
            out.loc[row] = out.loc[row].fillna(0.0)
    out.loc["Capex"] = out.loc["Capex"].abs()
    out.loc["Interest Expense"] = out.loc["Interest Expense"].abs()
    # where each period's numbers come from (the filing behind the revenue figure)
    filings = []
    for e in out.columns:
        f = rev.get(e, {})
        acc = f.get("accn", "")
        filings.append({"period": lab(e), "form": f.get("form", ""), "filed": f.get("filed", ""),
                        "derived": bool(f.get("derived")),
                        "url": f"https://www.sec.gov/Archives/edgar/data/{f.get('cik', cik)}/{acc.replace('-', '')}/{acc}-index.htm"
                        if cik and acc else ""})
    # short-term investments (marketable securities): not an engine line, shown with cash in "net cash"
    inv = {lab(e): float(v) for e in out.columns if not np.isnan(v := _at(invest, e))}
    extras = _extras(facts, ccy, i, out.columns, lab)
    extras["Short-term Investments"] = dict(inv)
    for k, labs in extras["_derived"].items():
        if labs:
            notes.append(f"{'Diluted EPS' if k == 'EPS Diluted' else k} for {', '.join(labs)} = year-to-date minus the "
                         "previous year-to-date (that quarter is not filed on its own, e.g. Q4 = 10-K year − 9 months); "
                         "it can differ by a cent from the company's press release")
    # stock splits: a later filing restates old share counts only for the years it repeats, and each line is restated
    # in its own filing, so every share-based line is checked on its own (Nvidia FY2023: diluted shares already
    # post-split in the FY2025 10-K, shares outstanding still pre-split in the FY2024 10-K)
    cols_ = list(out.columns)

    def split_factors(vals):
        f = {c: 1.0 for c in cols_}
        for j in range(len(cols_) - 1, 0, -1):
            a, b = vals.get(cols_[j - 1]), vals.get(cols_[j])
            if a and b and a > 0 and b > 0:
                k = split_ratio(b * f[cols_[j]] / (a * f[cols_[j - 1]]))
                if k:
                    for c in cols_[:j]:
                        f[c] *= k
        return f

    sh_row = out.loc["Shares"].astype(float)
    f_sh = split_factors({c: sh_row[c] for c in cols_ if not np.isnan(sh_row[c])})
    for c, k in f_sh.items():
        if k != 1.0:
            notes.append(f"Diluted shares for {lab(c)} adjusted for a stock split (x{k:g})")
    out.loc["Shares"] = [sh_row[c] * f_sh[c] for c in cols_]
    so = extras["Shares Outstanding"]
    f_so = split_factors({c: so[lab(c)] for c in cols_ if lab(c) in so})
    extras["Shares Outstanding"] = {lab(c): so[lab(c)] * f_so[c] for c in cols_ if lab(c) in so}
    # EPS / DPS: of the split factors seen, take the one that makes reported EPS agree with net income / diluted shares
    ks = sorted({1.0} | set(f_sh.values()) | set(f_so.values()))
    f_eps = {}
    for c in cols_:
        e, ni_, sh_ = extras["EPS Diluted"].get(lab(c)), out.loc["Net Income", c], out.loc["Shares", c]
        if e and not np.isnan(ni_) and sh_ and not np.isnan(sh_) and ni_ != 0:
            implied = ni_ / sh_
            f_eps[c] = min(ks, key=lambda k: abs(e / k - implied))
    extras["EPS Diluted"] = {lab(c): v / f_eps.get(c, 1.0) for c in cols_ for v in [extras["EPS Diluted"].get(lab(c))] if v is not None}
    extras["Dividends per Share"] = {lab(c): v / f_eps.get(c, f_so.get(c, 1.0)) for c in cols_
                                     for v in [extras["Dividends per Share"].get(lab(c))] if v is not None}
    ends = {lab(e): str(e)[:10] for e in out.columns}
    out.columns = [lab(e) for e in out.columns]
    out.attrs.update(notes=notes, filings=filings, currency=ccy, source="SEC EDGAR · 10-Q / 10-K filings",
                     investments=inv, ends=ends, soft_zero=soft, extras=extras,
                     liab_derived=[lab(e) for e in liab_derived])
    if sh_stand_in:     # the year's average share count is not the quarter's: not used by the metrics or checks
        out.attrs["filled"] = {**out.attrs.get("filled", {}), "Shares": [lab(e) for e in sh_stand_in if lab(e) in out.columns]}
    return out          # may still have blanks: the caller fills them (Yahoo) and then calls clean()


# the lines a period cannot do without; a blank in any other line must not throw away a whole period
CORE = ["Revenue", "Operating Income", "Net Income", "Total Assets", "Equity", "Operating Cash Flow"]
# lines some business models simply do not have (insurers and REITs: no cost of sales, no current assets/liabilities,
# no capex line): blank in every period = not reported; ratios that use them show — instead of the page failing
NOT_ALWAYS = ["COGS", "Current Assets", "Current Liabilities", "Capex", "Receivables", "Inventory", "Depreciation",
              "Retained Earnings", "PP&E"]


def clean(out):
    """Fill a blank secondary line (receivables, debt, depreciation...) with the nearest period's value, so the
    newest periods are never dropped for it; drop only periods that miss a core line. Say which and why."""
    out = out.copy()
    notes = list(out.attrs.get("notes", []))
    if out.attrs.get("kind") != "bank":
        for r in out.index:
            if r in CORE:
                continue
            row = out.loc[r].astype(float)
            blank = row.isna()
            if blank.any() and not blank.all():
                out.loc[r] = row.ffill().bfill()
                filled = dict(out.attrs.get("filled", {}))         # the metrics treat these cells as not reported
                filled[r] = sorted(set(filled.get(r, [])) | set(row.index[blank]))
                out.attrs["filled"] = filled
                notes.append(f"{r} not reported for {', '.join(out.columns[blank])}: the nearest period's value is used")
    if out.attrs.get("kind") != "bank":
        none = [r for r in NOT_ALWAYS if r in out.index and out.loc[r].isna().all()]
        if none:
            out.attrs["optional"] = list(out.attrs.get("optional", [])) + none
            notes.append(f"Not reported by this company: {', '.join(none)} (usual for insurers, REITs and companies "
                         "without a classified balance sheet); ratios that use them show —")
    req = [r for r in out.index if r not in out.attrs.get("optional", [])]
    keep = out.loc[:, out.loc[req].notna().all()]
    for col in out.columns:
        if col not in keep.columns:
            notes.append(f"{col} left out: no {', '.join(r for r in req if pd.isna(out.loc[r, col]))} in the filing data")
    res = keep.copy() if keep.shape[1] >= 2 else out.copy()
    res.attrs = {**out.attrs, "notes": notes,
                 "filings": [f for f in out.attrs.get("filings", []) if f["period"] in res.columns]}
    return res


REORG_FORMS = ("8-K12B", "8-K12B/A", "8-K12G3", "8-K12G3/A")      # a new holding company takes over the listing
_NAME_FILLER = {"holdings", "holding", "holdco", "corp", "corporation", "inc", "incorporated", "co", "company", "group",
                "plc", "ltd", "limited", "new", "the", "sa", "nv", "ag", "llc"}


def _name_core(name):
    """'ExxonMobil Holdings Corp' and 'EXXON MOBIL CORP' -> ['exxon', 'mobil']."""
    words = re.findall(r"[a-z0-9]+", re.sub(r"([a-z])([A-Z])", r"\1 \2", name or "").lower())
    return [w for w in words if w not in _NAME_FILLER]


def _fact_keys(facts):
    return {(t, p.get("start"), p["end"], p["val"]) for ns, tags in facts.get("facts", {}).items() if ns != "dei"
            for t, v in tags.items() for pts in v.get("units", {}).values() for p in pts}


def predecessor(cik, facts):
    """The company a new holding company replaced (Exxon Mobil -> ExxonMobil Holdings, 2026): its filings hold the
    history. Found by name and confirmed by shared figures (the successor's filings repeat the prior-year numbers),
    or, before the successor's first report, by an exact name match that still files statements."""
    try:
        sub = _get(SUBMISSIONS_URL.format(cik=cik), f"sub_{cik}.json") or {}
        if not any(f in REORG_FORMS for f in sub.get("filings", {}).get("recent", {}).get("form", [])):
            return None
        core = _name_core(sub.get("name", ""))
        if not core:
            return None
        hits = (_get(NAME_SEARCH_URL.format(q=urllib.parse.quote(" ".join(core))), f"name_{'_'.join(core)}.json")
                or {}).get("hits", {}).get("hits", [])
    except SecUnavailable:
        return None
    mine = _fact_keys(facts or {})
    year_ago = str(date.today() - timedelta(days=500))
    for h in hits[:8]:
        c = int(h["_id"])
        if c == cik or _name_core(h.get("_source", {}).get("entity", "")) != core:
            continue
        try:
            f = _get(FACTS_URL.format(cik=c), f"facts_{c}.json")
        except SecUnavailable:
            return None
        if not f:
            continue
        files_now = any(p.get("filed", "") >= year_ago for t in FLOW["Revenue"] for p in _points(f, t, "USD"))
        if len(mine & _fact_keys(f)) >= 20 or (files_now and len(mine) < 200):
            return c, f
    return None


def merge_facts(old, new, old_cik):
    """Predecessor facts + successor facts; for the same period the later filing wins (_latest)."""
    out = {"facts": {}}
    for src, tag_cik in ((old, old_cik), (new, None)):
        for ns, tags in src.get("facts", {}).items():
            for t, v in tags.items():
                node = out["facts"].setdefault(ns, {}).setdefault(t, {"units": {}})
                for u, pts in v.get("units", {}).items():
                    node["units"].setdefault(u, []).extend({**p, "cik": tag_cik} if tag_cik else p for p in pts)
    return out


# ------------------------------------------------------------------ filings the SEC's company-facts feed has not added yet
_NS = (("fasb.org/us-gaap", "us-gaap"), ("xbrl.sec.gov/dei", "dei"), ("xbrl.ifrs.org", "ifrs-full"))


def _raw(url):
    req = urllib.request.Request(url, headers={"User-Agent": _ua(), "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(req, timeout=40) as r:
        raw = r.read()
        return gzip.decompress(raw) if r.headers.get("Content-Encoding") == "gzip" else raw


def parse_instance(xml_bytes, form, filed, accn):
    """XBRL instance -> {ns: {tag: {unit: [fact]}}} in the company-facts shape. Only facts without dimensions
    (the consolidated figures), numeric ones only."""
    import io
    import xml.etree.ElementTree as ET
    ctx, units, facts = {}, {}, []
    for _, el in ET.iterparse(io.BytesIO(xml_bytes), events=("end",)):
        tag = el.tag.split("}")[-1]
        if tag == "context":
            per = next((c for c in el if c.tag.endswith("period")), None)
            dims = any(c.tag.endswith("segment") or c.tag.endswith("scenario") for e in el for c in [e] + list(e))
            if per is not None and not dims:
                d = {c.tag.split("}")[-1]: (c.text or "").strip()[:10] for c in per}
                ctx[el.get("id")] = (d.get("startDate"), d.get("endDate") or d.get("instant"))
            el.clear()
        elif tag == "unit":
            ms = [(m.text or "").split(":")[-1] for m in el.iter() if m.tag.endswith("measure")]
            units[el.get("id")] = "/".join(ms[:1] + ms[1:2]) if len(ms) > 1 else (ms[0] if ms else "")
            el.clear()
        elif el.get("contextRef") and el.get("unitRef") and el.text:
            uri = el.tag[1:].split("}")[0] if el.tag.startswith("{") else ""
            ns = next((n for key, n in _NS if key in uri), None)
            if ns:
                facts.append((ns, tag, el.get("contextRef"), el.get("unitRef"), el.text.strip()))
            el.clear()
    out = {}
    for ns, tag, c, u, txt in facts:
        if c not in ctx:
            continue
        try:
            val = float(txt)
        except ValueError:
            continue
        start, end = ctx[c]
        f = {"end": end, "val": val, "form": form, "filed": filed, "accn": accn}
        if start:
            f["start"] = start
        out.setdefault(ns, {}).setdefault(tag, {}).setdefault(units.get(u, u), []).append(f)
    return out


def add_unprocessed(facts, cik):
    """10-Qs / 10-Ks that EDGAR lists but company facts does not hold yet (Prologis and NextEra: Q2 and Q3 2026
    missing in December 2026): read their XBRL instance directly and add the facts. Returns how many were added."""
    try:
        sub = _get(SUBMISSIONS_URL.format(cik=cik), f"sub_{cik}.json") or {}
    except SecUnavailable:
        return 0
    r = sub.get("filings", {}).get("recent", {})
    have = max((p.get("filed", "") for n, ns in facts.get("facts", {}).items() if n in ("us-gaap", "ifrs-full")
                for v in ns.values() for pts in v.get("units", {}).values() for p in pts), default="")   # not 'ffd' (fees)
    todo = [(f, d, a, doc) for f, d, a, doc in zip(r.get("form", []), r.get("filingDate", []), r.get("accessionNumber", []),
                                                 r.get("primaryDocument", []))
            if f in ("10-Q", "10-K") and d > have][:4]
    added = 0
    for form, filed, accn, doc in todo:
        cache = os.path.join(CACHE_DIR, f"xbrl_{accn}.json")
        try:
            with open(cache, encoding="utf-8") as fh:
                parsed = json.load(fh)
        except (OSError, ValueError):
            base = f"https://www.sec.gov/Archives/edgar/data/{cik}/{accn.replace('-', '')}/"
            try:
                xml = _raw(base + doc.rsplit(".", 1)[0] + "_htm.xml")
            except Exception:
                try:
                    items = json.loads(_raw(base + "index.json"))["directory"]["item"]
                    name = next(i["name"] for i in items if i["name"].endswith(".xml") and i["name"] != "FilingSummary.xml")
                    xml = _raw(base + name)
                except Exception:
                    continue
            parsed = parse_instance(xml, form, filed, accn)
            try:
                os.makedirs(CACHE_DIR, exist_ok=True)
                with open(cache, "w", encoding="utf-8") as fh:
                    json.dump(parsed, fh)
            except OSError:
                pass
        for ns, tags in parsed.items():
            for t, us in tags.items():
                node = facts.setdefault("facts", {}).setdefault(ns, {}).setdefault(t, {"units": {}})
                for u, pts in us.items():
                    node["units"].setdefault(u, []).extend(pts)
        added += 1
    return added


def from_sec(ticker, quarterly=False):
    """None if the ticker is not an SEC filer; SecUnavailable if the SEC cannot be asked."""
    cik, _ = lookup_cik(ticker)
    if not cik:
        return None
    facts = _get(FACTS_URL.format(cik=cik), f"facts_{cik}.json")
    prev = predecessor(cik, facts)
    if prev:
        facts = merge_facts(prev[1], facts or {}, prev[0])
    late = add_unprocessed(facts, cik) if facts else 0
    out = from_facts(facts, cik, quarterly) if facts else None
    if out is not None:
        extra = []
        if prev:
            extra.append(f"Includes the filings of the company before its holding-company reorganisation (SEC CIK {prev[0]})")
        if late:
            extra.append(f"{late} recent filing(s) read straight from their XBRL: the SEC's company-facts data had not added them yet")
        out.attrs["notes"] = list(out.attrs.get("notes", [])) + extra
    return out
