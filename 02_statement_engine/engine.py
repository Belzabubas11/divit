"""Project 2: Automated Financial Statement Analysis Engine.
Input: one Excel/CSV with line items as rows and fiscal years as columns (oldest -> newest)."""
import numpy as np
import pandas as pd

REQUIRED = ["Revenue", "COGS", "Operating Income", "Interest Expense", "Net Income", "Depreciation",
            "Cash", "Receivables", "Inventory", "Current Assets", "PP&E", "Total Assets",
            "Current Liabilities", "Total Debt", "Total Liabilities", "Equity", "Retained Earnings",
            "Shares", "Operating Cash Flow", "Capex"]


# ---------- 1. Load + validate ----------------------------------------------
def validate(df):
    """Missing rows and blank cells both stop the engine (blanks silently disable rules)."""
    optional = list(getattr(df, "attrs", {}).get("optional", []))   # lines the company does not report (insurers, REITs)
    df = df.copy()
    df.index = df.index.astype(str).str.strip()
    missing = [r for r in REQUIRED if r not in df.index]
    if missing:
        raise ValueError(f"Missing line items: {missing}")
    df = df.loc[REQUIRED].apply(pd.to_numeric, errors="coerce").astype(float)
    blanks = [f"{r} {c}" for r in df.index for c in df.columns if pd.isna(df.loc[r, c]) and r not in optional]
    if blanks:
        raise ValueError(f"Blank or non-numeric cells (fill them from the annual report): {blanks[:10]}")
    if df.shape[1] < 2:
        raise ValueError("Need at least two fiscal years")
    df.attrs["optional"] = optional
    return df


def load_statements(path):
    p = str(path)
    df = pd.read_excel(path, index_col=0) if p.endswith(("xlsx", "xls")) else pd.read_csv(path, index_col=0)
    return validate(df)


def check_balance(df, tol=0.01):
    """Assets must equal liabilities + equity. The first thing a reviewer tests."""
    gap = (df.loc["Total Assets"] - df.loc["Total Liabilities"] - df.loc["Equity"]).abs()
    bad = gap[gap > tol * df.loc["Total Assets"]]
    return [f"Balance sheet does not balance in {y} (gap {v:,.0f})" for y, v in bad.items()]


# ---------- 2. Ratios (every one is a one-line formula) ---------------------
def ratios(df):
    d = df
    avg = lambda s: (s + s.shift(1)) / 2          # average balance for flow/stock ratios
    r = pd.DataFrame(index=d.columns)
    r["Gross margin"] = 1 - d.loc["COGS"] / d.loc["Revenue"]
    r["Operating margin"] = d.loc["Operating Income"] / d.loc["Revenue"]
    r["Net margin"] = d.loc["Net Income"] / d.loc["Revenue"]
    r["ROE"] = d.loc["Net Income"] / avg(d.loc["Equity"])
    r["ROA"] = d.loc["Net Income"] / avg(d.loc["Total Assets"])
    r["Current ratio"] = d.loc["Current Assets"] / d.loc["Current Liabilities"]
    r["Debt/Equity"] = d.loc["Total Debt"] / d.loc["Equity"]
    r["Interest coverage"] = d.loc["Operating Income"] / d.loc["Interest Expense"].replace(0, np.nan)
    r["DSO (days)"] = d.loc["Receivables"] / d.loc["Revenue"] * 365
    r["DIO (days)"] = d.loc["Inventory"] / d.loc["COGS"] * 365
    r["Asset turnover"] = d.loc["Revenue"] / avg(d.loc["Total Assets"])
    r["Cash conversion (CFO/NI)"] = d.loc["Operating Cash Flow"] / d.loc["Net Income"]
    r["Free cash flow"] = d.loc["Operating Cash Flow"] - d.loc["Capex"]
    return r.T


def trends(df):
    """YoY growth for every line and the multi-year CAGR for revenue and net income."""
    yoy = df.pct_change(axis=1)
    n = df.shape[1] - 1
    cagr = {}
    for k in ("Revenue", "Net Income"):
        a, b = df.loc[k].iloc[0], df.loc[k].iloc[-1]
        cagr[k] = (b / a) ** (1 / n) - 1 if a > 0 and b > 0 else np.nan
    return yoy, cagr


