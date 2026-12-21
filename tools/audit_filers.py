"""Audit every SEC filer: load its statements the way the site does (SEC part only) and run the accounting checks
(02_statement_engine/checks.py). Failures are grouped by cause (check + line), so one code fix clears a whole group
instead of one ticker at a time.

  python tools/audit_filers.py --limit 300            # random sample (seeded), live SEC API, ~1 s per company
  python tools/audit_filers.py --tickers AAPL,O,COST  # named companies
  python tools/audit_filers.py --bulk companyfacts.zip # every filer from the SEC's nightly bulk file (GitHub Actions)

Needs SEC_USER_AGENT ("Name email"). Writes audit/latest.json (per company) and audit/REPORT.md (grouped).
Not covered: cells the site fills from Yahoo (the audit is SEC-only), price-based metrics.
"""
import argparse
import json
import os
import random
import shutil
import sys
import tempfile
import time
import zipfile
from collections import Counter, defaultdict
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "02_statement_engine"))
import sec_loader as S  # noqa: E402
import checks as C      # noqa: E402

OUT = os.path.join(ROOT, "audit")
MIN_GAP = 0.13          # seconds between SEC requests: under the SEC's 10 per second


def throttle():
    real = S.urllib.request.urlopen
    last = [0.0]

    def urlopen(*a, **k):
        wait = MIN_GAP - (time.time() - last[0])
        if wait > 0:
            time.sleep(wait)
        last[0] = time.time()
        return real(*a, **k)
    S.urllib.request.urlopen = urlopen


def universe():
    data = S._get(S.TICKERS_URL, "company_tickers.json")
    seen, out = set(), []
    for v in data.values():                 # one row per share class: keep the first ticker of each company
        if v["cik_str"] in seen:
            continue
        seen.add(v["cik_str"])
        out.append((v["ticker"], int(v["cik_str"])))
    return out


def foreign(df):
    return df is not None and any(f["form"].startswith(("20-F", "40-F", "6-K")) for f in df.attrs.get("filings", []))


def audit_one(ticker, load):
    """load(quarterly) -> raw DataFrame or None. Returns a result dict."""
    try:
        a = load(False)
        q = load(True)
    except S.SecUnavailable as e:
        return {"ticker": ticker, "outcome": "sec_error", "detail": str(e)[:160]}
    except Exception as e:                  # a crash is a finding too: grouped by exception type + place
        tb = e.__traceback__
        while tb.tb_next:
            tb = tb.tb_next
        where = f"{os.path.basename(tb.tb_frame.f_code.co_filename)}:{tb.tb_lineno}"
        return {"ticker": ticker, "outcome": "crash", "detail": f"{type(e).__name__} at {where}: {str(e)[:120]}"}
    if a is None:
        return {"ticker": ticker, "outcome": "no_statements"}
    if foreign(a):
        return {"ticker": ticker, "outcome": "foreign_yahoo"}
    a = S.clean(a)
    q = S.clean(q) if q is not None and q.shape[1] >= 4 else None
    req = [r for r in a.index if r not in a.attrs.get("optional", [])]
    holes = int(a.loc[req].isna().sum().sum())
    n = [0]
    res = C.run(a, q, n)
    return {"ticker": ticker, "outcome": "checked", "kind": a.attrs.get("kind", "company"), "tests": n[0],
            "annual": a.shape[1], "quarterly": 0 if q is None else q.shape[1], "holes": holes,
            "results": [{k: r[k] for k in ("id", "status", "table", "period", "rows", "detail")} for r in res]}


def group_key(r):
    return f"{r['id']} · {', '.join(r['rows'])}" if r["id"] in ("PART", "SIGN", "QSUM") else r["id"]


