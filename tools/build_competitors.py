"""Build data/competitors.json: the 5 closest competitors of every NASDAQ / NYSE stock worth >= $50M.

Method (text-based peers, after Hoberg & Phillips): compare what each company says it does in its business
description (TF-IDF cosine), add a bonus for the same industry / sector and for a similar size.
Price movement is NOT used: stocks can move together without competing (Apple and Tesla).
Sources: SEC company_tickers_exchange.json (every SEC-registered company and its exchange; needs SEC_USER_AGENT),
Yahoo Finance (business description, sector, industry, market value).
Run: python tools/build_competitors.py   (first run ~5 min; descriptions are cached in .cache/profiles.json)
Check: python tools/build_competitors.py --eval   (hit rate on known rival pairs)"""
import json
import math
import os
import re
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from yf_setup import yf  # noqa: E402

CACHE = os.path.join(ROOT, ".cache", "profiles.json")
MIN_CAP = 50e6
W_SAME_INDUSTRY, W_SAME_SECTOR, W_SIZE = 0.20, 0.03, 0.18   # tuned on the known-rival check
MAX_SIZE_RATIO = 30          # peers more than 30x bigger or smaller drop to the back: a $4T and a $200M company
                             # are not comparable for valuation, even in the same industry


def _name_key(n):
    """'Fox Corporation - Class A' and 'Fox Corp Class B' -> 'fox': one entry per company."""
    n = re.sub(r"\b(class|series)\s+[a-z0-9]\b|\b(inc|corp|corporation|co|company|ltd|plc|holdings?|group|the|"
               r"sa|nv|ag|se|lp|llc|limited)\b|[^a-z0-9 ]", " ", (n or "").lower())
    return " ".join(n.split())
BAD = re.compile(r"\b(warrants?|units?|rights?|preferred|notes due|debentures|subordinated|"
                 r"depositary shares, each representing)\b", re.I)
STOP = set("""a an the and or of in on at to for from by with as is are was were be been its it their this that these those
which who also such other others including include includes well through into company companies inc corporation corp
co ltd llc plc group holdings holding segment segments operates operate operating offers offer offered provides provide
provided providing products product services service solutions solution customers customer business businesses
headquartered founded incorporated based worldwide globally global international united states us america north south
europe asia countries country markets market name formerly changed known january february march april may june july
august september october november december under various range wide variety primarily principally serves serve
addition additionally along related distribution distributes sells sell sold brand brands subsidiaries subsidiary
limited sa nv ag se""".split())


def listing():
    """Every NASDAQ / NYSE ticker registered with the SEC (US companies and foreign ADRs)."""
    ua = os.environ.get("SEC_USER_AGENT", "")
    if "@" not in ua:
        sys.exit("Set SEC_USER_AGENT (a name and contact email), as for the website.")
    req = urllib.request.Request("https://www.sec.gov/files/company_tickers_exchange.json", headers={"User-Agent": ua})
    d = json.load(urllib.request.urlopen(req, timeout=60))
    f = d["fields"]
    rows, seen = [], set()
    for r in d["data"]:
        r = dict(zip(f, r))
        s = (r["ticker"] or "").strip().upper()
        if r["exchange"] not in ("Nasdaq", "NYSE") or not s or set(s) & set("^/ ") or BAD.search(r["name"] or "") \
                or re.search(r"[-.](P[A-Z]?|WS?|UN?|RT?)$", s):     # preferreds (WFC-PC), warrants, units, rights
            continue
        if s in seen:
            continue
        seen.add(s)
        rows.append({"t": s.replace(".", "-"), "x": r["exchange"].upper(), "name": r["name"], "cik": r["cik"]})
    return rows


def profiles(tickers):
    cache = json.load(open(CACHE, encoding="utf-8")) if os.path.exists(CACHE) else {}
    todo = [t for t in tickers if t not in cache]

    def one(t):
        for k in range(3):
            try:
                i = yf().Ticker(t).info or {}
                return t, {"d": i.get("longBusinessSummary") or "", "s": i.get("sector") or "",
                           "i": i.get("industry") or "", "n": i.get("shortName") or i.get("longName") or "",
                           "cap": i.get("marketCap"), "q": i.get("quoteType") or ""}
            except Exception:
                time.sleep(2 + k * 3)
        return t, None

    with ThreadPoolExecutor(4) as ex:            # gentle: Yahoo rate-limits bursts
        for k, (t, p) in enumerate(ex.map(one, todo), 1):
            if p is not None:
                cache[t] = p
            if k % 500 == 0:
                print(f"  descriptions {k}/{len(todo)}")
                json.dump(cache, open(CACHE, "w", encoding="utf-8"))
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    json.dump(cache, open(CACHE, "w", encoding="utf-8"))
    return cache