def dupont(df):
    """Extension 3: ROE = net margin x asset turnover x equity multiplier."""
    avg = lambda s: (s + s.shift(1)) / 2
    nm = df.loc["Net Income"] / df.loc["Revenue"]
    at = df.loc["Revenue"] / avg(df.loc["Total Assets"])
    em = avg(df.loc["Total Assets"]) / avg(df.loc["Equity"])
    return pd.DataFrame({"Net margin": nm, "Asset turnover": at, "Equity multiplier": em,
                         "ROE": nm * at * em}).T


# ---------- 3. Scores: Altman Z (public manufacturer) and Piotroski F -------
def altman_z(df):
    d = df
    ta = d.loc["Total Assets"]
    wc = d.loc["Current Assets"] - d.loc["Current Liabilities"]
    ebit = d.loc["Operating Income"]
    # market value of equity needs a price; this version uses book equity (stated in the README)
    return (1.2 * wc / ta + 1.4 * d.loc["Retained Earnings"] / ta + 3.3 * ebit / ta
            + 0.6 * d.loc["Equity"] / d.loc["Total Liabilities"] + 1.0 * d.loc["Revenue"] / ta)


def piotroski(df):
    """9 binary tests of profitability, leverage and efficiency. Returns score per year (2nd year on)."""
    d = df
    ta = d.loc["Total Assets"]
    out = {}
    for i in range(1, d.shape[1]):
        y, p = d.columns[i], d.columns[i - 1]
        roa = lambda c: d.loc["Net Income", c] / d.loc["Total Assets", c]
        tests = [
            roa(y) > 0,
            d.loc["Operating Cash Flow", y] > 0,
            roa(y) > roa(p),
            d.loc["Operating Cash Flow", y] > d.loc["Net Income", y],
            d.loc["Total Debt", y] / ta[y] < d.loc["Total Debt", p] / ta[p],
            d.loc["Current Assets", y] / d.loc["Current Liabilities", y] >
            d.loc["Current Assets", p] / d.loc["Current Liabilities", p],
            d.loc["Shares", y] <= d.loc["Shares", p],
            (1 - d.loc["COGS", y] / d.loc["Revenue", y]) > (1 - d.loc["COGS", p] / d.loc["Revenue", p]),
            d.loc["Revenue", y] / ta[y] > d.loc["Revenue", p] / ta[p],
        ]
        out[y] = int(sum(bool(t) for t in tests))
    return pd.Series(out)


# ---------- 4. Red-flag rules (each rule is explicit and explainable) -------
RULES = [  # (name, threshold text) - listed in the README and the Excel report
    ("Receivables days", "DSO up > 15% vs prior year"),
    ("Inventory days", "DIO up > 20% vs prior year"),
    ("Earnings quality", "CFO / net income < 0.8"),
    ("Liquidity", "Current ratio < 1.0"),
    ("Interest coverage", "Operating income / interest < 3x"),
    ("Gross margin", "Down > 3 percentage points"),
    ("Free cash flow", "Turned negative"),
    ("Receivables vs revenue", "Receivables growth > 1.25x revenue growth"),
    ("Altman Z", "Below 1.8 (distress zone)"),
]


def red_flags(df):
    r = ratios(df)
    y, p = df.columns[-1], df.columns[-2]
    flags = check_balance(df)

    def add(cond, msg):
        if bool(cond):
            flags.append(msg)

    # a prior value of 0 means "none reported", not a base to grow from: those rules then stay silent
    add(r.loc["DSO (days)", p] > 0 and r.loc["DSO (days)", y] > 1.15 * r.loc["DSO (days)", p],
        f"Receivables days up {r.loc['DSO (days)', y] / r.loc['DSO (days)', p] - 1:.0%}: "
        "revenue may be booked faster than cash arrives")
    add(r.loc["DIO (days)", p] > 0 and r.loc["DIO (days)", y] > 1.20 * r.loc["DIO (days)", p],
        "Inventory days up more than 20%: slow sales or obsolete stock")
    add(r.loc["Cash conversion (CFO/NI)", y] < 0.8,
        f"Operating cash flow is only {r.loc['Cash conversion (CFO/NI)', y]:.2f}x net income: earnings quality is weak")
    add(r.loc["Current ratio", y] < 1.0,
        f"Current ratio {r.loc['Current ratio', y]:.2f} is below 1: short-term liquidity risk")
    add(r.loc["Interest coverage", y] < 3.0,
        f"Interest coverage {r.loc['Interest coverage', y]:.1f}x is below 3x")
    add(r.loc["Gross margin", y] < r.loc["Gross margin", p] - 0.03, "Gross margin fell more than 3 points")
    add(r.loc["Free cash flow", y] < 0 <= r.loc["Free cash flow", p], "Free cash flow turned negative")
    add(df.loc["Receivables", y] / df.loc["Receivables", p] > 1.25 * df.loc["Revenue", y] / df.loc["Revenue", p],
        "Receivables growing much faster than revenue")
    z = altman_z(df)[y]
    add(z < 1.8, f"Altman Z {z:.2f} is in the distress zone (below 1.8)")
    return flags


