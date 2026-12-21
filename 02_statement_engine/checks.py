"""Accounting checks that every company's numbers must pass, with no second data source needed.

Why: hand-checking 6,000 companies is impossible, so each loaded statement is tested against identities that hold
for every company (assets = liabilities + equity, the four quarters add up to the year, a part is never bigger than
its whole, EPS x diluted shares = net income...). A value that fails is FAIL-CLOSED: marked unverified, so the
metrics that use it show blank instead of a wrong number, and the page says why.

run(annual, quarterly) -> list of results {id, status ('fail' | 'warn'), table, period, rows, detail}
apply(df, results, table) -> copy of df with attrs['unverified'] = {row: [periods]} + a note per failure
summary(results) -> the counts the page shows
The audit (tools/audit_filers.py) runs the same checks on every SEC filer and groups failures by id (= by cause).
"""
import math

import pandas as pd

# id -> (what it tests, status when it fails). 'fail' blanks the values; 'warn' only reports (legal but rare).
CHECKS = {
    "BAL": ("Total assets = total liabilities + equity (within 1 %)", "fail"),
    "PART": ("A part is not bigger than its whole (cash, receivables, inventory <= current assets <= total assets...)", "fail"),
    "SIGN": ("Values that cannot be negative are not negative (revenue, assets, shares, capex)", "fail"),
    "NEGREV": ("Negative revenue as filed (possible for asset managers reversing fees)", "warn"),
    "QSUM": ("The four quarters add up to the fiscal year (revenue, income, cash flow lines)", "fail"),
    "EPS": ("Diluted EPS x diluted shares = net income to common shareholders (cent rounding + 2 %)", "fail"),
    "SHR": ("Shares outstanding within 3x of the diluted share count (share-class / scale errors)", "fail"),
    "OI": ("Operating income is not bigger than revenue", "warn"),
}

QSUM_ROWS = ["Revenue", "COGS", "Operating Income", "Net Income", "Operating Cash Flow", "Capex", "Depreciation",
             "Interest Expense", "Net Interest Income", "Noninterest Income"]
# (part, whole) pairs; tolerance 1 % of the whole
PARTS = [("Cash", "Current Assets"), ("Receivables", "Current Assets"), ("Inventory", "Current Assets"),
         ("Current Assets", "Total Assets"), ("PP&E", "Total Assets"), ("Goodwill", "Total Assets"),
         ("Current Liabilities", "Total Liabilities"), ("Total Debt", "Total Liabilities"),
         ("Equity", "Total Assets"), ("Short-term Investments", "Current Assets")]
NONNEG = ["Revenue", "Total Assets", "Shares", "Shares Outstanding", "Capex", "COGS", "Cash", "Current Assets",
          "Current Liabilities", "Total Debt", "Inventory", "Receivables", "PP&E", "Goodwill"]


def _f(x):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(x) else x


def _cells(df):
    """{period: {line: value}} incl. the extra lines; cells copied from the nearest period are left out."""
    ex = df.attrs.get("extras") or {}
    inv = df.attrs.get("investments") or {}
    filled = df.attrs.get("filled") or {}
    out = {}
    for c in df.columns:
        d = {r: _f(df.loc[r, c]) for r in df.index}
        for k, vals in ex.items():
            if not k.startswith("_") and k not in d:
                d[k] = _f(vals.get(c))
        if c in inv:
            d["Short-term Investments"] = _f(inv[c])
        for r, cs in filled.items():
            if c in cs:
                d[r] = None
        out[c] = d
    return out


def _res(cid, table, period, rows, detail):
    return {"id": cid, "status": CHECKS[cid][1], "table": table, "period": period, "rows": list(rows), "detail": detail}