def _toks(s):
    w = [x for x in re.findall(r"[a-z][a-z\-]+", s.lower()) if x not in STOP and len(x) > 2]
    return w + [a + "_" + b for a, b in zip(w, w[1:])]


def similarity(texts):
    docs = [_toks(t) for t in texts]
    df = {}
    for d in docs:
        for w in set(d):
            df[w] = df.get(w, 0) + 1
    n = len(docs)
    keep = {w: i for i, w in enumerate(w for w, c in df.items() if 2 <= c <= n * 0.1)}
    X = np.zeros((n, len(keep)), np.float32)
    for i, d in enumerate(docs):
        for w in d:
            j = keep.get(w)
            if j is not None:
                X[i, j] += 1
    X = np.log1p(X) * np.log(n / (1 + (X > 0).sum(0))).astype(np.float32)
    X /= np.linalg.norm(X, axis=1, keepdims=True) + 1e-9
    return X


W_NAMED_OUT, W_NAMED_IN, W_SUPPLIER = 0.35, 0.35, 0.40
SENTS = os.path.join(ROOT, ".cache", "filing_sents.json")


def named_graph(T, P):
    """From the annual reports (build_mentions.py): who names whom as a competitor, and who is only a supplier."""
    if not os.path.exists(SENTS):
        return {}, {}
    import mention_graph as G
    sents = json.load(open(SENTS, encoding="utf-8"))
    names = {t: P[t]["n"] for t in T if P[t]["n"]}
    out, sup, _ = G.build({t: v for t, v in sents.items() if t in names}, names, [P[t]["d"] for t in T])
    return out, sup