def narrative(name, res):
    """Extension 6: three sentences an analyst could send. Numbers come only from the engine."""
    y = res["ratios"].columns[-1]
    r = res["ratios"][y]
    z, f = res["altman_z"].iloc[-1], res["piotroski"].iloc[-1]
    s1 = (f"{name} grew revenue at {res['cagr']['Revenue']:.1%} a year, with a {r['Net margin']:.1%} net margin "
          f"and {r['Cash conversion (CFO/NI)']:.2f}x cash conversion in {y}.")
    s2 = (f"Altman Z is {z:.2f} ({'safe' if z > 3 else 'grey zone' if z >= 1.8 else 'distress'}, book-equity version) "
          f"and Piotroski F is {f}/9.")
    s3 = (f"{len(res['flags'])} red flag(s) fired: " + "; ".join(res["flags"][:3]) + "."
          if res["flags"] else "No red-flag rule fired; read the filing notes before calling it clean.")
    return " ".join([s1, s2, s3])


# ---------- 5. One-call report ----------------------------------------------
def analyse(path_or_df, out_xlsx=None, name="Company"):
    df = validate(path_or_df) if isinstance(path_or_df, pd.DataFrame) else load_statements(path_or_df)
    r = ratios(df)
    yoy, cagr = trends(df)
    res = {"statements": df, "ratios": r, "yoy": yoy, "cagr": cagr, "altman_z": altman_z(df),
           "piotroski": piotroski(df), "flags": red_flags(df), "dupont": dupont(df)}
    res["narrative"] = narrative(name, res)
    if out_xlsx:
        write_report(res, out_xlsx, name)
    return res


def write_report(res, path, name="Company", rules=None):
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.utils import get_column_letter
    scores = pd.DataFrame({"Altman Z": res["altman_z"]}).join(res["piotroski"].rename("Piotroski F"))
    flags = pd.DataFrame({"Red flags": res["flags"] or ["None triggered"]})
    rules = pd.DataFrame(rules or RULES, columns=["Rule", "Threshold"])
    with pd.ExcelWriter(path, engine="openpyxl") as w:
        pd.DataFrame({"Summary": [f"{name}: financial statement analysis", res["narrative"],
                                  "Altman Z uses BOOK equity (not market). Not valid for banks/insurers.",
                                  "Educational, not investment advice."]}).to_excel(w, sheet_name="Summary", index=False)
        res["statements"].to_excel(w, sheet_name="Statements")
        res["ratios"].to_excel(w, sheet_name="Ratios")
        res["yoy"].to_excel(w, sheet_name="YoY growth")
        res["dupont"].to_excel(w, sheet_name="DuPont")
        scores.to_excel(w, sheet_name="Scores")
        flags.to_excel(w, sheet_name="Red flags", index=False)
        rules.to_excel(w, sheet_name="Rules", index=False)
        navy, red = PatternFill("solid", fgColor="1F2A44"), PatternFill("solid", fgColor="FDE2E1")
        pct_rows = {"Gross margin", "Operating margin", "Net margin", "ROE", "ROA", "Pre-tax margin", "Efficiency ratio",
                    "Net interest share", "Credit cost", "Loans/Deposits", "Equity/Assets", "Cash/Deposits"}
        for ws in w.book.worksheets:
            for cell in ws[1]:
                cell.fill, cell.font = navy, Font(bold=True, color="FFFFFF")
            ws.column_dimensions["A"].width = 34 if ws.title != "Summary" else 120
            for i in range(2, ws.max_column + 1):
                ws.column_dimensions[get_column_letter(i)].width = 14
            if ws.title == "Summary":
                for row in ws.iter_rows(min_row=2):
                    for c in row:
                        c.alignment = Alignment(wrap_text=True)
            for row in ws.iter_rows(min_row=2):
                label = row[0].value
                for c in row[1:]:
                    if isinstance(c.value, float):
                        c.number_format = ("0.0%" if (ws.title in ("YoY growth",) or label in pct_rows)
                                           else "#,##0.00")
            if ws.title == "Red flags" and res["flags"]:
                for row in ws.iter_rows(min_row=2):
                    row[0].fill, row[0].font = red, Font(color="9C0006")
                ws.column_dimensions["A"].width = 100
    return path


