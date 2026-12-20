"""Ohlson O-score (1980, model 1) on the bankruptcy cases, the S&P 500 and the random SEC sample.
SIZE = log(total assets / GNP price-level index, 1968 = 100). Ohlson (1980, p. 118) says total assets are 'as reported in
dollars'; three readings are tested: $ millions (common in later papers), $ thousands, and plain dollars. Each is reported at
P > 0.5 and at P > 0.038, the cutoff that Ohlson gives as minimising errors.
Index today ~ US GDP deflator now / 1968 x 100 (FRED GDPDEF: 1968 ~ 19.0, 2025 ~ 127, 2017 = 100) ~ 670;
for each company the index of its fiscal year is interpolated linearly - good enough for a log term.
Writes rulebook/ohlson_test.json.
"""
import json
import math
import os
import sys
import warnings
from datetime import date, timedelta

warnings.filterwarnings("ignore")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "02_statement_engine"))
import sec_loader as sl  # noqa: E402
from test_failures import CASES  # noqa: E402

sl.N_YEARS = 25
DEFL = {1968: 19.0, 2010: 96.1, 2015: 98.3, 2020: 105.4, 2022: 118.0, 2024: 124.0, 2026: 130.0}   # GDPDEF annual, approx


def index(year):
    ys = sorted(DEFL)
    year = min(max(year, ys[0]), ys[-1])
    for a, b in zip(ys, ys[1:]):
        if a <= year <= b:
            v = DEFL[a] + (DEFL[b] - DEFL[a]) * (year - a) / (b - a)
            return v / DEFL[1968] * 100
    return DEFL[ys[-1]] / DEFL[1968] * 100


def oscore(df, col, unit):
    cols = list(df.columns)
    i = cols.index(col)
    if i < 2:
        return None
    g = lambda r, c=col: (float(df.loc[r, c]) if r in df.index and df.loc[r, c] == df.loc[r, c] else None)
    ta, tl, ca, cl, ni = g("Total Assets"), g("Total Liabilities"), g("Current Assets"), g("Current Liabilities"), g("Net Income")
    ni1, ni2 = g("Net Income", cols[i - 1]), g("Net Income", cols[i - 2])
    dep = g("Depreciation") or 0.0
    if None in (ta, ca, cl, ni, ni1) or not ta or not cl:
        return None
    if tl is None and g("Equity") is not None:
        tl = ta - g("Equity")
    if tl is None or tl <= 0:
        return None
    year = int(col[2:6])
    size = math.log((ta / unit) / index(year - 1))   # Ohlson p. 118: index of the year before the balance-sheet date
    chin = (ni - ni1) / (abs(ni) + abs(ni1)) if (abs(ni) + abs(ni1)) else 0.0
    intwo = 1.0 if (ni < 0 and ni1 < 0) else 0.0
    o = (-1.32 - 0.407 * size + 6.03 * tl / ta - 1.43 * (ca - cl) / ta + 0.0757 * cl / ca - 1.72 * (1.0 if tl > ta else 0.0)
         - 2.37 * ni / ta - 1.83 * (ni + dep) / tl + 0.285 * intwo - 0.521 * chin)
    return 1 / (1 + math.exp(-o))


def frame(cik):
    facts = sl._get(sl.FACTS_URL.format(cik=cik), f"facts_{cik}.json")
    if not facts:
        return None
    try:
        return sl.clean(sl.from_facts(facts, cik=cik))
    except Exception:
        return None


def main():
    res = {"millions": {}, "thousands": {}, "dollars": {}}
    groups = {"bankrupt": [], "sp500": [], "broad": []}
    for name, cik, ch11 in CASES:
        df = frame(cik)
        if df is None:
            continue
        ends = df.attrs.get("ends", {})
        keep = [c for c in df.columns if c in ends and date.fromisoformat(ends[c]) + timedelta(days=75) < date.fromisoformat(ch11)]
        if len(keep) >= 3:
            groups["bankrupt"].append((name, df, keep[-1]))
    sp = json.load(open(os.path.join(os.path.dirname(HERE), "data", "sp500.json"), encoding="utf-8"))
    for r in sp:
        if r.get("s") in ("Financials", "Real Estate"):
            continue
        try:
            cik, _ = sl.lookup_cik(r["t"])
            df = frame(cik)
            if df is not None and df.attrs.get("kind") != "bank" and len(df.columns) >= 3:
                groups["sp500"].append((r["t"], df, list(df.columns)[-1]))
        except Exception:
            pass
    for r in json.load(open(os.path.join(HERE, "broad_sample.json"), encoding="utf-8"))["rows"]:
        df = frame(r["cik"])
        if df is not None and len(df.columns) >= 3:
            groups["broad"].append((r["t"], df, list(df.columns)[-1]))
    for unit_name, unit in (("millions", 1e6), ("thousands", 1e3), ("dollars", 1.0)):
        for gname, items in groups.items():
            ps = [(n, oscore(df, c, unit)) for n, df, c in items]
            ps = [(n, p) for n, p in ps if p is not None]
            res[unit_name][gname] = {"n": len(ps), "p_gt_0.5_pct": round(100 * sum(p > 0.5 for _, p in ps) / len(ps), 1) if ps else None,
                                     "p_gt_0.8_pct": round(100 * sum(p > 0.8 for _, p in ps) / len(ps), 1) if ps else None,
                                     "p_gt_0.038_pct": round(100 * sum(p > 0.038 for _, p in ps) / len(ps), 1) if ps else None,
                                     "median_p": round(sorted(p for _, p in ps)[len(ps) // 2], 3) if ps else None}
            if gname == "bankrupt":
                res[unit_name]["bankrupt_misses_at_0.5"] = [n for n, p in ps if p <= 0.5]
    json.dump(res, open(os.path.join(HERE, "ohlson_test.json"), "w", encoding="utf-8"), indent=1)
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