def rank_all(U, P, top=5):
    T = [u["t"] for u in U]
    idx = {t: k for k, t in enumerate(T)}
    named_out, supplier = named_graph(T, P)
    named_in = {}
    for a_, d in named_out.items():
        for b_ in d:
            named_in.setdefault(b_, set()).add(a_)
    sec = np.array([P[t]["s"] for t in T])
    ind = np.array([P[t]["i"] for t in T])
    logc = np.log(np.array([u["cap"] for u in U]))
    X = similarity([P[t]["d"] for t in T])
    has = np.array([bool(P[t]["d"]) for t in T])
    keys = [_name_key(P[t]["n"]) or t for t in T]
    out = {}
    for a in range(0, len(T), 500):                    # in blocks: the full matrix would be 4,000 x 4,000
        S = X[a:a + 500] @ X.T
        for r, i in enumerate(range(a, min(a + 500, len(T)))):
            cos = S[r].copy()
            much_smaller = logc - logc[i] < -math.log(10)          # Spotify next to Alphabet: half the label bonus
            # Yahoo's industry labels are coarse (Grab, SAP and Intuit are all "Software - Application"; Joby is
            # "Airports"): the label counts in full only when the business descriptions overlap too
            rel = np.clip(cos / 0.08, 0.0, 1.0)
            sc = cos + W_SAME_INDUSTRY * (ind == ind[i]) * (ind[i] != "") * np.where(much_smaller, 0.5, 1.0) * np.maximum(rel, 0.3) \
                + W_SAME_SECTOR * (sec == sec[i])
            # size: the biggest players in the same business first (market share), smaller ones lose points;
            # being bigger only helps a similar business (Berkshire: not Apple and Microsoft by size alone)
            sz = np.clip((logc - logc[i]) / math.log(100), -1, 0.5)
            sc += W_SIZE * np.where(sz > 0, sz * rel, sz)
            # a description that matches nothing (Berkshire: insurance + railway + utilities + retail): the text
            # carries no signal, so rank by industry, then sector, then the closest size
            others = cos[(np.arange(len(T)) != i) & (cos < 0.97)]
            sc[~has] -= 1                                  # no description: only by label and size, ranked last
            sc[logc - logc[i] < -math.log(20)] -= 0.10                 # 20x smaller: a niche rival, not a main one
            sc[logc - logc[i] < -math.log(MAX_SIZE_RATIO)] -= 0.5      # 30x smaller: not a real rival in size
            sc[logc - logc[i] > math.log(MAX_SIZE_RATIO * 10)] -= 0.3  # 300x bigger: different league
            # a name in a filing counts only for a company in the same line of business: the same industry,
            # the same sector with some overlap in what they do, or a clearly similar business description
            # (CAVA's 10-K mentions Meta for advertising; that does not make Meta a restaurant rival)
            fit = (ind == ind[i]) & (ind[i] != "") | (sec == sec[i]) & (cos >= 0.05) | (cos >= 0.12)
            sup_i = supplier.get(T[i], {})
            out_i = named_out.get(T[i], {})
            for b_, n in out_i.items():                     # its own annual report names them as competitors
                j = idx.get(b_)
                # named twice or more as a rival also counts with a little overlap (Grab names ShopeeFood and
                # ShopeePay: Sea is "Consumer Cyclical", Grab "Technology")
                # (not a giant 10x+ bigger: Uber's report names Apple, the app-store owner, not a rival)
                if j is not None and (fit[j] or n >= 2 and cos[j] >= 0.03 and logc[j] - logc[i] < math.log(10)) and n > sup_i.get(b_, 0):   # TSMC: named more as foundry than rival
                    # named twice or more counts fully; bigger rivals first (market share), floor at half
                    sc[j] += W_NAMED_OUT * min(1.0, 0.5 + 0.25 * n) * (1.0 if n >= 3 else float(np.clip(1 + (logc[j] - logc[i]) / math.log(10) / 2, 0.5, 1)))
            for b_ in named_in.get(T[i], ()):               # their annual report names this company
                j = idx.get(b_)
                # one-way and much smaller: Spotify names Google (YouTube Music), but music is a sliver of
                # Google's revenue - that says who Spotify fights, not who Google's main rivals are
                if j is not None and fit[j] and not (b_ not in out_i and logc[j] - logc[i] < -math.log(20)):
                    # weighted by how often and by their size: Spotify naming Google once matters less than
                    # Meta naming Google four times
                    n = named_out.get(b_, {}).get(T[i], 1)
                    sc[j] += W_NAMED_IN * min(1.0, 0.5 + 0.25 * n) * float(np.clip(1 + (logc[j] - logc[i]) / math.log(10) / 2, 0.25, 1))
            for b_, n in sup_i.items():                     # mostly a supplier / foundry / customer: not a rival
                j = idx.get(b_)
                if j is not None and n >= out_i.get(b_, 0):
                    sc[j] -= W_SUPPLIER
            sc[i] = -9
            if T[i] in os.environ.get("DBG", "").split(","):
                for j in np.argsort(-sc)[:14]:
                    print(T[i], T[j], round(float(sc[j]), 3), "cos", round(float(cos[j]), 3), ind[j], sec[j], round(math.exp(logc[j] - logc[i]), 3))
            sc[cos > 0.97] = -9                            # identical description = another share class (GOOG/GOOGL)
            picks, seen = [], {keys[i]}
            for j in np.argsort(-sc)[:top * 4]:
                if keys[j] in seen:                        # one share class per company (FOX / FOXA)
                    continue
                seen.add(keys[j])
                ok_out = fit[j] or named_out.get(T[i], {}).get(T[j], 0) >= 2 and cos[j] >= 0.03 and logc[j] - logc[i] < math.log(10)
                why = ("named as a competitor in both annual reports" if T[j] in named_out.get(T[i], {}) and T[i] in named_out.get(T[j], {}) and ok_out
                       else f"named as a competitor in {T[i]}'s annual report" if T[j] in named_out.get(T[i], {}) and ok_out
                       else f"names {T[i]} as a competitor in its annual report" if T[j] in named_in.get(T[i], ()) and fit[j] and logc[j] - logc[i] >= -math.log(20)
                       else "same industry" if ind[j] == ind[i] and ind[i] else "similar business")
                picks.append([T[j], why, round(float(cos[j]), 2)])
                if len(picks) == top:
                    break
            out[T[i]] = picks
    return out


# Holding companies the data cannot place: Berkshire's description spans insurance, a railway, utilities and
# retail, matches nothing (best text match 0.09) and its 10-K names almost no rivals. Its biggest business
# (GEICO, General Re, Berkshire Hathaway Reinsurance) competes with the largest US insurers.
MANUAL = {"BRK-B": ["PGR", "CB", "ALL", "TRV", "AIG"], "BRK-A": ["PGR", "CB", "ALL", "TRV", "AIG"]}
MANUAL_WHY = "largest insurance rivals (set by hand: a conglomerate the data cannot place)"


