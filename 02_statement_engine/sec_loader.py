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
import time
import urllib.request
from datetime import date, timedelta

import numpy as np
import pandas as pd

TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"
CACHE_DIR = os.path.join(tempfile.gettempdir(), "divit_sec")
CACHE_HOURS = 12
N_QUARTERS, N_YEARS = 8, 5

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
    "Net Income": ["NetIncomeLoss", "ProfitLossAttributableToOwnersOfParent", "ProfitLoss"],
    "Depreciation": ["DepreciationDepletionAndAmortization", "DepreciationAmortizationAndAccretionNet",
                     "DepreciationAndAmortization", "Depreciation", "DepreciationAndAmortisationExpense"],
    "Operating Cash Flow": ["NetCashProvidedByUsedInOperatingActivities",
                            "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",
                            "CashFlowsFromUsedInOperatingActivities"],
    "Capex": ["PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets",
              "PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities"],
}
GROSS_PROFIT = ["GrossProfit"]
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
DEBT_NONCURRENT = ["LongTermDebtNoncurrent", "LongTermDebtAndCapitalLeaseObligations", "NoncurrentPortionOfNoncurrentBorrowings"]
DEBT_CURRENT = ["LongTermDebtCurrent", "LongTermDebtAndCapitalLeaseObligationsCurrent", "DebtCurrent"]
DEBT_TOTAL = ["LongTermDebt", "DebtLongtermAndShorttermCombinedAmount"]          # some filers tag only the total
DEBT_SHORT = ["ShortTermBorrowings", "CommercialPaper", "ShorttermBorrowings"]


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


def _latest(points, duration):
    """Keep the most recently filed value per period (restatements win)."""
    out = {}
    for f in points:
        if f.get("val") is None or ("start" in f) != duration:
            continue
        if not str(f.get("form", "")).startswith(STATEMENT_FORMS):   # e.g. a proxy (DEF 14A) quoting it in thousands
            continue
        key = (f["start"], f["end"]) if duration else f["end"]
        if key not in out or f.get("filed", "") > out[key].get("filed", ""):
            out[key] = f
    return out


def _flows(points, additive=True):
    """{end: fact} for 3-month quarters and 12-month years. 10-Q cash flows are year-to-date, so a missing
    quarter = YTD minus the YTD one quarter shorter (Q4 = FY - 9M). Averages (share counts) are not additive."""
    latest = _latest(points, True)
    q, a = {}, {}
    for (s, e), f in latest.items():
        n = _days(s, e)
        if 80 <= n <= 100:
            q[e] = f
        elif 350 <= n <= 380:
            a[e] = f
    if additive:
        for (s, e), f in sorted(latest.items(), key=lambda kv: _days(*kv[0])):
            if e in q or not 170 <= _days(s, e) <= 380:
                continue
            for (s2, e2), f2 in latest.items():
                if s2 == s and 80 <= _days(e2, e) <= 100:
                    q[e] = {**f, "val": f["val"] - f2["val"], "derived": True}
                    break
    return q, a


def _series(facts, tags, ccy, kind, additive=True):
    """Merge tags in priority order -> (quarters {end: fact}, years {end: fact}) or instants {end: fact}."""
    if kind == "stock":
        out = {}
        for t in tags:
            for e, f in _latest(_points(facts, t, ccy), False).items():
                out.setdefault(e, f)
        return out
    q, a = {}, {}
    for t in tags:
        qq, aa = _flows(_points(facts, t, ccy), additive)
        for e, f in qq.items():
            q.setdefault(e, f)
        for e, f in aa.items():
            a.setdefault(e, f)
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


def _contiguous(ends):
    run = []
    for e in sorted(ends):
        if run and not 80 <= _days(run[-1], e) <= 125:     # 16-week quarters (PepsiCo, Costco) are ~112 days
            run = []
        run.append(e)
    return run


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
    return recent("Deposits") and recent("InterestIncomeExpenseNet")


