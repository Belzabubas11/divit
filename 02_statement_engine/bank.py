"""Bank mode of the statement engine. Banks have no cost of sales, inventory or current assets: their raw
material is money (deposits in, loans out), so the industrial ratios, Altman Z and Piotroski F do not apply.
These are the ratios bank analysts use instead. Same output shape as engine.analyse()."""
import numpy as np
import pandas as pd

import engine as E

REQUIRED = ["Revenue", "Net Interest Income", "Noninterest Income", "Interest Expense", "Provision for Credit Losses",
            "Noninterest Expense", "Pre-tax Income", "Net Income", "Cash", "Loans", "Deposits", "Total Assets",
            "Total Liabilities", "Equity", "Retained Earnings", "Shares", "Operating Cash Flow"]
OPTIONAL = ["Loans", "Provision for Credit Losses"]          # not every bank tags them; ratios using them show "—"
FLOWS = ["Revenue", "Net Interest Income", "Noninterest Income", "Interest Expense", "Provision for Credit Losses",
         "Noninterest Expense", "Pre-tax Income", "Net Income", "Operating Cash Flow"]

RULES = [
    ("Efficiency ratio", "Non-interest costs above 65% of revenue"),
    ("Return on assets", "ROA below 0.5%"),
    ("Capital", "Equity below 6% of assets"),
    ("Loans vs deposits", "Loans above 100% of deposits"),
    ("Credit cost", "Provision for credit losses up more than 50%"),
    ("Deposits", "Deposits down more than 5%"),
    ("Profit", "Net loss"),
]


def validate(df):
    df = df.copy()
    df.index = df.index.astype(str).str.strip()
    missing = [r for r in REQUIRED if r not in df.index]
    if missing:
        raise ValueError(f"Missing line items: {missing}")
    df = df.loc[REQUIRED].apply(pd.to_numeric, errors="coerce").astype(float)
    blanks = [f"{r} {c}" for r in df.index if r not in OPTIONAL for c in df.columns if pd.isna(df.loc[r, c])]
    if blanks:
        raise ValueError(f"Blank or non-numeric cells: {blanks[:10]}")
    if df.shape[1] < 2:
        raise ValueError("Need at least two periods")
    return df


def ratios(d):
    avg = lambda s: (s + s.shift(1)) / 2
    r = pd.DataFrame(index=d.columns)
    rev = d.loc["Revenue"]
    r["Pre-tax margin"] = d.loc["Pre-tax Income"] / rev
    r["Net margin"] = d.loc["Net Income"] / rev
    r["ROE"] = d.loc["Net Income"] / avg(d.loc["Equity"])
    r["ROA"] = d.loc["Net Income"] / avg(d.loc["Total Assets"])
    r["Efficiency ratio"] = d.loc["Noninterest Expense"] / rev                 # cost per $ of revenue; lower = leaner
    r["Net interest share"] = d.loc["Net Interest Income"] / rev               # how much comes from lending spread
    loans = d.loc["Loans"]
    r["Credit cost"] = d.loc["Provision for Credit Losses"] / avg(loans)       # provisions per $ of loans
    r["Loans/Deposits"] = loans / d.loc["Deposits"]
    r["Equity/Assets"] = d.loc["Equity"] / d.loc["Total Assets"]               # simple capital cushion
    r["Cash/Deposits"] = d.loc["Cash"] / d.loc["Deposits"]
    return r.T


def red_flags(d):
    r = ratios(d)
    y, p = d.columns[-1], d.columns[-2]
    flags = E.check_balance(d)

    def add(cond, msg):
        if bool(cond):
            flags.append(msg)

    v = lambda k, c=y: r.loc[k, c]
    add(v("Efficiency ratio") > 0.65, f"Efficiency ratio {v('Efficiency ratio'):.0%}: costs eat most of revenue")
    add(v("ROA") < 0.005, f"Return on assets {v('ROA'):.2%} is below 0.5%")
    add(v("Equity/Assets") < 0.06, f"Equity is only {v('Equity/Assets'):.1%} of assets: thin capital cushion")
    add(v("Loans/Deposits") > 1.0, f"Loans are {v('Loans/Deposits'):.0%} of deposits: lending more than it takes in")
    pv, pp = d.loc["Provision for Credit Losses", y], d.loc["Provision for Credit Losses", p]
    if pp > 0 and pv > 1.5 * pp:
        flags.append(f"Provision for credit losses up {pv / pp - 1:.0%}: the bank expects more bad loans")
    add(d.loc["Deposits", y] < 0.95 * d.loc["Deposits", p], f"Deposits fell {1 - d.loc['Deposits', y] / d.loc['Deposits', p]:.0%}")
    add(d.loc["Net Income", y] < 0, "Net loss")
    return flags


def dupont(d):
    avg = lambda s: (s + s.shift(1)) / 2
    nm = d.loc["Net Income"] / d.loc["Revenue"]
    at = d.loc["Revenue"] / avg(d.loc["Total Assets"])
    em = avg(d.loc["Total Assets"]) / avg(d.loc["Equity"])
    return pd.DataFrame({"Net margin": nm, "Asset turnover": at, "Equity multiplier": em, "ROE": nm * at * em}).T


def narrative(name, res):
    y = res["ratios"].columns[-1]
    r = res["ratios"][y]
    pc = lambda x, n=1: "n/a" if x is None or pd.isna(x) else f"{x:.{n}%}"
    s1 = (f"{name} grew revenue at {pc(res['cagr']['Revenue'])} a year, with a {pc(r['ROE'])} return on equity "
          f"and a {pc(r['Efficiency ratio'], 0)} efficiency ratio in {y}.")
    s2 = (f"Equity is {pc(r['Equity/Assets'])} of assets" +
          (f" and loans are {pc(r['Loans/Deposits'], 0)} of deposits." if pd.notna(r["Loans/Deposits"]) else ".") +
          " Altman Z and Piotroski F are not used: they are built for non-financial companies.")
    s3 = (f"{len(res['flags'])} red flag(s) fired: " + "; ".join(res["flags"][:3]) + "."
          if res["flags"] else "No bank red-flag rule fired; read the credit-quality notes before calling it clean.")
    return " ".join([s1, s2, s3])


def analyse(df, name="Bank"):
    df = validate(df)
    yoy, cagr = E.trends(df)
    res = {"kind": "bank", "statements": df, "ratios": ratios(df), "yoy": yoy, "cagr": cagr,
           "altman_z": pd.Series(dtype=float), "piotroski": pd.Series(dtype=int),
           "flags": red_flags(df), "dupont": dupont(df)}
    res["narrative"] = narrative(name, res)
    return res
