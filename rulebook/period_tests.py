"""Period robustness of the distress rules on S&P 500 non-financials.
stability: latest fiscal year, and 1 and 2 years back  -> stability_test.json
quarterly: latest quarter x 4 (the site's Quarterly view) vs latest fiscal year -> quarterly_test.json
Run from the project root:  python rulebook/period_tests.py   (needs SEC_USER_AGENT)
"""
import json
import os
import sys
import warnings

warnings.filterwarnings("ignore")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "02_statement_engine"))
import sec_loader as sl  # noqa: E402
import calibrate  # noqa: E402

FLOW = ["Revenue", "COGS", "Operating Income", "Interest Expense", "Net Income", "Depreciation", "Operating Cash Flow", "Capex"]


def lines(m, sector):
    """S03 red, D01 red, D04 red with production logic (utilities skip Altman, 6x debt/EBITDA line)."""
    g = m.get
    util = sector == "Utilities"
    stress = ((g("interest_coverage") is not None and g("interest_coverage") < 1.5) or
              (g("fcf_margin") is not None and g("fcf_margin") < 0) or
              (g("debt_to_ebitda") is not None and g("debt_to_ebitda") > 5) or
              (g("ebitda_margin") is not None and g("ebitda_margin") <= 0))
    z = g("altman_z2")
    s03 = z is not None and z < 1.1 and stress and not util
    d01 = ((g("debt_to_ebitda") is not None and g("debt_to_ebitda") > (6 if util else 5)) or
           (g("ebitda_margin") is not None and g("ebitda_margin") <= 0 and (g("debt_to_assets") or 0) > 0.10))
    d04 = g("interest_coverage") is not None and g("interest_coverage") < 1.5
    return s03, d01, d04


def companies():
    sp = [r for r in json.load(open(os.path.join(ROOT, "data", "sp500.json"), encoding="utf-8"))
          if r.get("s") not in ("Financials", "Real Estate")]
    for r in sp:
        try:
            cik, _ = sl.lookup_cik(r["t"])
            f = sl._get(sl.FACTS_URL.format(cik=cik), f"facts_{cik}.json")
            if f and not sl.is_bank(f):
                yield r, cik, f
        except Exception:
            continue


def stability():
    rows = {0: [], 1: [], 2: []}
    for r, cik, f in companies():
        try:
            df = sl.clean(sl.from_facts(f, cik=cik))
        except Exception:
            continue
        if df is None:
            continue
        for back in rows:
            if len(df.columns) < 3 + back:
                continue
            sub = df[list(df.columns)[:len(df.columns) - back]] if back else df
            sub.attrs = df.attrs
            m = calibrate.compute(sub)
            if m:
                rows[back].append((r, m))
    res = {}
    for back, rs in rows.items():
        n = len(rs)
        L = [lines(m, r["s"]) for r, m in rs]
        pf = [m["piotroski_f"] for r, m in rs if m.get("piotroski_f") is not None]
        res[back] = {"n": n, "S03": round(100 * sum(l[0] for l in L) / n, 1), "D01": round(100 * sum(l[1] for l in L) / n, 1),
                     "D04": round(100 * sum(l[2] for l in L) / n, 1), "S13 2of3": round(100 * sum(sum(l) >= 2 for l in L) / n, 1),
                     "S13 3of3": round(100 * sum(sum(l) == 3 for l in L) / n, 1),
                     "F>=8": round(100 * sum(x >= 8 for x in pf) / len(pf), 1), "F<=4": round(100 * sum(x <= 4 for x in pf) / len(pf), 1),
                     "Montier>=5": round(100 * sum((m.get("montier_c") or 0) >= 5 for r, m in rs) / n, 1)}
    json.dump(res, open(os.path.join(HERE, "stability_test.json"), "w", encoding="utf-8"), indent=1)
    return res


def quarterly():
    A, Q, flip = [], [], []
    for r, cik, f in companies():
        try:
            a = sl.clean(sl.from_facts(f, cik=cik))
            q = sl.clean(sl.from_facts(f, cik=cik, quarterly=True))
            if a is None or q is None or len(q.columns) < 5:
                continue
            c = list(q.columns)
            # compute() wants 3 periods; only the current one matters for these three rules
            q2 = q[[c[-5], c[-5], c[-1]]].copy()
            q2.columns = ["P2", "P1", "P0"]
            for k in FLOW:
                if k in q2.index:
                    q2.loc[k] = q2.loc[k] * 4
            q2.attrs = {}
            ma, mq = calibrate.compute(a), calibrate.compute(q2)
            if not ma or not mq:
                continue
        except Exception:
            continue
        la, lq = lines(ma, r["s"]), lines(mq, r["s"])
        A.append(la)
        Q.append(lq)
        if (sum(la) >= 2) != (sum(lq) >= 2):
            flip.append((r["t"], sum(la), sum(lq)))
    n = len(A)

    def rates(L):
        return {"S03": round(100 * sum(l[0] for l in L) / n, 1), "D01": round(100 * sum(l[1] for l in L) / n, 1),
                "D04": round(100 * sum(l[2] for l in L) / n, 1), "S13_2of3": round(100 * sum(sum(l) >= 2 for l in L) / n, 1)}
    out = {"n": n, "annual": rates(A), "quarter_x4": rates(Q), "s13_disagree": flip}
    json.dump(out, open(os.path.join(HERE, "quarterly_test.json"), "w", encoding="utf-8"), indent=1)
    return out


if __name__ == "__main__":
    print(json.dumps(stability()))
    print(json.dumps(quarterly()))
