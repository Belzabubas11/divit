"""Collect the sentences in which every listed company talks about its competitors (and its suppliers),
from its latest annual report filed with the SEC (10-K, or 20-F / 40-F for foreign companies).

Why: big companies rarely name rivals (Broadcom's and Alphabet's 10-Ks name none), but the companies that
compete with them do: Nvidia's 10-K names Broadcom, Microsoft's names Google. build_competitors.py turns these
sentences into a "who names whom" graph, read in both directions.
Output: .cache/filing_sents.json  {ticker: {"form", "date", "url", "compete": [...], "supply": [...]}}
Run: SEC_USER_AGENT="name email" python tools/build_mentions.py      (~30 min first time; resumable)"""
import html
import json
import os
import re
import sys
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, ".cache", "filing_sents.json")
UA = os.environ.get("SEC_USER_AGENT", "")
FORMS = ("10-K", "20-F", "40-F", "10-K405")
_lock, _last = threading.Lock(), [0.0]


def _get(url, limit=25_000_000):
    with _lock:                                     # SEC fair-access rule: at most 10 requests a second
        wait = _last[0] + 0.13 - time.time()
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.time()
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "identity"})
    with urllib.request.urlopen(req, timeout=90) as r:
        return r.read(limit)


COMP = re.compile(r"\bcompet(e|es|ing|itor|itors|ition|itive)\b", re.I)
SUPP = re.compile(r"\b(supplier|suppliers|foundr(y|ies)|contract manufactur\w*|vendor|vendors|sourced? from|"
                  r"customers? (such as|include|including))\b", re.I)


def sentences(raw):
    t = raw.decode("utf-8", "ignore")
    t = re.sub(r"(?is)<ix:header>.*?</ix:header>|<script.*?</script>|<style.*?</style>", " ", t)
    t = re.sub(r"(?i)<(br|/p|/div|/li|/tr|/h\d)[^>]*>", ". ", t)
    t = html.unescape(re.sub(r"<[^>]+>", " ", t))
    t = re.sub(r"\s+", " ", t)
    # windows around every "compet..." word, merged: bullet lists ("Our competitors include: • ... such as AMD,
    # Broadcom ...") can run 2,000+ characters after the word
    spans = []
    for m in COMP.finditer(t):
        a, b = max(0, m.start() - 400), m.end() + 2500
        if spans and a <= spans[-1][1]:
            spans[-1][1] = b
        else:
            spans.append([a, b])
    comp = [t[a:b] for a, b in spans]
    supp = [t[max(0, m.start() - 300):m.end() + 400] for m in SUPP.finditer(t)]
    return comp[:300], supp[:300]


def one(t, cik):
    sub = json.loads(_get(f"https://data.sec.gov/submissions/CIK{int(cik):010d}.json"))
    r = sub["filings"]["recent"]
    for k, f in enumerate(r["form"]):
        if f in FORMS:
            acc = r["accessionNumber"][k].replace("-", "")
            url = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc}/{r['primaryDocument'][k]}"
            comp, supp = sentences(_get(url))
            return {"form": f, "date": r["filingDate"][k], "url": url, "compete": comp, "supply": supp}
    return {"form": None}


def main():
    if "@" not in UA:
        sys.exit("Set SEC_USER_AGENT (a name and contact email).")
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import build_competitors as B
    U = {u["t"]: u["cik"] for u in B.listing()}
    have = json.load(open(os.path.join(ROOT, "data", "competitors.json"), encoding="utf-8"))["meta"]
    todo_all = [t for t in have if t in U]
    cache = json.load(open(OUT, encoding="utf-8")) if os.path.exists(OUT) else {}
    todo = [t for t in todo_all if t not in cache]
    print(f"{len(todo_all)} companies, {len(todo)} to fetch")

    def job(t):
        for k in range(3):
            try:
                return t, one(t, U[t])
            except Exception as e:
                err = repr(e)
                time.sleep(3 + 5 * k)
        return t, {"form": None, "error": err}

    done = 0
    with ThreadPoolExecutor(6) as ex:
        for t, v in ex.map(job, todo):
            cache[t] = v
            done += 1
            if done % 200 == 0:
                print(f"  {done}/{len(todo)}", flush=True)
                json.dump(cache, open(OUT, "w", encoding="utf-8"))
    json.dump(cache, open(OUT, "w", encoding="utf-8"))
    print("wrote", OUT, sum(1 for v in cache.values() if v.get("form")), "with an annual report")


if __name__ == "__main__":
    main()
