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
    peers = [r for r in U if r["s"] == sector and r["t"] != t and r["n"].split()[0].lower() != first]
    tick = [t, "SPY"] + [r["t"] for r in peers]
    px = yf().download(tick, period="2y", interval="1d", auto_adjust=True, progress=False, threads=True)["Close"]
    if t not in px or px[t].dropna().shape[0] < 120:
        raise ValueError(f"Not enough price history for {t}")
    R = px.pct_change(fill_method=None).iloc[1:]
    r, m = R[t], R["SPY"]
    ok = r.notna() & m.notna()
    r2, m2 = r[ok], m[ok]
    beta = float(r2.cov(m2) / m2.var())
    ann = lambda s: float(s.mean() * TRADING_DAYS)
    ret_s, ret_m = ann(r2), ann(m2)
    vol = float(r2.std() * np.sqrt(TRADING_DAYS))
    corr = float(r2.corr(m2))
    p1 = px[t].dropna()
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
        "market_return_1y": float(px["SPY"].dropna().iloc[-1] / px["SPY"].dropna().iloc[-TRADING_DAYS] - 1),
        "days": int(ok.sum()), "from": str(r2.index[0].date()), "to": str(r2.index[-1].date()), "rf": rf,
    }
    corrs = R[[p["t"] for p in peers if p["t"] in R]].corrwith(r).dropna().sort_values(ascending=False)
    by_t = {p["t"]: p for p in peers}
    twins = []
    for p, c in corrs.head(top).items():
        s = R[p][ok & R[p].notna()]
        mm = m[s.index]
        twins.append({"ticker": p, "name": by_t[p]["n"], "industry": by_t[p]["i"], "correlation": float(c),
                      "same_industry": by_t[p]["i"] == industry, "beta": float(s.cov(mm) / mm.var())})
    return {"ticker": t, "name": name, "sector": sector, "industry": industry, "stats": stats,
            "twins": twins, "compared": int(corrs.shape[0])}