GT = {  # widely cited rival pairs: a hit if the pick is in the set
 "KO": {"PEP", "KDP", "MNST", "CELH"}, "PEP": {"KO", "KDP", "MDLZ", "MNST"}, "HD": {"LOW", "FND"}, "LOW": {"HD", "FND"},
 "V": {"MA", "AXP", "PYPL"}, "MA": {"V", "AXP", "PYPL"}, "UBER": {"LYFT", "DASH", "GRAB"}, "LYFT": {"UBER"},
 "XOM": {"CVX", "COP", "SHEL", "BP", "TTE"}, "CVX": {"XOM", "COP", "SHEL", "BP", "TTE"},
 "PFE": {"MRK", "JNJ", "BMY", "ABBV", "LLY", "AZN", "GSK", "NVS", "SNY"}, "MRK": {"PFE", "BMY", "ABBV", "LLY", "JNJ", "AZN", "GSK", "NVS"},
 "CAT": {"DE", "CMI", "PCAR", "CNH", "AGCO", "TEX"}, "DE": {"CAT", "AGCO", "CNH"},
 "AAPL": {"MSFT", "GOOGL", "GOOG", "DELL", "HPQ", "SONY"}, "MSFT": {"GOOGL", "GOOG", "AMZN", "ORCL", "CRM", "AAPL", "ADBE", "IBM", "SAP"},
 "GOOGL": {"META", "MSFT", "AMZN", "BIDU", "SNAP", "PINS", "TTD"}, "META": {"GOOGL", "GOOG", "SNAP", "PINS", "RDDT"},
 "AMZN": {"WMT", "MSFT", "GOOGL", "COST", "EBAY", "BABA", "SHOP", "JD", "PDD", "MELI"},
 "NFLX": {"DIS", "WBD", "PARA", "CMCSA", "ROKU", "FOXA", "SPOT"}, "DIS": {"NFLX", "CMCSA", "WBD", "PARA", "FOXA"},
 "COST": {"WMT", "TGT", "BJ", "AMZN", "DG"}, "WMT": {"COST", "TGT", "AMZN", "KR", "DG", "BJ"}, "TGT": {"WMT", "COST", "DG", "DLTR", "BJ"},
 "NVDA": {"AMD", "INTC", "AVGO", "QCOM", "MRVL"}, "AMD": {"NVDA", "INTC", "QCOM", "ARM"}, "INTC": {"AMD", "NVDA", "TXN", "QCOM", "TSM"},
 "TSLA": {"GM", "F", "RIVN", "LCID", "TM", "STLA", "NIO", "LI", "XPEV"}, "GM": {"F", "TSLA", "STLA", "TM", "HMC"}, "F": {"GM", "TSLA", "STLA", "TM", "HMC"},
 "JPM": {"BAC", "C", "WFC", "GS", "MS"}, "BAC": {"JPM", "C", "WFC"}, "GS": {"MS", "JPM", "SCHW"},
 "UNH": {"ELV", "CI", "HUM", "CVS", "CNC", "MOH", "OSCR"}, "MCD": {"YUM", "CMG", "SBUX", "QSR", "DPZ", "DRI", "WEN", "JACK"},
 "SBUX": {"MCD", "CMG", "YUM", "DPZ", "DUTCH", "BROS"}, "CMG": {"MCD", "YUM", "SBUX", "DRI", "CAVA", "SHAK", "WING"},
 "NKE": {"DECK", "LULU", "TPR", "RL", "UAA", "VFC", "ONON", "SKX", "CROX", "ADDYY"}, "ORCL": {"MSFT", "SAP", "CRM", "IBM", "WDAY", "NOW"},
 "CRM": {"MSFT", "ORCL", "NOW", "ADBE", "WDAY", "HUBS", "SAP"}, "ADBE": {"CRM", "MSFT", "ADSK", "INTU", "FIGM"},
 "UPS": {"FDX", "ZTO"}, "FDX": {"UPS", "ZTO"}, "BA": {"LMT", "GE", "RTX", "TXT", "EADSY"}, "LMT": {"NOC", "GD", "RTX", "BA", "LHX"},
 "T": {"VZ", "TMUS", "CMCSA", "CHTR"}, "VZ": {"T", "TMUS", "CMCSA", "CHTR"}, "PG": {"CL", "KMB", "CHD", "CLX", "UL", "KVUE"},
 "CL": {"PG", "CHD", "CLX", "KMB", "KVUE", "UL"}, "BKNG": {"EXPE", "ABNB", "TRIP"}, "EXPE": {"BKNG", "ABNB", "TRIP"},
 "MAR": {"HLT", "H", "WH", "IHG", "CHH"}, "HLT": {"MAR", "H", "WH", "IHG", "CHH"}, "DAL": {"UAL", "LUV", "AAL", "ALK", "JBLU"},
 "UAL": {"DAL", "LUV", "AAL", "ALK", "JBLU"}, "ADP": {"PAYX", "PAYC", "WDAY", "PCTY", "DAY"},
 "LLY": {"NVO", "MRK", "PFE", "ABBV", "BMY", "AMGN", "AZN"}, "SPGI": {"MCO", "MSCI", "ICE", "FDS"}, "MCO": {"SPGI", "MSCI", "FDS"},
 "ICE": {"CME", "NDAQ", "CBOE"}, "CME": {"ICE", "NDAQ", "CBOE"}, "LIN": {"APD", "AI"}, "APD": {"LIN"}, "SHW": {"PPG", "RPM", "AXTA"},
 "PPG": {"SHW", "RPM", "AXTA"}, "WM": {"RSG", "WCN", "CWST"}, "RSG": {"WM", "WCN", "CWST"}, "MO": {"PM", "BTI"}, "PM": {"MO", "BTI"},
 "HSY": {"MDLZ", "GIS", "THS"}, "AVGO": {"NVDA", "QCOM", "MRVL", "TXN", "AMD"}, "QCOM": {"AVGO", "AAPL", "MRVL", "NVDA", "AMD", "INTC", "ARM", "MTK"},
 "TXN": {"ADI", "MCHP", "NXPI", "ON", "INTC", "STM"}, "ADI": {"TXN", "MCHP", "NXPI", "ON", "STM"}, "AMAT": {"LRCX", "KLAC", "ASML", "TER"},
 "LRCX": {"AMAT", "KLAC", "ASML"}, "KLAC": {"AMAT", "LRCX", "ASML", "ONTO"}, "PYPL": {"V", "MA", "XYZ", "AFRM", "FI", "AXP", "TOST"},
 "SNAP": {"META", "PINS", "RDDT", "GOOGL"}, "PINS": {"META", "SNAP", "RDDT"}, "RIVN": {"TSLA", "LCID", "F", "GM"}, "LCID": {"TSLA", "RIVN"},
 "ROKU": {"NFLX", "DIS", "WBD", "FUBO"}, "CELH": {"MNST", "KO", "PEP", "KDP"}, "CAVA": {"CMG", "SG", "SHAK", "WING"},
 "ONON": {"NKE", "DECK", "LULU", "SKX", "BIRK"}, "HUBS": {"CRM", "ZI", "BRZE"}, "ETSY": {"EBAY", "AMZN", "W"}, "EBAY": {"AMZN", "ETSY", "W"},
 "DASH": {"UBER", "CART", "GRAB"}, "ABNB": {"BKNG", "EXPE"}, "ZM": {"MSFT", "RNG", "TEAM", "CSCO", "FIVN"}, "SHOP": {"AMZN", "BIGC", "WIX", "SQSP"},
}


