"""Convert yfinance statements into the engine's input format (line items as rows, years as columns)."""
import numpy as np
import pandas as pd

# engine line item -> (statement, candidate yfinance row labels in order of preference)
MAP = {
    "Revenue": ("inc", ["Total Revenue", "Operating Revenue"]),
    "COGS": ("inc", ["Cost Of Revenue", "Reconciled Cost Of Revenue"]),
    "Operating Income": ("inc", ["Operating Income", "EBIT"]),
    "Interest Expense": ("inc", ["Interest Expense", "Interest Expense Non Operating"]),
    "Net Income": ("inc", ["Net Income", "Net Income Common Stockholders"]),
    "Depreciation": ("cf", ["Depreciation And Amortization", "Depreciation Amortization Depletion", "Depreciation"]),
    "Cash": ("bs", ["Cash And Cash Equivalents", "Cash Cash Equivalents And Short Term Investments"]),
    "Receivables": ("bs", ["Accounts Receivable", "Receivables"]),
    "Inventory": ("bs", ["Inventory"]),
    "Current Assets": ("bs", ["Current Assets"]),
    "PP&E": ("bs", ["Net PPE"]),
    "Total Assets": ("bs", ["Total Assets"]),
    "Current Liabilities": ("bs", ["Current Liabilities"]),
    "Total Debt": ("bs", ["Total Debt"]),
    "Total Liabilities": ("bs", ["Total Liabilities Net Minority Interest"]),
    "Equity": ("bs", ["Stockholders Equity", "Common Stock Equity"]),
    "Retained Earnings": ("bs", ["Retained Earnings"]),
    "Shares": ("bs", ["Ordinary Shares Number", "Share Issued"]),
    "Operating Cash Flow": ("cf", ["Operating Cash Flow", "Cash Flow From Continuing Operating Activities"]),
    "Capex": ("cf", ["Capital Expenditure"]),
}
# second-choice rows on another statement, used year by year where the main rows are blank
FALLBACK = {"Depreciation": [("inc", "Reconciled Depreciation")],
            "Operating Income": [("inc", "Total Operating Income As Reported")]}
# extra lines for the rule-book metrics (same names as sec_loader.EXTRA_FLOW / EXTRA_STOCK); blank stays blank
EXTRA = {
    "EPS Diluted": ("inc", ["Diluted EPS"]), "Pre-tax Income": ("inc", ["Pretax Income"]),
    "Income Tax": ("inc", ["Tax Provision"]), "R&D": ("inc", ["Research And Development"]),
    "SG&A": ("inc", ["Selling General And Administration"]), "Stock-based Comp": ("cf", ["Stock Based Compensation"]),
    "Dividends Paid": ("cf", ["Cash Dividends Paid", "Common Stock Dividend Paid"]),
    "Buybacks": ("cf", ["Repurchase Of Capital Stock", "Common Stock Payments"]),
    "Stock Issued": ("cf", ["Common Stock Issuance"]), "Debt Issued": ("cf", ["Long Term Debt Issuance"]),
    "Debt Repaid": ("cf", ["Long Term Debt Payments"]), "Interest Paid": ("cf", ["Interest Paid Supplemental Data"]),
    "Acquisitions": ("cf", ["Purchase Of Business"]),
    "Accounts Payable": ("bs", ["Accounts Payable"]), "Goodwill": ("bs", ["Goodwill"]),
    "Intangibles": ("bs", ["Other Intangible Assets"]), "Gross PP&E": ("bs", ["Gross PPE"]),
    "Long-term Debt": ("bs", ["Long Term Debt"]), "Shares Outstanding": ("bs", ["Ordinary Shares Number", "Share Issued"]),
    "Minority Interest": ("bs", ["Minority Interest"]), "Preferred Stock": ("bs", ["Preferred Stock"]),
}
OUTFLOWS = ("Dividends Paid", "Buybacks", "Acquisitions", "Debt Repaid", "Interest Paid")