def _period_checks(df, table, n):
    res = []
    derived_liab = set(df.attrs.get("liab_derived") or [])
    derived_rev = {f["period"] for f in df.attrs.get("filings") or [] if f.get("derived")}
    cells = _cells(df)
    cols = list(cells)
    stand_in = set((df.attrs.get("filled") or {}).get("Shares", []))
    for c, d in cells.items():
        ta, tl, eq = d.get("Total Assets"), d.get("Total Liabilities"), d.get("Equity")
        if ta and tl is not None and eq is not None and c not in derived_liab:
            n[0] += 1
            gap = ta - tl - eq
            if abs(gap) > 0.01 * abs(ta):
                res.append(_res("BAL", table, c, ["Total Assets", "Total Liabilities", "Equity"],
                                f"assets {ta:,.0f} vs liabilities + equity {tl + eq:,.0f} (gap {gap / ta:+.1%})"))
        for part, whole in PARTS:
            p, w = d.get(part), d.get(whole)
            if p is None or w is None or w <= 0:
                continue
            n[0] += 1
            if p > w * 1.01:
                res.append(_res("PART", table, c, [part], f"{part} {p:,.0f} > {whole} {w:,.0f}"))
        for r in NONNEG:
            v = d.get(r)
            n[0] += v is not None
            if v is not None and v < 0:
                if r == "Revenue" and c not in derived_rev and df.attrs.get("filings"):   # filed as negative
                    res.append(_res("NEGREV", table, c, [r], f"revenue filed as negative ({v:,.0f})"))
                else:
                    res.append(_res("SIGN", table, c, [r], f"{r} is negative ({v:,.0f})"))
        eps, sh, ni, nic = d.get("EPS Diluted"), d.get("Shares"), d.get("Net Income"), d.get("Net Income to Common")
        widen = 0.0
        if sh is None and c in stand_in and "Shares" in df.index:
            # Q4: no quarterly share count is filed, only the year's average: test against it, with the tolerance
            # widened by how much the share count moved over the year (the quarter's count lies in that range)
            sh = _f(df.loc["Shares", c])
            i = cols.index(c)
            so_now, so_then = d.get("Shares Outstanding"), cells[cols[i - 3]].get("Shares Outstanding") if i >= 3 else None
            widen = abs(so_now / so_then - 1) if so_now and so_then else 0.10
        if eps is not None and sh and ni is not None and abs(ni) > 0:
            n[0] += 1
            implied = eps * sh
            # EPS is net income to common (after preferred dividends) / diluted shares, rounded to the cent:
            # allow the rounding (half a cent a share) + 2 % (two-class method, anti-dilutive shares in a loss year)
            ok = any(abs(implied - x) <= 0.005 * sh + (0.02 + widen) * abs(x) for x in (ni, nic) if x is not None)
            if not ok:
                res.append(_res("EPS", table, c, ["EPS Diluted"],
                                f"EPS {eps:.2f} x {sh:,.0f} diluted shares = {implied:,.0f} vs net income {ni:,.0f}"
                                + (f" (to common {nic:,.0f})" if nic is not None else "")))
        so = d.get("Shares Outstanding")
        n[0] += bool(so and sh)
        if so and sh and not (1 / 3 <= so / sh <= 3):
            res.append(_res("SHR", table, c, ["Shares Outstanding"],
                            f"shares outstanding {so:,.0f} vs diluted shares {sh:,.0f} (x{so / sh:.2f})"))
        rev, oi = d.get("Revenue"), d.get("Operating Income")
        n[0] += bool(rev and rev > 0 and oi is not None)
        if rev and oi is not None and rev > 0 and oi > rev * 1.01:
            res.append(_res("OI", table, c, ["Operating Income"], f"operating income {oi:,.0f} > revenue {rev:,.0f}"))
    return res


def _qsum(annual, quarterly, n):
    """Each fiscal year vs the 4 quarters that end inside it (from 371 days before the year end up to the year end)."""
    res = []
    ae, qe = annual.attrs.get("ends") or {}, quarterly.attrs.get("ends") or {}
    if not ae or not qe:
        return res
    A, Q = _cells(annual), _cells(quarterly)
    qd = sorted((pd.Timestamp(v), k) for k, v in qe.items() if k in Q)
    for fy, end in ae.items():
        if fy not in A:
            continue
        e = pd.Timestamp(end)
        win = [(d, k) for d, k in qd if e - pd.Timedelta(days=371) < d <= e + pd.Timedelta(days=3)]
        if len(win) != 4 or abs((win[-1][0] - e).days) > 3 or \
                not all(80 <= (b[0] - a[0]).days <= 125 for a, b in zip(win, win[1:])):
            continue
        inside = [k for d, k in win]
        rev = abs(A[fy].get("Revenue") or 0)
        for r in QSUM_ROWS:
            fv = A[fy].get(r)
            qv = [Q[k].get(r) for k in inside]
            if fv is None or any(v is None for v in qv):
                continue
            s = sum(qv)
            n[0] += 1
            tol = max(0.005 * abs(fv), 0.001 * rev, 1e3)
            if abs(s - fv) > tol:
                res.append({**_res("QSUM", "quarterly", ", ".join(inside), [r],
                                   f"{r}: quarters {', '.join(inside)} add up to {s:,.0f}, {fy} is {fv:,.0f} "
                                   f"({(s - fv) / abs(fv) if fv else 0:+.1%})"), "periods": inside, "fy": fy})
    return res


def run(annual, quarterly=None, counter=None):
    """counter: optional [0] list that receives the number of individual tests run (for 'N of M passed')."""
    n = counter if counter is not None else [0]
    res = []
    if annual is not None:
        res += _period_checks(annual, "annual", n)
    if quarterly is not None:
        res += _period_checks(quarterly, "quarterly", n)
    if annual is not None and quarterly is not None:
        res += _qsum(annual, quarterly, n)
    return res


def apply(df, results, table):
    """Copy of df whose failed values are marked unverified (metrics treat them as not reported)."""
    if df is None:
        return df
    bad = {}
    notes = []
    for r in results:
        if r["status"] != "fail" or r["table"] != table:
            continue
        periods = r.get("periods") or [r["period"]]
        for row in r["rows"]:
            for p in periods:
                if p not in bad.setdefault(row, []):
                    bad[row].append(p)
        notes.append(f"Not shown, failed a check ({CHECKS[r['id']][0].split(' (')[0].lower()}): {r['detail']}")
    out = df.copy()
    out.attrs = {**df.attrs}
    if bad:
        out.attrs["unverified"] = bad
        out.attrs["notes"] = list(df.attrs.get("notes", [])) + notes
    return out


def summary(results, tests=None):
    fails = [r for r in results if r["status"] == "fail"]
    warns = [r for r in results if r["status"] == "warn"]
    return {"tests": tests,
            "failed": [{k: r[k] for k in ("id", "status", "table", "period", "rows", "detail")} for r in fails],
            "warned": [{k: r[k] for k in ("id", "status", "table", "period", "rows", "detail")} for r in warns],
            "legend": {k: v[0] for k, v in CHECKS.items()}}
