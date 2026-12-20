"""Out-of-sample check of the manipulation scores (Beneish M, Dechow F, Sloan accruals) on SEC enforcement /
restatement cases, using the numbers AS FIRST REPORTED in the original 10-K for a misstated year (not the
restated numbers the SEC frames hold later). Control group: every S&P 500 non-financial's latest original 10-K.
Writes rulebook/fraud_test.json.
Run:  SEC_USER_AGENT="Name email" .venv/Scripts/python.exe rulebook/fraud_test.py
"""
import json
import math
import os
import sys
import urllib.parse
import urllib.request
import re
import warnings
from datetime import date

warnings.filterwarnings("ignore")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "02_statement_engine"))
import sec_loader as sl  # noqa: E402

# company search name, fiscal year whose ORIGINAL 10-K held misstated numbers, what happened (public record)
CASES = [
    ("Kraft Heinz", 2017, "2019: SEC probe of procurement savings, restated 2016-2018"),
    ("Under Armour", 2016, "2021: SEC charge for pulling forward sales to meet targets"),
    ("Hertz Global Holdings", 2013, "2014: restated 2011-2013"),
    ("MiMedx Group", 2016, "2018-2020: revenue fraud, restated 2012-2017"),
    ("Osiris Therapeutics", 2014, "2017: SEC charge, restated 2014-2015 revenue"),
    ("Tangoe", 2014, "2016: restated 2013-2015, delisted"),
    ("Granite Construction", 2019, "2021: restated 2019-2020 project forecasts, SEC charge"),
    ("Plug Power", 2019, "2021: restated 2018-2020"),
    ("Iconix Brand Group", 2014, "2018-19: SEC charge, restated 2013-2015"),
    ("Diamond Foods|1320947", 2011, "2012: restated FY2010-2011 walnut payments"),
    ("Pareteum", 2018, "2019: restated 2018 revenue"),
    ("Roadrunner Transportation", 2015, "2017: restated 2014-2016, SEC charge"),
    ("General Electric|40545", 2016, "2020: SEC charge for 2015-2017 disclosures, $200M penalty"),
    ("Celadon Group", 2016, "2017-19: restated FY2016-2017, SEC fraud charge"),
    ("SAExploration Holdings", 2018, "2019: restated 2015-2018, SEC fraud charge"),
    ("Synchronoss Technologies", 2015, "2018: restated 2015-2016, SEC charge"),
    ("Weatherford International|1453090", 2010, "2011: restated 2007-2010 income tax"),
    ("Groupon", 2011, "2012: restated Q4 2011 (refund reserve)"),
    ("Mattel", 2017, "2019: restated 2017 Q3/Q4 tax valuation allowance"),
    ("Ebix", 2021, "2023: auditor resigned, Chapter 11"),
]
TAGS = {
    "sales": ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet", "SalesRevenueGoodsNet",
              "RevenueFromContractWithCustomerIncludingAssessedTax"],
    "cogs": ["CostOfRevenue", "CostOfGoodsAndServicesSold", "CostOfGoodsSold", "CostOfGoodsAndServiceExcludingDepreciationDepletionAndAmortization"],
    "ar": ["AccountsReceivableNetCurrent", "ReceivablesNetCurrent"],
    "inv": ["InventoryNet"],
    "ca": ["AssetsCurrent"], "cl": ["LiabilitiesCurrent"], "ta": ["Assets"], "tl": ["Liabilities"],
    "ppe": ["PropertyPlantAndEquipmentNet"],
    "cash": ["CashAndCashEquivalentsAtCarryingValue", "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents"],
    "sti": ["ShortTermInvestments", "MarketableSecuritiesCurrent", "AvailableForSaleSecuritiesCurrent"],
    "lti": ["LongTermInvestments", "MarketableSecuritiesNoncurrent", "AvailableForSaleSecuritiesNoncurrent"],
    "dcl": ["DebtCurrent", "LongTermDebtCurrent", "ShortTermBorrowings"],
    "ltd": ["LongTermDebtNoncurrent", "LongTermDebtAndCapitalLeaseObligations", "LongTermDebt"],
    "pref": ["PreferredStockValue"],
    "eq": ["StockholdersEquity", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"],
    "dep": ["DepreciationDepletionAndAmortization", "DepreciationAndAmortization", "Depreciation", "DepreciationAmortizationAndAccretionNet"],
    "sga": ["SellingGeneralAndAdministrativeExpense", "GeneralAndAdministrativeExpense"],
    "ni": ["NetIncomeLoss", "ProfitLoss"],
    "cfo": ["NetCashProvidedByUsedInOperatingActivities", "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations"],
    "iss_eq": ["ProceedsFromIssuanceOfCommonStock", "ProceedsFromIssuanceOfCommonStockNet", "ProceedsFromStockOptionsExercised"],
    "iss_debt": ["ProceedsFromIssuanceOfLongTermDebt", "ProceedsFromIssuanceOfDebt", "ProceedsFromIssuanceOfSeniorLongTermDebt",
                 "ProceedsFromLinesOfCredit", "ProceedsFromLongTermLinesOfCredit"],
}
FLOWS = {"sales", "cogs", "dep", "sga", "ni", "cfo", "iss_eq", "iss_debt"}
UA = os.environ.get("SEC_USER_AGENT", "")