def bank_from_facts(facts, cik=None, quarterly=False):
    ccy = _currency(facts)
    i = 0 if quarterly else 1
    fl = {k: _series(facts, t, ccy, "flow")[i] for k, t in BANK_FLOW.items()}
    st = {k: _series(facts, t, ccy, "stock") for k, t in BANK_STOCK.items()}
    sh = _series(facts, SHARES, ccy, "flow", additive=False)
    liab, nci = _series(facts, LIABILITIES, ccy, "stock"), _series(facts, NCI, ccy, "stock")
    nii = fl["Net Interest Income"]
    ends = _contiguous(nii)[-N_QUARTERS:] if quarterly else sorted(nii)[-N_YEARS:]
    if not ends:
        return None
    cols = {}
    for e in ends:
        c = {k: _val(fl[k], e) for k in BANK_FLOW}
        if not np.isnan(c["Noninterest Income"]):        # net revenue = net interest income + fees and other income
            c["Revenue"] = c["Net Interest Income"] + c["Noninterest Income"]
        elif not np.isnan(c["Revenue"]):
            c["Noninterest Income"] = c["Revenue"] - c["Net Interest Income"]
        for k in BANK_STOCK:
            c[k] = _at(st[k], e)
        lv = _at(liab, e)
        c["Total Liabilities"] = (lv + (0.0 if np.isnan(_at(nci, e)) else _at(nci, e))) if not np.isnan(lv) else \
            c["Total Assets"] - c["Equity"]
        c["Shares"] = _val(sh[i], e)
        if np.isnan(c["Shares"]) and quarterly:
            c["Shares"] = _val(sh[1], e)
        c["Interest Expense"] = abs(c["Interest Expense"]) if not np.isnan(c["Interest Expense"]) else np.nan
        cols[e] = c
    import bank as B
    out = pd.DataFrame(cols).reindex(B.REQUIRED)
    lab = quarter_label if quarterly else (lambda e: f"FY{(_d(e) - timedelta(days=15)).year}")  # 52/53-week years ending early Jan = the year before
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
    out.columns = [lab(e) for e in out.columns]
    out.attrs.update(notes=notes, filings=filings, currency=ccy, kind="bank", optional=list(B.OPTIONAL),
                     source="SEC EDGAR · 10-Q / 10-K filings")
    return out