def from_statements(inc, bs, cf, verbose=True, quarterly=False):
    src = {"inc": inc, "bs": bs, "cf": cf}
    years = sorted(set(inc.columns) & set(bs.columns) & set(cf.columns))   # oldest -> newest
    rows, missing = {}, []
    for item, (which, names) in MAP.items():
        df = src[which]
        # combine every candidate row, year by year, in order of preference (Yahoo leaves different gaps
        # depending on where it is asked from, e.g. a cloud server vs. a home PC)
        cands = [df.loc[n, years] for n in names if n in df.index]
        cands += [src[w].loc[n, years] for w, n in FALLBACK.get(item, []) if n in src[w].index]
        row = pd.Series(np.nan, index=years, dtype=float)
        for c in cands:
            row = row.combine_first(c.astype(float))
        if row.isna().all():
            missing.append(item)
        rows[item] = row
    out = pd.DataFrame(rows).T
    # accounting identities for rows Yahoo sometimes leaves out (seen from cloud servers):
    # liabilities (excl. minority interest) = total assets - total equity incl. minority interest
    if out.loc["Total Liabilities"].isna().any():
        teq = next((bs.loc[n, years].astype(float) for n in ["Total Equity Gross Minority Interest"] if n in bs.index), None)
        if teq is None:
            mi = bs.loc["Minority Interest", years].astype(float).fillna(0) if "Minority Interest" in bs.index else 0
            teq = out.loc["Equity"] + mi
        out.loc["Total Liabilities"] = out.loc["Total Liabilities"].combine_first(out.loc["Total Assets"] - teq)
        if "Total Liabilities" in missing and out.loc["Total Liabilities"].notna().any():
            missing.remove("Total Liabilities")
    # total debt = long-term + current debt (both incl. leases), only where Yahoo leaves the total blank
    rebuilt = []
    if out.loc["Total Debt"].isna().any():
        lt = next((bs.loc[n, years].astype(float) for n in ["Long Term Debt And Capital Lease Obligation", "Long Term Debt"] if n in bs.index), None)
        if lt is not None:
            cur = next((bs.loc[n, years].astype(float) for n in ["Current Debt And Capital Lease Obligation", "Current Debt"] if n in bs.index), 0)
            parts = lt + (cur.fillna(0) if isinstance(cur, pd.Series) else 0)
            gap = out.loc["Total Debt"].isna() & lt.notna()
            out.loc["Total Debt"] = out.loc["Total Debt"].where(~gap, parts)
            rebuilt = list(gap[gap].index)
            if "Total Debt" in missing and out.loc["Total Debt"].notna().any():
                missing.remove("Total Debt")
    # Yahoo's "Total Liabilities Net Minority Interest" excludes non-controlling interest, so
    # assets != liabilities + shareholders' equity. Treat NCI as a non-shareholder claim.
    if "Minority Interest" in bs.index:
        out.loc["Total Liabilities"] = out.loc["Total Liabilities"] + bs.loc["Minority Interest", years].astype(float).fillna(0)
    out.loc["Capex"] = out.loc["Capex"].abs()                     # yfinance reports capex as negative
    out.loc["Interest Expense"] = out.loc["Interest Expense"].abs()
    if "Inventory" in missing:                                    # service firms carry none: 0 is the honest value
        out.loc["Inventory"] = 0.0
        missing.remove("Inventory")
    elif out.loc["Inventory"].isna().any():                       # e.g. Alphabet: inventory stopped being reported separately
        if verbose:                                               # (immaterial, folded into other current assets) -> treat as 0
            print("NOTE: Inventory not reported for", [str(c.year) for c in out.columns[out.loc["Inventory"].isna()]], "-> set to 0")
        out.loc["Inventory"] = out.loc["Inventory"].fillna(0.0)
    # annual -> "FY2025"; quarterly -> calendar quarter of the period end, e.g. "Q3 2026"
    mid = lambda c: c - pd.Timedelta(days=45)        # label by the middle of the quarter (fiscal calendars)
    labels = {c: (f"Q{(mid(c).month - 1) // 3 + 1} {mid(c).year}" if quarterly else f"FY{(c - pd.Timedelta(days=15)).year}") for c in out.columns}
    if len(set(labels.values())) < len(labels):          # fiscal quarters straddling calendar ones (Costco)
        labels = {c: f"{c:%b %Y}" for c in out.columns}
    ends = {labels[c]: str(c)[:10] for c in out.columns}
    extras = {}
    for name, (which, names) in EXTRA.items():
        d = {}
        for n in names:
            if n in src[which].index:
                for c in out.columns:
                    v = src[which].loc[n, c] if c in src[which].columns else np.nan
                    if pd.notna(v) and labels[c] not in d:
                        d[labels[c]] = abs(float(v)) if name in OUTFLOWS else float(v)
        extras[name] = d
    out.columns = [labels[c] for c in out.columns]
    # lines Yahoo has for no period at all: interest expense = not reported separately (0); the lines some business
    # models lack (insurers: no cost of sales or current assets) stay blank and their ratios show —
    from sec_loader import CORE, NOT_ALWAYS
    pre = []
    if out.loc["Interest Expense"].isna().all():
        out.loc["Interest Expense"] = 0.0
        pre.append("Interest Expense set to 0: Yahoo has no separate interest line for this company")
    optional = [r for r in NOT_ALWAYS if r in out.index and out.loc[r].isna().all()]
    if optional:
        pre.append(f"Not reported: {', '.join(optional)}; ratios that use them show —")
    need = [r for r in out.index if r not in optional]
    # Yahoo's oldest year is often half-empty: drop years with blanks, keep the clean recent ones
    clean = out.loc[:, out.loc[need].notna().all()]
    if clean.shape[1] < 2:                       # too few complete years: drop only years missing a core line, fill the rest
        clean = out.loc[:, out.loc[CORE].notna().all()].copy()
        for r in need:
            row = clean.loc[r].astype(float)
            if row.isna().any() and not row.isna().all():
                clean.loc[r] = row.ffill().bfill()
                clean.attrs.setdefault("filled", {})[r] = list(row.index[row.isna()])
                pre.append(f"{r} not in Yahoo for {', '.join(row.index[row.isna()])}: the nearest period's value is used")
    gaps = {c: [r for r in need if pd.isna(out.loc[r, c])] for c in out.columns if c not in clean.columns}
    filled = dict(clean.attrs.get("filled", {}))
    clean.attrs["notes"] = pre + [f"{c} left out: Yahoo has no {', '.join(r)}" for c, r in gaps.items()]
    clean.attrs["ends"] = ends
    clean.attrs["optional"] = optional
    clean.attrs["filled"] = filled
    clean.attrs["extras"] = extras
    out.attrs["ends"] = ends
    lab = lambda c: f"Q{((c - pd.Timedelta(days=45)).month - 1) // 3 + 1} {(c - pd.Timedelta(days=45)).year}" if quarterly else f"FY{(c - pd.Timedelta(days=15)).year}"
    if rebuilt:
        clean.attrs["notes"].append("Total debt rebuilt from long-term + current debt for " + ", ".join(lab(c) for c in rebuilt))
    if verbose and clean.shape[1] < out.shape[1]:
        print("NOTE: dropped years with blank rows:", [c for c in out.columns if c not in clean.columns])
    if verbose and missing:
        print("WARNING, rows not found (fill them by hand):", missing)
    return clean if clean.shape[1] >= 2 else out


def from_yfinance(ticker, verbose=True, quarterly=False):
    import os, sys
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from yf_setup import yf
    t = yf().Ticker(ticker)
    if quarterly:   # Yahoo keeps ~5 quarters of cash flow, so ~5 complete quarters: enough for one YoY
        return from_statements(t.quarterly_income_stmt, t.quarterly_balance_sheet, t.quarterly_cashflow, verbose, True)
    return from_statements(t.income_stmt, t.balance_sheet, t.cashflow, verbose)
