"""How a stock moves: beta, alpha, correlation, volatility, Sharpe, drawdown vs the S&P 500 (SPY), and the
S&P 500 companies in its sector whose daily moves track it most closely ("moves most like").
Prices: Yahoo Finance, 2 years of daily closes. Sector lists: data/sp500.json (tools/build_sp500.py)."""
import json
import os

import numpy as np
import pandas as pd

from yf_setup import yf

ROOT = os.path.dirname(os.path.abspath(__file__))
TRADING_DAYS = 252
# Yahoo's sector names -> GICS names used in the S&P 500 list (for tickers outside the index)
YAHOO_TO_GICS = {"Technology": "Information Technology", "Financial Services": "Financials", "Healthcare": "Health Care",
                 "Consumer Cyclical": "Consumer Discretionary", "Consumer Defensive": "Consumer Staples",
                 "Basic Materials": "Materials", "Communication Services": "Communication Services",
                 "Industrials": "Industrials", "Energy": "Energy", "Utilities": "Utilities", "Real Estate": "Real Estate"}
# GICS sector -> its S&P 500 sector ETF (State Street Select Sector SPDRs)
SECTOR_ETF = {"Information Technology": "XLK", "Financials": "XLF", "Health Care": "XLV", "Consumer Discretionary": "XLY",
              "Consumer Staples": "XLP", "Energy": "XLE", "Industrials": "XLI", "Materials": "XLB", "Utilities": "XLU",
              "Real Estate": "XLRE", "Communication Services": "XLC"}
ETF_SECTOR = {v: k for k, v in SECTOR_ETF.items()}
# QQQ = the Nasdaq-100 tech giants, spread over three GICS sectors
STYLE_ETF = {"QQQ": ("Nasdaq-100 (tech giants)", ["Information Technology", "Communication Services", "Consumer Discretionary"])}
# the mega-cap tech platforms compete with each other across sectors (cloud, ads, devices, AI chips, streaming)
GIANTS = {"AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "AVGO", "TSLA", "NFLX"}


_COMP = None


def competitors(ticker):
    """Top-5 competitors from data/competitors.json (tools/build_competitors.py: every NASDAQ/NYSE stock >= $50M,
    ranked by business-description similarity + industry + size). None if the ticker is not in the file."""
    global _COMP
    if _COMP is None:
        p = os.path.join(ROOT, "data", "competitors.json")
        _COMP = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}
    peers = (_COMP.get("peers") or {}).get(ticker.strip().upper())
    if not peers:
        return None
    meta = _COMP["meta"]
    return {"competitors": [{"ticker": p, "name": meta[p][0], "exchange": meta[p][1], "cap": meta[p][2] * 1e6,
                             "industry": meta[p][4], "why": why, "similarity": s} for p, why, s in peers],
            "universe": len(meta), "built": _COMP.get("built"), "check": _COMP.get("check")}


def universe():
    with open(os.path.join(ROOT, "data", "sp500.json"), encoding="utf-8") as f:
        return json.load(f)


def _max_drawdown(p):
    p = p.dropna()
    return float((p / p.cummax() - 1).min()) if len(p) else None