def evaluate(out, gt=GT):
    gt = {k: v for k, v in gt.items() if k in out}
    h1 = sum(out[t][0][0] in ok for t, ok in gt.items())
    h5 = sum(any(p[0] in ok for p in out[t]) for t, ok in gt.items())
    return len(gt), h1 / len(gt), h5 / len(gt)


def main():
    U = listing()
    print(len(U), "NASDAQ + NYSE tickers registered with the SEC")
    P = profiles([u["t"] for u in U])
    U = [dict(u, cap=float(P[u["t"]]["cap"])) for u in U
         if u["t"] in P and P[u["t"]]["q"] == "EQUITY" and (P[u["t"]]["cap"] or 0) >= MIN_CAP]
    print(len(U), "operating stocks worth >= $50M")
    out = rank_all(U, P)
    for t, ps in MANUAL.items():
        if t in out:
            out[t] = [[p_, MANUAL_WHY, 0.0] for p_ in ps if p_ in P]
    n, h1, h5 = evaluate(out)
    print(f"check on {n} known rivals: #1 pick correct {h1:.0%}, a known rival in the top 5 {h5:.0%}")
    if "--eval" in sys.argv:
        for t in sys.argv[2:]:
            print(t, out.get(t))
        return
    meta = {u["t"]: [P[u["t"]]["n"] or u["name"], u["x"], round(u["cap"] / 1e6), P[u["t"]]["s"], P[u["t"]]["i"]]
            for u in U}
    with open(os.path.join(ROOT, "data", "competitors.json"), "w", encoding="utf-8") as f:
        json.dump({"built": time.strftime("%Y-%m-%d"), "method": "competitors named in SEC annual reports (both directions) + business-description similarity + industry + size",
                   "check": {"pairs": n, "top1": round(h1, 2), "top5": round(h5, 2)},
                   "meta": meta, "peers": out}, f, ensure_ascii=False, separators=(",", ":"))
    print("wrote data/competitors.json")


if __name__ == "__main__":
    main()
