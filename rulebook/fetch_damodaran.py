"""Snapshot Damodaran's US industry tables (NYU Stern, updated every January) into rulebook/damodaran_us.json.
These are the 'industry' threshold layer of rules.json (test = 'peer') until Divit has its own peer data.
Pages: https://pages.stern.nyu.edu/~adamodar/New_Home_Page/datafile/<name>.html
Run: .venv/Scripts/python.exe rulebook/fetch_damodaran.py
"""
import html
import json
import os
import re
import time
import urllib.request

BASE = "https://pages.stern.nyu.edu/~adamodar/New_Home_Page/datafile/{}.html"
PAGES = {"margin": "margins", "wacc": "cost of capital", "vebitda": "EV multiples", "pedata": "P/E",
         "dbtfund": "debt ratios", "roe": "ROE", "pbvdata": "P/BV", "psdata": "P/S", "fundgrEB": "fundamental growth (ROC, reinvestment)"}
HERE = os.path.dirname(os.path.abspath(__file__))
UA = {"User-Agent": "Mozilla/5.0 (Divit research; rule-book benchmark snapshot)"}


def cell(s):
    s = html.unescape(re.sub(r"<[^>]+>", " ", s)).replace("\xa0", " ")
    return re.sub(r"\s+", " ", s).strip()


def value(s):
    t = s.replace(",", "").replace("$", "").strip()
    try:
        return round(float(t[:-1]) / 100, 6) if t.endswith("%") else float(t)
    except ValueError:
        return s if s else None


def parse(page):
    raw = urllib.request.urlopen(urllib.request.Request(BASE.format(page), headers=UA), timeout=30).read()
    text = raw.decode("windows-1252", errors="replace")
    rows = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", text, flags=re.S | re.I):
        cells = [cell(c) for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, flags=re.S | re.I)]
        if any(cells):
            rows.append(cells)
    head_i = next(i for i, r in enumerate(rows) if r and r[0].lower().startswith("industry"))
    head = rows[head_i]
    data = {}
    for r in rows[head_i + 1:]:
        if len(r) != len(head) or not r[0]:
            continue
        data[r[0]] = {h: value(v) for h, v in zip(head[1:], r[1:])}
    m = re.search(r"(?:Date updated|Last Updated in|Updated in|Date of Analysis[^:]*:)\s*[:]?\s*([A-Za-z]+[ ,]+\d{4}|\d{1,2}/\d{1,2}/\d{2,4})", cell(text))
    return {"url": BASE.format(page), "updated": m.group(1) if m else None, "columns": head[1:], "industries": data}


def main():
    out = {"source": "Aswath Damodaran, NYU Stern, US industry datasets", "fetched": time.strftime("%Y-%m-%d"), "tables": {}}
    for page, label in PAGES.items():
        try:
            t = parse(page)
            t["label"] = label
            out["tables"][page] = t
            print(f"{page:10s} {len(t['industries']):3d} industries, {len(t['columns'])} columns, updated {t['updated']}")
        except Exception as e:
            print(f"{page:10s} FAILED {type(e).__name__}: {e}")
        time.sleep(1)
    json.dump(out, open(os.path.join(HERE, "damodaran_us.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()