def analyse(ticker, rf=0.043, top=5):
    t = ticker.strip().upper()
    U = universe()
    me = next((r for r in U if r["t"] == t), None)
    if me:
        sector, industry, name = me["s"], me["i"], me["n"]
    else:                                                     # not in the S&P 500: ask Yahoo for its sector
        info = yf().Ticker(t).info or {}
        sector = YAHOO_TO_GICS.get(info.get("sector", ""), info.get("sector", ""))
        industry, name = info.get("industry", ""), info.get("shortName", t)
    first = (name or "").split()[0].lower()                   # skip other share classes (GOOG for GOOGL, FOX/FOXA)
    etf = SECTOR_ETF.get(sector)
    etfs = list(SECTOR_ETF.values()) + list(STYLE_ETF)
    px0 = yf().download([t, "SPY"] + etfs, period="2y", interval="1d", auto_adjust=True, progress=False, threads=True)["Close"]
    if t not in px0 or px0[t].dropna().shape[0] < 120:
        raise ValueError(f"Not enough price history for {t}")
    R0 = px0.pct_change(fill_method=None).iloc[1:]
    # which sectors the price really moves with (a company can trade like more than its official label)
    exp = []
    for e in etfs:
        if e not in R0:
            continue
        okk = R0[t].notna() & R0[e].notna()
        a, b = R0[t][okk], R0[e][okk]
        exp.append({"etf": e, "name": ETF_SECTOR.get(e) or STYLE_ETF[e][0], "correlation": float(a.corr(b)),
                    "beta": float(a.cov(b) / b.var()), "official": e == etf})
    exp.sort(key=lambda x: -x["correlation"])
    search = [sector]                                         # official sector + the two it moves with most
    for x in exp[:3]:
        for sname in ([ETF_SECTOR[x["etf"]]] if x["etf"] in ETF_SECTOR else STYLE_ETF[x["etf"]][1]):
            if sname not in search and len(search) < 4:
                search.append(sname)
    peers = [r for r in U if (r["s"] in search or (t in GIANTS and r["t"] in GIANTS))
             and r["t"] != t and r["n"].split()[0].lower() != first]
    px = yf().download([r["t"] for r in peers], period="2y", interval="1d", auto_adjust=True, progress=False,
                       threads=True)["Close"] if peers else pd.DataFrame()
    R = pd.concat([R0, px.pct_change(fill_method=None).iloc[1:]], axis=1)
    r, m = R[t], R["SPY"]
    ok = r.notna() & m.notna()
    r2, m2 = r[ok], m[ok]
    beta = float(r2.cov(m2) / m2.var())
    ann = lambda s: float(s.mean() * TRADING_DAYS)
    ret_s, ret_m = ann(r2), ann(m2)
    vol = float(r2.std() * np.sqrt(TRADING_DAYS))
    corr = float(r2.corr(m2))
    p1 = px0[t].dropna()
    one_year = float(p1.iloc[-1] / p1.iloc[-TRADING_DAYS] - 1) if len(p1) > TRADING_DAYS else None
    stats = {
        "beta": beta,                                          # 1.2 = moves 1.2% when the S&P 500 moves 1%
        "alpha": (ret_s - rf) - beta * (ret_m - rf),          # Jensen's alpha: return beyond what beta explains, a year
        "correlation": corr,
        "r_squared": corr ** 2,                                # share of daily moves explained by the market
        "volatility": vol,
        "sharpe": (ret_s - rf) / vol if vol else None,
        "max_drawdown": _max_drawdown(p1),
        "return_1y": one_year,
        "market_return_1y": float(px0["SPY"].dropna().iloc[-1] / px0["SPY"].dropna().iloc[-TRADING_DAYS] - 1),
        "days": int(ok.sum()), "from": str(r2.index[0].date()), "to": str(r2.index[-1].date()), "rf": rf,
    }
    beta_of = lambda s: (lambda x: float(x.cov(m[x.index]) / m[x.index].var()) if len(x) > 120 else None)(s[m.notna() & s.notna()])
    pb = pd.Series({p["t"]: beta_of(R[p["t"]]) for p in peers if p["t"] in R and p["s"] == sector}).dropna()
    stats["sector"] = {"etf": etf, "etf_beta": beta_of(R[etf]) if etf and etf in R else None,
                       "median_beta": float(pb.median()) if len(pb) else None, "n": int(len(pb)),
                       "beta_vs_sector": None}
    if etf and etf in R:                                    # how the stock moves against its own sector
        e_ = R[etf]; okk = r.notna() & e_.notna()
        stats["sector"]["beta_vs_sector"] = float(r[okk].cov(e_[okk]) / e_[okk].var())
    corrs = R[[p["t"] for p in peers if p["t"] in R]].corrwith(r).dropna().sort_values(ascending=False)
    by_t = {p["t"]: p for p in peers}
    twins = []
    seen = set()
    for p, c in corrs.items():
        co = by_t[p]["n"].split()[0].lower()               # one share class per company (GOOGL / GOOG)
        if co in seen:
            continue
        seen.add(co)
        if len(twins) == top:
            break
        s = R[p][ok & R[p].notna()]
        mm = m[s.index]
        twins.append({"ticker": p, "name": by_t[p]["n"], "industry": by_t[p]["i"], "sector": by_t[p]["s"], "correlation": float(c),
                      "same_industry": by_t[p]["i"] == industry, "beta": float(s.cov(mm) / mm.var())})
    # competitors for valuation: same industry first, then same sector / the giants group, then price co-movement
    score = {p: c + (0.2 if by_t[p]["i"] == industry else 0) + (0.05 if by_t[p]["s"] == sector else 0)
             + (0.25 if t in GIANTS and p in GIANTS else 0) for p, c in corrs.items()}
    competitors, seen = [], set()
    for p in sorted(score, key=lambda k: -score[k]):
        co = by_t[p]["n"].split()[0].lower()
        if co in seen:
            continue
        seen.add(co)
        competitors.append({"ticker": p, "name": by_t[p]["n"], "industry": by_t[p]["i"], "correlation": float(corrs[p]),
                            "why": "same industry" if by_t[p]["i"] == industry else
                                   "tech giant" if t in GIANTS and p in GIANTS else
                                   "same sector" if by_t[p]["s"] == sector else "moves alike"})
        if len(competitors) == 5:
            break
    return {"ticker": t, "name": name, "competitors": competitors, "sector": sector, "industry": industry, "stats": stats,
            "twins": twins, "compared": int(corrs.shape[0]), "searched": search, "exposure": exp}
