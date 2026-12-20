"""L06 short cash runway and L04 refinancing wall on the bankruptcy cases, the S&P 500 and the random SEC sample.
L06: FCF < 0 AND (cash + short-term investments) / -FCF < 1 year  (amber < 2 years)
L04: debt due within 12 months > cash AND FCF < that gap   (debt due = DebtCurrent / LongTermDebtCurrent tags)
Writes rulebook/liquidity_test.json.
"""
import json
import os
import sys
import warnings

warnings.filterwarnings("ignore")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ohlson_test as ot  # noqa: E402  (reuses its frame loading and case list)

DUE = ["LongTermDebtCurrent", "DebtCurrent", "LongTermDebtAndCapitalLeaseObligationsCurrent", "ShortTermBorrowings"]


def due_within_year(cik, end):
    facts = ot.sl._get(ot.sl.FACTS_URL.format(cik=cik), f"facts_{cik}.json")
    g = (facts or {}).get("facts", {}).get("us-gaap", {})
    for t in DUE:
        for pts in g.get(t, {}).get("units", {}).values():
            v = [p["val"] for p in pts if p.get("end") == end and "start" not in p]
            if v:
                return float(v[-1])
    return None


def evaluate(df, col, cik):
    g = lambda r: (float(df.loc[r, col]) if r in df.index and df.loc[r, col] == df.loc[r, col] else None)
    cash = (g("Cash") or 0.0) + float(df.attrs.get("investments", {}).get(col, 0) or 0)
    ocf, capex = g("Operating Cash Flow"), abs(g("Capex") or 0.0)
    if ocf is None:
        return None
    fcf = ocf - capex
    runway = cash / -fcf if fcf < 0 else None
    end = df.attrs.get("ends", {}).get(col)
    due = due_within_year(cik, end) if end else None
    return {"L06_red": runway is not None and runway < 1, "L06_amber": runway is not None and runway < 2,
            "L04_red": due is not None and due > cash and fcf < due - cash, "due_known": due is not None}


def main():
    from datetime import date, timedelta
    groups = {"bankrupt": [], "sp500": [], "broad": []}
    for name, cik, ch11 in ot.CASES:
        df = ot.frame(cik)
        if df is None:
            continue
        ends = df.attrs.get("ends", {})
        keep = [c for c in df.columns if c in ends and date.fromisoformat(ends[c]) + timedelta(days=75) < date.fromisoformat(ch11)]
        if keep:
            groups["bankrupt"].append((name, cik, df, keep[-1]))
    sp = json.load(open(os.path.join(os.path.dirname(HERE), "data", "sp500.json"), encoding="utf-8"))
    for r in sp:
        if r.get("s") in ("Financials", "Real Estate"):
            continue
        try:
            cik, _ = ot.sl.lookup_cik(r["t"])
            df = ot.frame(cik)
            if df is not None and df.attrs.get("kind") != "bank":
                groups["sp500"].append((r["t"], cik, df, list(df.columns)[-1]))
        except Exception:
            pass
    for r in json.load(open(os.path.join(HERE, "broad_sample.json"), encoding="utf-8"))["rows"]:
        df = ot.frame(r["cik"])
        if df is not None:
            groups["broad"].append((r["t"], r["cik"], df, list(df.columns)[-1]))
    res = {}
    for gname, items in groups.items():
        rs = [(n, evaluate(df, c, cik)) for n, cik, df, c in items]
        rs = [(n, x) for n, x in rs if x]
        pct = lambda k, xs: round(100 * sum(1 for _, x in xs if x[k]) / len(xs), 1) if xs else None
        known = [(n, x) for n, x in rs if x["due_known"]]
        res[gname] = {"n": len(rs), "L06_red_pct": pct("L06_red", rs), "L06_amber_pct": pct("L06_amber", rs),
                      "L04_red_pct_of_known": pct("L04_red", known), "due_tag_known_pct": round(100 * len(known) / len(rs), 1) if rs else None}
        if gname == "bankrupt":
            res[gname]["L06_hits"] = [n for n, x in rs if x["L06_red"]]
            res[gname]["L04_hits"] = [n for n, x in rs if x["L04_red"]]
    json.dump(res, open(os.path.join(HERE, "liquidity_test.json"), "w", encoding="utf-8"), indent=1)
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