def find_cik(name):
    url = ("https://www.sec.gov/cgi-bin/browse-edgar?company=" + urllib.parse.quote(name) +
           "&type=10-K&dateb=&owner=include&count=10&action=getcompany&output=atom")
    x = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=20).read().decode("utf-8", "replace")
    c = re.findall(r"<cik>(\d+)</cik>", x)
    return int(c[0]) if c else None


def days(a, b):
    return (date.fromisoformat(b) - date.fromisoformat(a)).days


def original_10k(facts, fy=None):
    """Accession of the first-filed original 10-K for fiscal year fy (latest 10-K if fy is None)."""
    g = facts.get("facts", {}).get("us-gaap", {})
    pts = [p for t in ("Assets", "NetIncomeLoss") for u in g.get(t, {}).get("units", {}).values() for p in u
           if p.get("form") == "10-K" and p.get("fp") == "FY"]
    if fy is not None:
        exact = [p for p in pts if p.get("fy") == fy]
        # fallback: the 10-K whose latest balance-sheet date falls in that fiscal year (fy tag missing or shifted)
        if not exact:
            by = {}
            for p in pts:
                by.setdefault(p["accn"], []).append(p)
            exact = [min(v, key=lambda p: p["filed"]) for v in by.values()
                     if max(int(q["end"][:4]) for q in v) == fy and min(q["filed"] for q in v)[:4] in (str(fy), str(fy + 1))]
        pts = exact
    if not pts:
        return None
    if fy is None:
        fy = max(p.get("fy") or 0 for p in pts)
        pts = [p for p in pts if p.get("fy") == fy]
    return min(pts, key=lambda p: p["filed"])["accn"]


def values(facts, accn):
    """{item: {end: val}} using only facts reported in that one filing."""
    g = facts.get("facts", {}).get("us-gaap", {})
    out = {}
    for k, tags in TAGS.items():
        got = {}
        for t in tags:
            for unit, pts in g.get(t, {}).get("units", {}).items():
                if unit != "USD":
                    continue
                for p in pts:
                    if p.get("accn") != accn:
                        continue
                    if k in FLOWS:
                        if "start" not in p or not 350 <= days(p["start"], p["end"]) <= 380:
                            continue
                    elif "start" in p:
                        continue
                    got.setdefault(p["end"], p["val"])
            if len(got) >= 2:
                break
        out[k] = got
    return out


def pick(v, ends):
    return [v.get(e) for e in ends]