# ------------------------------------------------------------------ main
def from_facts(facts, cik=None, quarterly=False):
    if is_bank(facts):
        return bank_from_facts(facts, cik, quarterly)
    ccy = _currency(facts)
    flows = {k: _series(facts, tags, ccy, "flow") for k, tags in FLOW.items()}
    gp = _series(facts, GROSS_PROFIT, ccy, "flow")
    pt = _series(facts, PRETAX, ccy, "flow")
    sh = _series(facts, SHARES, ccy, "flow", additive=False)
    shares_out = _series(facts, ["CommonStockSharesOutstanding", "EntityCommonStockSharesOutstanding"], ccy, "stock")
    stock = {k: _series(facts, tags, ccy, "stock") for k, tags in STOCK.items()}
    invest = _series(facts, INVESTMENTS, ccy, "stock")
    extra = {n: _series(facts, t, ccy, "stock") for n, t in
             (("liab", LIABILITIES), ("eq_nci", EQUITY_INCL_NCI), ("nci", NCI), ("d_nc", DEBT_NONCURRENT),
              ("d_c", DEBT_CURRENT), ("d_tot", DEBT_TOTAL), ("d_s", DEBT_SHORT))}
    i = 0 if quarterly else 1
    rev = flows["Revenue"][i]
    ends = _contiguous(rev)[-N_QUARTERS:] if quarterly else sorted(rev)[-N_YEARS:]
    if not ends:
        return None
    notes, cols, derived_oi = [], {}, []
    for e in ends:
        c = {k: _val(flows[k][i], e) for k in FLOW}
        if np.isnan(c["COGS"]) and not np.isnan(_val(gp[i], e)):                  # cost = revenue - gross profit
            c["COGS"] = c["Revenue"] - _val(gp[i], e)
        if np.isnan(c["Operating Income"]) and not np.isnan(_val(pt[i], e)):
            c["Operating Income"] = _val(pt[i], e) + (0.0 if np.isnan(c["Interest Expense"]) else abs(c["Interest Expense"]))
            derived_oi.append(e)
        c["Shares"] = _val(sh[i], e)
        if np.isnan(c["Shares"]) and quarterly:     # Q4: the 10-K gives only the 12-month average, close enough
            c["Shares"] = _val(sh[1], e)
            if np.isnan(c["Shares"]):
                c["Shares"] = _at(shares_out, e)
        for k in STOCK:
            c[k] = _at(stock[k], e)
        x = {n: _at(s, e) for n, s in extra.items()}
        nz = lambda v: 0.0 if np.isnan(v) else v
        if not np.isnan(x["d_nc"]) or not np.isnan(x["d_c"]):
            debt = nz(x["d_nc"]) + nz(x["d_c"])
        elif not np.isnan(x["d_tot"]):
            debt = x["d_tot"]
        else:
            debt = np.nan
        c["Total Debt"] = (nz(debt) + nz(x["d_s"])) if not (np.isnan(debt) and np.isnan(x["d_s"])) else np.nan
        # liabilities as the engine needs them: everything that is not shareholders' equity (incl. minority
        # interest), so assets = liabilities + equity holds
        if not np.isnan(x["liab"]):
            c["Total Liabilities"] = x["liab"] + nz(x["nci"])
        elif not np.isnan(c["Total Assets"]) and not np.isnan(c["Equity"]):
            c["Total Liabilities"] = c["Total Assets"] - c["Equity"]
        else:
            c["Total Liabilities"] = np.nan
        cols[e] = c
    out = pd.DataFrame(cols)
    order = ["Revenue", "COGS", "Operating Income", "Interest Expense", "Net Income", "Depreciation", "Cash",
             "Receivables", "Inventory", "Current Assets", "PP&E", "Total Assets", "Current Liabilities", "Total Debt",
             "Total Liabilities", "Equity", "Retained Earnings", "Shares", "Operating Cash Flow", "Capex"]
    out = out.reindex(order)
    lab = quarter_label if quarterly else (lambda e: f"FY{(_d(e) - timedelta(days=15)).year}")  # 52/53-week years ending early Jan = the year before
    if derived_oi:
        notes.append(f"Operating income not reported for {', '.join(lab(e) for e in derived_oi)}: pre-tax income + interest expense used")
    # lines a company simply does not report separately: 0 is the honest value, and the page says so
    for row, why in (("Inventory", "no inventory reported"), ("Interest Expense", "interest expense not reported separately"),
                     ("Total Debt", "no debt reported")):
        blank = out.loc[row].isna()
        if blank.any() and (row != "Total Debt" or blank.all()):       # a debt gap in one period is a real gap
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
                        "url": f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace('-', '')}/{acc}-index.htm"
                        if cik and acc else ""})
    # short-term investments (marketable securities): not an engine line, shown with cash in "net cash"
    inv = {lab(e): float(v) for e in out.columns if not np.isnan(v := _at(invest, e))}
    ends = {lab(e): str(e)[:10] for e in out.columns}
    out.columns = [lab(e) for e in out.columns]
    out.attrs.update(notes=notes, filings=filings, currency=ccy, source="SEC EDGAR · 10-Q / 10-K filings",
                     investments=inv, ends=ends)
    return out          # may still have blanks: the caller fills them (Yahoo) and then calls clean()


# the lines a period cannot do without; a blank in any other line must not throw away a whole period
CORE = ["Revenue", "Operating Income", "Net Income", "Total Assets", "Equity", "Operating Cash Flow"]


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
                notes.append(f"{r} not reported for {', '.join(out.columns[blank])}: the nearest period's value is used")
    req = [r for r in out.index if r not in out.attrs.get("optional", [])]
    keep = out.loc[:, out.loc[req].notna().all()]
    for col in out.columns:
        if col not in keep.columns:
            notes.append(f"{col} left out: no {', '.join(r for r in req if pd.isna(out.loc[r, col]))} in the filing data")
    res = keep.copy() if keep.shape[1] >= 2 else out.copy()
    res.attrs = {**out.attrs, "notes": notes,
                 "filings": [f for f in out.attrs.get("filings", []) if f["period"] in res.columns]}
    return res


def from_sec(ticker, quarterly=False):
    """None if the ticker is not an SEC filer; SecUnavailable if the SEC cannot be asked."""
    cik, _ = lookup_cik(ticker)
    if not cik:
        return None
    facts = _get(FACTS_URL.format(cik=cik), f"facts_{cik}.json")
    return from_facts(facts, cik, quarterly) if facts else None
