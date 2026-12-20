"""F04 going-concern rule via SEC EDGAR full-text search (efts.sec.gov, 10-K filings).
naive  = the 10-K contains "substantial doubt" and "going concern" anywhere (catches risk-factor boilerplate)
strict = the auditor / notes wording "raise(s) substantial doubt about its|the Company's|our ability to continue as a going concern"
Groups: bankrupt firms (10-Ks filed in the 15 months before Chapter 11), 150 S&P 500 and 200 random SEC filers
(10-Ks filed 2025-06-01 .. 2026-12-20). Writes rulebook/going_concern_test.json.
"""
import json
import os
import random
import sys
import time
import urllib.parse
import urllib.request
from datetime import date, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "02_statement_engine"))
import sec_loader as sl  # noqa: E402
from test_failures import CASES  # noqa: E402

UA = os.environ.get("SEC_USER_AGENT", "")
NAIVE = '"substantial doubt" "going concern"'
STRICT = ['"raise substantial doubt about its ability to continue as a going concern"',
          '"raises substantial doubt about its ability to continue as a going concern"',
          '"raise substantial doubt about the Company\'s ability to continue as a going concern"',
          '"raises substantial doubt about the Company\'s ability to continue as a going concern"',
          '"raise substantial doubt about our ability to continue as a going concern"',
          '"raises substantial doubt about our ability to continue as a going concern"']


def hits(q, cik, start, end):
    url = ("https://efts.sec.gov/LATEST/search-index?" +
           urllib.parse.urlencode({"q": q, "forms": "10-K", "ciks": f"{cik:010d}", "dateRange": "custom", "startdt": start, "enddt": end}))
    for _ in range(3):
        try:
            x = json.loads(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=30).read())
            time.sleep(0.15)
            return x["hits"]["total"]["value"]
        except Exception:
            time.sleep(1.5)
    return None


def check(cik, start, end):
    n = hits(NAIVE, cik, start, end)
    s = any((hits(q, cik, start, end) or 0) > 0 for q in STRICT)
    # did the company file a 10-K at all in the window?
    anyk = hits('"annual report"', cik, start, end)
    return {"naive": (n or 0) > 0, "strict": s, "has_10k": (anyk or 0) > 0}


def main():
    res = {"bankrupt": [], "sp500": [], "broad": []}
    for name, cik, ch11 in CASES:
        e = date.fromisoformat(ch11)
        res["bankrupt"].append({"name": name, **check(cik, str(e - timedelta(days=450)), str(e))})
    sp = [r for r in json.load(open(os.path.join(os.path.dirname(HERE), "data", "sp500.json"), encoding="utf-8"))
          if r.get("s") not in ("Financials", "Real Estate")]
    random.Random(1).shuffle(sp)
    for r in sp[:150]:
        try:
            cik, _ = sl.lookup_cik(r["t"])
            res["sp500"].append({"name": r["t"], **check(cik, "2025-06-01", "2026-12-20")})
        except Exception:
            pass
    rows = json.load(open(os.path.join(HERE, "broad_sample.json"), encoding="utf-8"))["rows"][:200]
    for r in rows:
        res["broad"].append({"name": r["t"], **check(r["cik"], "2025-06-01", "2026-12-20")})
    summ = {}
    for g, xs in res.items():
        xs = [x for x in xs if x["has_10k"]]
        summ[g] = {"n_with_10k": len(xs), "naive_pct": round(100 * sum(x["naive"] for x in xs) / len(xs), 1) if xs else None,
                   "strict_pct": round(100 * sum(x["strict"] for x in xs) / len(xs), 1) if xs else None}
    summ["bankrupt_strict_hits"] = [x["name"] for x in res["bankrupt"] if x["strict"]]
    json.dump({"summary": summ, "detail": res}, open(os.path.join(HERE, "going_concern_test.json"), "w", encoding="utf-8"), indent=1)
    print(json.dumps(summ, indent=1))


if __name__ == "__main__":
    main()