def sample_statements(troubled=False):
    """OFFLINE TESTING ONLY: invented five-year statements. troubled=True plants classic warning signs."""
    yrs = ["FY2022", "FY2023", "FY2024", "FY2025", "FY2026"]
    rev = np.array([800, 880, 960, 1040, 1130.0])
    cogs = rev * np.array([.60, .60, .59, .59, .66 if troubled else .59])
    ni = np.array([62, 70, 80, 88, 70.0 if troubled else 96.0])
    ocf = ni * (np.array([1.2, 1.2, 1.15, 1.15, .45]) if troubled else 1.18)
    rec = rev * (np.array([45, 45, 46, 46, 68.0]) if troubled else 45) / 365
    inv = cogs * (np.array([60, 60, 61, 60, 85.0]) if troubled else 60) / 365
    ca = rec + inv + np.array([90, 95, 100, 110, 40 if troubled else 120.0])
    cl = np.array([120, 125, 130, 135, 290 if troubled else 140.0])
    debt = np.array([200, 190, 180, 170, 330 if troubled else 160.0])
    ppe = np.array([420, 440, 470, 500, 520.0])
    ta = ca + ppe
    eq = np.array([380, 420, 470, 520, 560.0])
    tl = ta - eq
    rows = {"Revenue": rev, "COGS": cogs, "Operating Income": ni * 1.6,
            "Interest Expense": debt * .05, "Net Income": ni,
            "Depreciation": [40, 42, 44, 46, 48], "Cash": ca - rec - inv, "Receivables": rec, "Inventory": inv,
            "Current Assets": ca, "PP&E": ppe, "Total Assets": ta, "Current Liabilities": cl, "Total Debt": debt,
            "Total Liabilities": tl, "Equity": eq, "Retained Earnings": eq * .6, "Shares": [100, 100, 99, 98, 98],
            "Operating Cash Flow": ocf, "Capex": [50, 55, 50, 60, 95.0]}
    return pd.DataFrame(rows, index=yrs).T.astype(float)


if __name__ == "__main__":
    import os
    import sys
    here = os.path.dirname(os.path.abspath(__file__))
    out = os.path.join(here, "outputs")
    os.makedirs(out, exist_ok=True)
    if len(sys.argv) > 1:                          # python engine.py KO   or   python engine.py my.csv
        arg = sys.argv[1]
        if os.path.exists(arg):
            src, name = arg, os.path.splitext(os.path.basename(arg))[0]
        else:
            sys.path.insert(0, here)
            import yf_loader
            src, name = yf_loader.from_yfinance(arg.upper()), arg.upper()
            src.to_csv(os.path.join(out, f"{name}_statements.csv"))
        res = analyse(src, out_xlsx=os.path.join(out, f"{name}_report.xlsx"), name=name)
        cases = [(name, res)]
    else:
        cases = [(n, analyse(sample_statements(tr), out_xlsx=os.path.join(out, f"synthetic_{n.split()[0].lower()}_report.xlsx"), name=n))
                 for n, tr in (("Healthy sample", False), ("Troubled sample", True))]
    for n, res in cases:
        print(f"\n=== {n} ===\nRevenue CAGR {res['cagr']['Revenue']:.1%} | Piotroski {res['piotroski'].iloc[-1]}/9 | "
              f"Altman Z {res['altman_z'].iloc[-1]:.2f}")
        print("\n".join("FLAG: " + f for f in res["flags"]) or "No flags")
        print(res["narrative"])