def report(rows, started, mode):
    out = Counter(r["outcome"] for r in rows)
    checked = [r for r in rows if r["outcome"] == "checked"]
    tests = sum(r["tests"] for r in checked)
    groups = defaultdict(lambda: {"companies": set(), "cells": 0, "examples": []})
    for r in checked:
        for x in r["results"]:
            g = groups[(x["status"], group_key(x))]
            g["companies"].add(r["ticker"])
            g["cells"] += 1
            if len(g["examples"]) < 6 and r["ticker"] not in [e[0] for e in g["examples"]]:
                g["examples"].append((r["ticker"], x["period"], x["detail"]))
    clean = [r for r in checked if not any(x["status"] == "fail" for x in r["results"])]
    fails = sum(1 for r in checked for x in r["results"] if x["status"] == "fail")
    crashes = Counter(r["detail"].split(":")[0] + ":" + r["detail"].split(":")[1] for r in rows if r["outcome"] == "crash")
    L = [f"# Data audit — {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC", "",
         f"Mode: {mode}. Companies: {len(rows)}. Run time: {time.time() - started:,.0f} s.", "",
         "| Outcome | Companies |", "|---|---|"]
    names = {"checked": "Checked (SEC statements)", "foreign_yahoo": "Foreign filer (site uses Yahoo, not audited)",
             "no_statements": "No usable statements in SEC data (funds, shells, new listings)",
             "sec_error": "SEC did not answer", "crash": "Loader crashed (bug)"}
    for k, v in out.most_common():
        L.append(f"| {names.get(k, k)} | {v} |")
    if checked:
        L += ["", f"Of {len(checked)} checked: **{len(clean)} pass every check** ({len(clean) / len(checked):.1%}); "
                  f"{tests:,} individual tests, {fails:,} failed ({fails / max(tests, 1):.2%}). "
                  f"Failed values are not shown on the site (fail-closed).", ""]
    L += ["## Failures by cause (fix the cause, not the ticker)", "",
          "| Status | Cause | Companies | Cells | Examples |", "|---|---|---|---|---|"]
    for (st, key), g in sorted(groups.items(), key=lambda kv: (kv[0][0] != "fail", -len(kv[1]["companies"]))):
        ex = "<br>".join(f"{t} {p}: {d}" for t, p, d in g["examples"][:3])
        L.append(f"| {st} | {key} | {len(g['companies'])} | {g['cells']} | {ex} |")
    if crashes:
        L += ["", "## Crashes", "", "| Where | Companies |", "|---|---|"]
        L += [f"| {k} | {v} |" for k, v in crashes.most_common()]
    L += ["", "Check definitions:", ""] + [f"- **{k}** ({v[1]}): {v[0]}" for k, v in C.CHECKS.items()]
    L += ["", "Not covered: values the site fills from Yahoo, foreign (20-F/40-F) filers, prices and market data."]
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="random sample size (0 = all)")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--tickers", default="")
    ap.add_argument("--bulk", default="", help="path to the SEC's companyfacts.zip")
    ap.add_argument("--out", default=OUT)
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    throttle()
    uni = universe()
    if args.tickers:
        want = [t.strip().upper().replace(".", "-") for t in args.tickers.split(",") if t.strip()]
        by = {t: c for t, c in uni}
        uni = [(t, by.get(t)) for t in want]
    elif args.limit:
        random.Random(args.seed).shuffle(uni)
        uni = uni[:args.limit]
    started = time.time()
    rows = []
    zf = zipfile.ZipFile(args.bulk) if args.bulk else None
    # the live API's files go to a scratch cache that is emptied per company (6,000 x a few MB would fill the disk)
    S.CACHE_DIR = tempfile.mkdtemp(prefix="divit_audit_")
    try:
        for i, (t, cik) in enumerate(uni, 1):
            if cik is None:
                rows.append({"ticker": t, "outcome": "no_statements"})
                continue
            if zf:
                try:
                    facts = json.loads(zf.read(f"CIK{cik:010d}.json"))
                except KeyError:
                    facts = None
                load = lambda q, f=facts: S.from_facts(f, cik, q) if f else None
            else:
                load = lambda q, t=t: S.from_sec(t, q)
            r = audit_one(t, load)
            rows.append(r)
            if not zf:
                for f in os.listdir(S.CACHE_DIR):
                    if f.startswith(("facts_", "sub_", "submissions")) or f.endswith(".xml"):
                        try:
                            os.remove(os.path.join(S.CACHE_DIR, f))
                        except OSError:
                            pass
            if i % 25 == 0 or i == len(uni):
                bad = sum(1 for x in rows if x["outcome"] == "checked" and any(y["status"] == "fail" for y in x["results"]))
                print(f"{i}/{len(uni)}  {time.time() - started:,.0f}s  with failures: {bad}", flush=True)
    finally:
        shutil.rmtree(S.CACHE_DIR, ignore_errors=True)
    os.makedirs(args.out, exist_ok=True)
    mode = "SEC bulk companyfacts.zip" if zf else ("named tickers" if args.tickers else
                                                   f"random sample of {len(uni)} (seed {args.seed})" if args.limit else "all filers, live API")
    with open(os.path.join(args.out, "latest.json"), "w", encoding="utf-8") as f:
        json.dump({"mode": mode, "rows": rows}, f, indent=0)
    md = report(rows, started, mode)
    with open(os.path.join(args.out, "REPORT.md"), "w", encoding="utf-8") as f:
        f.write(md)
    print(md)


if __name__ == "__main__":
    main()
