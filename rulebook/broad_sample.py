"""Fire rates of the key rules on a RANDOM sample of all SEC-listed operating companies (not only the S&P 500),
so false-alarm rates are not flattered by large caps. Financials (SIC 6000-6799) and shells (SIC 6770) are excluded.
Writes rulebook/broad_sample.json.
Run:  SEC_USER_AGENT="Name email" .venv/Scripts/python.exe rulebook/broad_sample.py [n]
"""
import json
import os
import random
import sys
import time
import urllib.request
import warnings

warnings.filterwarnings("ignore")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "02_statement_engine"))
import calibrate  # noqa: E402
import sec_loader as sl  # noqa: E402
from test_failures import rules  # noqa: E402

N = int(sys.argv[1]) if len(sys.argv) > 1 else 400
UA = os.environ.get("SEC_USER_AGENT", "")


def get(url):
    return json.loads(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=30).read())


def main():
    tick = get("https://www.sec.gov/files/company_tickers.json")
    sp = {r["t"] for r in json.load(open(os.path.join(os.path.dirname(HERE), "data", "sp500.json"), encoding="utf-8"))}
    ciks = {}
    for v in tick.values():
        if v["ticker"] not in sp:
            ciks.setdefault(v["cik_str"], v["ticker"])
    pool = sorted(ciks.items())
    random.Random(20261220).shuffle(pool)
    rows, skipped, tried = [], {}, 0
    for cik, t in pool:
        if len(rows) >= N:
            break
        tried += 1
        try:
            sub = get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json")
            sic = int(sub.get("sic") or 0)
            if not sic or 6000 <= sic <= 6799:
                skipped["financial_or_no_sic"] = skipped.get("financial_or_no_sic", 0) + 1; continue
            if sub.get("category", "").startswith("Large accelerated") is None:
                pass
            facts = sl._get(sl.FACTS_URL.format(cik=cik), f"facts_{cik}.json")
            df = sl.clean(sl.from_facts(facts, cik=cik)) if facts else None
            if df is None or df.attrs.get("kind") == "bank":
                skipped["no_frame_or_bank"] = skipped.get("no_frame_or_bank", 0) + 1; continue
            ends = df.attrs.get("ends", {})
            if not ends or max(ends.values()) < "2024-06-30":
                skipped["stale"] = skipped.get("stale", 0) + 1; continue
            m = calibrate.compute(df)
            if not m:
                skipped["not_computable"] = skipped.get("not_computable", 0) + 1; continue
            r = rules(m)
            rev = df.loc["Revenue"].dropna() if "Revenue" in df.index else None
            rows.append({"t": t, "cik": cik, "sic": sic, "filer": sub.get("category", ""), "fy": m["fy"],
                         "revenue": float(rev.iloc[-1]) if rev is not None and len(rev) else None,
                         "altman_z2": m.get("altman_z2"), "piotroski_f": m.get("piotroski_f"),
                         "rules": [k for k, v in r.items() if v], "m": m,
                         "S13": sum(1 for k, v in r.items() if v and k.startswith(("S03 Altman distress", "D01", "D04"))) >= 2})
        except Exception as e:
            skipped[type(e).__name__] = skipped.get(type(e).__name__, 0) + 1
        time.sleep(0.12)
    n = len(rows)
    keys = list(rules({}).keys())
    rate = lambda f, rs: round(100 * sum(1 for x in rs if f(x)) / len(rs), 1) if rs else None
    by_size = {}
    for lab, lo, hi in [("revenue < $100M", -1e30, 1e8), ("$100M-$1B", 1e8, 1e9), ("> $1B", 1e9, 1e30)]:
        rs = [x for x in rows if x["revenue"] is not None and lo <= x["revenue"] < hi]
        by_size[lab] = {"n": len(rs), "S13_pct": rate(lambda x: x["S13"], rs)}
    out = {"n": n, "tried": tried, "skipped": skipped, "S13_pct": rate(lambda x: x["S13"], rows),
           "rule_pct": {k: rate(lambda x, k=k: k in x["rules"], rows) for k in keys}, "by_size": by_size, "rows": rows}
    json.dump(out, open(os.path.join(HERE, "broad_sample.json"), "w", encoding="utf-8"), indent=1)
    print(f"{n} companies (tried {tried}); skipped {skipped}")
    print(f"S13 distress pattern: {out['S13_pct']}%   by size: {by_size}")
    for k, v in out["rule_pct"].items():
        print(f"{v:6.1f}%  {k}")


if __name__ == "__main__":
    main()
