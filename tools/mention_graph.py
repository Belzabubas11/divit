"""Who names whom as a competitor in their annual report (10-K / 20-F / 40-F).

Turns the sentences collected by build_mentions.py into, for every company:
  out[t] = {ticker: count}   companies t's own filing names in a competition context
  sup[t] = {ticker: count}   companies t names only as a supplier / foundry / customer (never as a rival)
The reverse direction (who names t) is read from out[] by build_competitors.py.

Name -> ticker aliases are built from the company names, with data-driven filters instead of hand lists:
  * the cleaned full name ("Advanced Micro Devices", "Marvell Technology", "Broadcom")
  * its first word when distinctive: capitalised, >= 4 letters, used by one company only and rare as an
    ordinary word in business descriptions ("Nvidia", "Marvell"; not "American", "First", "Digital")
  * its initials for names of 3+ words when the acronym is rare in filings ("AMD", "IBM", "TSMC")
  * two brand names that differ from the company name: Google (Alphabet), Facebook (Meta)."""
import re
from collections import Counter, defaultdict

SUFFIX = re.compile(r"\b(incorporated|inc|corporation|corp|company|co|limited|ltd|plc|holdings?|group|n\.?v|s\.?a|"
                    r"ag|se|lp|llc|l\.?p|the|class [a-z]|common stock|ordinary shares|ads|adr|depositary)\b\.?", re.I)
BRANDS = {"GOOGL": ["Google"], "META": ["Facebook"]}
TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9&'\-\.]*")


def clean(name):
    n = re.sub(r"\(.*?\)", " ", name or "")
    n = SUFFIX.sub(" ", n)
    n = re.sub(r"[,\.]", " ", n)
    return " ".join(w for w in n.split() if w not in ("&", "-"))


def aliases(names, descriptions, doc_freq):
    """names: {ticker: company name}; descriptions: lowercase business texts (to tell ordinary words);
    doc_freq: Counter of uppercase tokens across filings (to drop common acronyms)."""
    word_df = Counter()
    for d in descriptions:
        word_df.update(set(re.findall(r"[a-z]+", d)))
    nd = max(len(descriptions), 1)
    first = Counter(clean(n).split()[0].lower() for n in names.values() if clean(n))
    out = defaultdict(set)                 # alias string -> tickers
    for t, n in names.items():
        c = clean(n)
        if not c:
            continue
        w = c.split()
        if len(c) >= 4:
            out[c].add(t)
            out[c.upper()].add(t)
        f = w[0]
        # first word alone ("Marvell", "Nvidia") only if it is a name, not an ordinary or place word ("British",
        # "American"): it must appear in at most 5 business descriptions in the whole market
        if len(f) >= 4 and f[0].isupper() and first[f.lower()] == 1 and word_df[f.lower()] <= 5:
            out[f].add(t)
            out[f[0] + f[1:].lower()].add(t)          # NVIDIA -> Nvidia (never upper-cased: ASIC, SOC are words)
        for src in (w, [x for x in re.sub(r"\(.*?\)", " ", n).replace(",", " ").replace(".", " ").split()
                        if x[:1].isalpha() and x.lower() not in ("the", "of", "and", "class")]):
            if len(src) >= 3:
                ac = "".join(x[0] for x in src).upper()
                for a_ in {ac, "".join(x[0] for x in w).upper() + "C"}:        # TSMC: ...Manufacturing Company
                    if 3 <= len(a_) <= 5 and doc_freq[a_] < 40:
                        out[a_].add(t)
    for t, bs in BRANDS.items():
        if t in names:
            for b in bs:
                out[b].add(t)
    for a in list(out):                    # multi-word names in any case: "SK hynix", "Advanced Micro Devices"
        if " " in a:
            out[a.lower()] |= out[a]
    return {a: next(iter(ts)) for a, ts in out.items() if len(ts) == 1}   # ambiguous aliases are dropped


def find(text, amap, maxlen=5):
    toks = TOKEN.findall(text)
    hits = Counter()
    for i, tk in enumerate(toks):
        if not tk[:1].isupper():
            continue
        for n in range(maxlen, 0, -1):
            if i + n > len(toks):
                continue
            s = " ".join(x.rstrip(".,;:'") for x in toks[i:i + n])
            hit = amap.get(s) or (amap.get(s.lower()) if n > 1 else None)
            if hit:
                hits[hit] += 1
                break
    return hits


def build(sents, names, descriptions):
    doc_freq = Counter()
    for v in sents.values():
        doc_freq.update(set(re.findall(r"\b[A-Z]{3,6}\b", " ".join(v.get("compete", [])))))
    amap = aliases(names, descriptions, doc_freq)
    out, sup = {}, {}
    for t, v in sents.items():
        if not v.get("form"):
            continue
        c = find(" ".join(v.get("compete", [])), amap)
        s = find(" ".join(v.get("supply", [])), amap)
        c.pop(t, None)
        s.pop(t, None)
        out[t] = dict(c)
        sup[t] = dict(s)                      # supplier / customer mentions, counted separately
    return out, sup, amap