def scores(V, facts=None):
    bs_ends = sorted(V["ta"])[-2:]
    fl_ends = sorted(V["sales"] or V["ni"])[-2:]
    if len(bs_ends) < 2 or len(fl_ends) < 2:
        return None
    (b0, b1), (f0, f1) = bs_ends, fl_ends
    g = lambda k, e: V[k].get(e)
    S1, S0 = g("sales", f1), g("sales", f0)
    TA1, TA0 = g("ta", b1), g("ta", b0)
    out, used = {}, []

    def ratio(fn, name):
        try:
            x = fn()
            if x is None or isinstance(x, complex) or math.isnan(x) or math.isinf(x):
                raise ValueError
            used.append(name)
            return x
        except Exception:
            return 1.0
    dsri = ratio(lambda: (g("ar", b1) / S1) / (g("ar", b0) / S0), "DSRI")
    gmi = ratio(lambda: ((S0 - g("cogs", f0)) / S0) / ((S1 - g("cogs", f1)) / S1), "GMI")
    aqi = ratio(lambda: (1 - (g("ca", b1) + (g("ppe", b1) or 0)) / TA1) / (1 - (g("ca", b0) + (g("ppe", b0) or 0)) / TA0), "AQI")
    sgi = ratio(lambda: S1 / S0, "SGI")
    depi = ratio(lambda: (g("dep", f0) / (g("dep", f0) + g("ppe", b0))) / (g("dep", f1) / (g("dep", f1) + g("ppe", b1))), "DEPI")
    sgai = ratio(lambda: (g("sga", f1) / S1) / (g("sga", f0) / S0), "SGAI")
    lvgi = ratio(lambda: ((g("cl", b1) + (g("ltd", b1) or 0)) / TA1) / ((g("cl", b0) + (g("ltd", b0) or 0)) / TA0), "LVGI")
    try:
        tata = (g("ni", f1) - g("cfo", f1)) / TA1
        used.append("TATA")
    except Exception:
        tata = 0.0
    out["beneish_m"] = -4.84 + 0.92 * dsri + 0.528 * gmi + 0.404 * aqi + 0.892 * sgi + 0.115 * depi - 0.172 * sgai + 4.679 * tata - 0.327 * lvgi
    out["beneish_vars"] = len(used)
    out["beneish_parts"] = {"DSRI": dsri, "GMI": gmi, "AQI": aqi, "SGI": sgi, "DEPI": depi, "SGAI": sgai, "TATA": tata, "LVGI": lvgi}
    out["beneish_m_ex_growth"] = out["beneish_m"] - 0.892 * (sgi - 1)   # same score with sales growth neutralised
    out["sloan"] = tata * TA1 / ((TA1 + TA0) / 2) if "TATA" in used else None
    # Dechow et al. (2011) Model 1
    try:
        def z(k, e):
            return g(k, e) or 0.0
        tl = lambda e: g("tl", e) if g("tl", e) is not None else g("ta", e) - g("eq", e)
        wc = lambda e: (g("ca", e) - z("cash", e) - z("sti", e)) - (g("cl", e) - z("dcl", e))
        nco = lambda e: (g("ta", e) - g("ca", e) - z("lti", e)) - (tl(e) - g("cl", e) - z("ltd", e))
        fin = lambda e: (z("sti", e) + z("lti", e)) - (z("ltd", e) + z("dcl", e) + z("pref", e))
        avg = (TA1 + TA0) / 2
        rsst = ((wc(b1) - wc(b0)) + (nco(b1) - nco(b0)) + (fin(b1) - fin(b0))) / avg
        ch_rec = (z("ar", b1) - z("ar", b0)) / avg
        ch_inv = (z("inv", b1) - z("inv", b0)) / avg
        soft = (TA1 - z("ppe", b1) - z("cash", b1)) / TA1
        cs1 = S1 - (z("ar", b1) - z("ar", b0))
        ta_prev2 = facts_prev_assets(facts, b0) if facts else None
        cs0 = S0 - (z("ar", b0) - (facts_prev_ar(facts, b0) or z("ar", b0))) if facts else S0
        ch_cs = cs1 / cs0 - 1 if cs0 else 0.0
        roa1 = g("ni", f1) / avg
        roa0 = g("ni", f0) / ((TA0 + ta_prev2) / 2) if ta_prev2 else g("ni", f0) / TA0
        issue = 1.0 if (z("iss_eq", f1) > 0 or z("iss_debt", f1) > 0) else 0.0
        pv = -7.893 + 0.790 * rsst + 2.518 * ch_rec + 1.191 * ch_inv + 1.979 * soft + 0.171 * ch_cs - 0.932 * (roa1 - roa0) + 1.029 * issue
        p = math.exp(pv) / (1 + math.exp(pv))
        out["dechow_f"] = p / 0.0037
    except Exception:
        out["dechow_f"] = None
    out["year_end"] = b1
    return out


_PREV = {}


def _first_reported(facts, tag, end):
    g = facts.get("facts", {}).get("us-gaap", {})
    pts = [p for u in g.get(tag, {}).get("units", {}).values() for p in u if p.get("end") == end and "start" not in p]
    return min(pts, key=lambda p: p["filed"])["val"] if pts else None


def _prior_end(facts, end):
    g = facts.get("facts", {}).get("us-gaap", {})
    ends = sorted({p["end"] for u in g.get("Assets", {}).get("units", {}).values() for p in u if "start" not in p and 330 <= days(p["end"], end) <= 400})
    return ends[-1] if ends else None


