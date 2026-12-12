"""Build data/sp500.json: S&P 500 members with GICS sector and sub-industry (source: Wikipedia's
'List of S&P 500 companies'). Run now and then: python tools/build_sp500.py. The website reads the JSON;
this script is not deployed."""
import io
import json
import os
import urllib.request

import pandas as pd

URL = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"
req = urllib.request.Request(URL, headers={"User-Agent": "Divit/1.0 (finance study tool)"})
html = urllib.request.urlopen(req, timeout=30).read().decode("utf-8")
t = pd.read_html(io.StringIO(html))[0]
rows = [{"t": str(r["Symbol"]).replace(".", "-"), "n": r["Security"], "s": r["GICS Sector"], "i": r["GICS Sub-Industry"]}
        for _, r in t.iterrows()]
out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "sp500.json")
with open(out, "w", encoding="utf-8") as f:
    json.dump(rows, f, separators=(",", ":"))
print(len(rows), "companies ->", out)