def facts_prev_assets(facts, end):
    e = _prior_end(facts, end)
    return _first_reported(facts, "Assets", e) if e else None


def facts_prev_ar(facts, end):
    e = _prior_end(facts, end)
    return _first_reported(facts, "AccountsReceivableNetCurrent", e) if e else None


def run_one(cik, fy=None):
    facts = sl._get(sl.FACTS_URL.format(cik=cik), f"facts_{cik}.json")
    if not facts:
        return None, "no company facts"
    accn = original_10k(facts, fy)
    if not accn:
        return None, f"no original 10-K for FY{fy}"
    s = scores(values(facts, accn), facts)
    return (s, None) if s else (None, "not enough tagged lines")


def main():
    cases = []
    for name, fy, what in CASES:
        try:
            cik = int(name.split("|")[1]) if "|" in name else find_cik(name)
            name = name.split("|")[0]
            s, err = run_one(cik, fy) if cik else (None, "CIK not found")
        except Exception as e:
            s, err = None, f"{type(e).__name__}: {e}"
        cases.append({"name": name, "fy": fy, "what": what, **(s or {"error": err})})
    sp = json.load(open(os.path.join(os.path.dirname(HERE), "data", "sp500.json"), encoding="utf-8"))
    ctrl = []
    for r in sp:
        if r.get("s") in ("Financials", "Real Estate"):
            continue
        try:
            cik, _ = sl.lookup_cik(r["t"])
            s, err = run_one(cik)
            if s:
                ctrl.append({"t": r["t"], **s})
        except Exception:
            pass
    def rate(rows, f):
        v = [x for x in rows if "error" not in x and f(x) is not None]
        return round(100 * sum(1 for x in v if f(x)) / len(v), 1) if v else None, len(v)
    tests = {
        "Beneish M > -1.78": lambda x: x["beneish_m"] > -1.78 if x.get("beneish_vars", 0) >= 6 else None,
        "Beneish M > -2.22": lambda x: x["beneish_m"] > -2.22 if x.get("beneish_vars", 0) >= 6 else None,
        "Dechow F > 1.0": lambda x: x["dechow_f"] > 1.0 if x.get("dechow_f") is not None else None,
        "Dechow F > 1.4": lambda x: x["dechow_f"] > 1.4 if x.get("dechow_f") is not None else None,
        "Dechow F > 2.45": lambda x: x["dechow_f"] > 2.45 if x.get("dechow_f") is not None else None,
        "Beneish > -1.78 AND still > -1.78 ex-growth": lambda x: (x["beneish_m"] > -1.78 and x["beneish_m_ex_growth"] > -1.78) if x.get("beneish_vars", 0) >= 6 else None,
        "Sloan accruals > 10%": lambda x: x["sloan"] > 0.10 if x.get("sloan") is not None else None,
        "Beneish > -1.78 OR Dechow > 1.4": lambda x: (x["beneish_m"] > -1.78 and x.get("beneish_vars", 0) >= 6) or (x.get("dechow_f") or 0) > 1.4,
    }
    summary = {k: {"cases_hit_pct": rate(cases, f)[0], "cases_n": rate(cases, f)[1],
                   "sp500_hit_pct": rate(ctrl, f)[0], "sp500_n": rate(ctrl, f)[1]} for k, f in tests.items()}
    json.dump({"note": "values as first reported in the original 10-K (accession-level), not restated",
               "cases": cases, "summary": summary, "control_sp500": ctrl},
              open(os.path.join(HERE, "fraud_test.json"), "w", encoding="utf-8"), indent=1)
    for c in cases:
        if "error" in c:
            print(f"{c['name']:28s} FY{c['fy']}  ERROR {c['error']}")
        else:
            print(f"{c['name']:28s} FY{c['fy']}  M={c['beneish_m']:.2f} ({c['beneish_vars']} vars)  F={c['dechow_f'] if c['dechow_f'] is None else round(c['dechow_f'], 2)}  Sloan={c['sloan'] if c['sloan'] is None else round(c['sloan'], 3)}")
    print()
    for k, v in summary.items():
        print(f"{k:34s} cases {v['cases_hit_pct']}% of {v['cases_n']}   S&P 500 {v['sp500_hit_pct']}% of {v['sp500_n']}")


if __name__ == "__main__":
    main()
