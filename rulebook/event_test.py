"""Event study of the chart events in events.json on current S&P 500 members, daily, 2005 to today.

For each event day the excess return is the stock's forward return minus the equal-weight average forward return
of all members that day (removes the market). Reports mean excess at 5/21/63 trading days, hit rate, a t-stat
over event dates (events on the same day are averaged first), and the two halves of the sample separately.
Caveat: current members only (survivorship bias - losers that left the index are missing).
Price cache: scratchpad (not part of the rule book). Writes rulebook/event_test.json.
Run:  .venv/Scripts/python.exe rulebook/event_test.py [cache_dir]
"""
import json
import os
import sys
import warnings

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "_cache")
H = (5, 21, 63)


def prices():
    os.makedirs(CACHE, exist_ok=True)
    f = os.path.join(CACHE, "sp500_daily.pkl")
    if os.path.exists(f):
        return pd.read_pickle(f)
    import yfinance as yf
    yf.set_tz_cache_location(os.path.join(CACHE, "yf_tz"))   # own cache: the default one can be corrupt
    sp = json.load(open(os.path.join(os.path.dirname(HERE), "data", "sp500.json"), encoding="utf-8"))
    tick = [r["t"].replace(".", "-") for r in sp]
    df = yf.download(tick, start="2004-01-01", auto_adjust=True, progress=False, threads=True, group_by="column")
    if df.empty or df["Close"].notna().sum().sum() < 100000:
        raise SystemExit("price download failed or too small - nothing cached")
    out = {"close": df["Close"], "high": df["High"], "low": df["Low"], "open": df["Open"], "volume": df["Volume"]}
    pd.to_pickle(out, f)
    return out


def rsi(c, n=14):
    d = c.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn)


def events(P):
    c, h, l, o, v = P["close"], P["high"], P["low"], P["open"], P["volume"]
    sma50, sma200 = c.rolling(50).mean(), c.rolling(200).mean()
    hi252 = c.shift(1).rolling(252).max()
    lo252 = c.shift(1).rolling(252).min()
    vmax252 = v.shift(1).rolling(252).max()
    vavg50 = v.shift(1).rolling(50).mean()
    r = rsi(c)
    mid, sd = c.rolling(20).mean(), c.rolling(20).std()
    bw = (4 * sd) / mid
    bw_low = bw.rolling(126).min()
    ret1 = c.pct_change()
    gap = o / c.shift(1) - 1
    first = lambda x: x & ~x.shift(1, fill_value=False)       # first day of a run only
    above200_20 = (c > sma200).rolling(20).min() == 1
    ev = {
        "H01 new 52-week closing high": first(c > hi252),
        "H02 new 52-week closing low": first(c < lo252),
        "M02 golden cross (50 over 200)": (sma50 > sma200) & (sma50.shift(1) <= sma200.shift(1)),
        "M03 death cross (50 under 200)": (sma50 < sma200) & (sma50.shift(1) >= sma200.shift(1)),
        "M01 200-day bounce (touch within 1%, close above, after 20 days above)":
            above200_20.shift(1, fill_value=False) & (l <= sma200 * 1.01) & (c > sma200),
        "V01 1-year volume record, up day": (v > vmax252) & (ret1 > 0),
        "V01b 1-year volume record, down day": (v > vmax252) & (ret1 < 0),
        "G01 gap up > 5% on > 2x volume": (gap > 0.05) & (v > 2 * vavg50),
        "G02 gap down > 5% on > 2x volume": (gap < -0.05) & (v > 2 * vavg50),
        "O01 RSI(14) crosses up through 30": (r > 30) & (r.shift(1) <= 30),
        "O01b RSI(14) crosses up through 70": (r > 70) & (r.shift(1) <= 70),
        "P03 Bollinger squeeze breakout up": (bw.shift(1) <= bw_low.shift(1) * 1.05) & (c > mid + 2 * sd),
        "P03b Bollinger squeeze breakdown": (bw.shift(1) <= bw_low.shift(1) * 1.05) & (c < mid - 2 * sd),
    }
    return ev


def study(mask, fwd_ex, dates):
    out = {}
    for k in H:
        x = fwd_ex[k].where(mask)
        per_day = x.mean(axis=1).dropna()
        allv = x.stack().dropna()
        if len(per_day) < 30:
            out[k] = None
            continue
        half = per_day.index[len(per_day) // 2]
        t = per_day.mean() / (per_day.std(ddof=1) / np.sqrt(len(per_day)))
        out[k] = {"mean_excess_pct": round(100 * allv.mean(), 2), "hit_rate_pct": round(100 * (allv > 0).mean(), 1),
                  "t_stat_by_date": round(float(t), 2), "n_events": int(len(allv)), "n_dates": int(len(per_day)),
                  "first_half_pct": round(100 * per_day[per_day.index < half].mean(), 2),
                  "second_half_pct": round(100 * per_day[per_day.index >= half].mean(), 2)}
    return out


def main():
    P = prices()
    c = P["close"]
    c = c.loc[:, c.notna().sum() > 300]
    P = {k: v[c.columns].loc[c.index] for k, v in P.items()}
    fwd = {k: c.shift(-k) / c - 1 for k in H}
    fwd_ex = {k: fwd[k].sub(fwd[k].mean(axis=1), axis=0) for k in H}
    ev = events(P)
    res = {}
    for name, m in ev.items():
        m = m.fillna(False)
        m.iloc[:260] = False                                  # warm-up for 252-day windows
        res[name] = study(m, fwd_ex, c.index)
    meta = {"universe": f"{c.shape[1]} current S&P 500 members (survivorship bias)", "from": str(c.index[0].date()),
            "to": str(c.index[-1].date()), "excess": "vs equal-weight average of all members, same day",
            "source": "Yahoo Finance via yfinance, adjusted prices"}
    json.dump({"meta": meta, "results": res}, open(os.path.join(HERE, "event_test.json"), "w", encoding="utf-8"), indent=1)
    print(meta)
    print(f"{'event':72s} {'n':>7s} | {'5d':>6s} {'21d':>6s} {'63d':>6s} | t21   hit21 | 21d 1st/2nd half")
    for name, r in res.items():
        if not r.get(21):
            print(name, "too few"); continue
        a = [r[k]["mean_excess_pct"] if r[k] else float("nan") for k in H]
        print(f"{name:72s} {r[21]['n_events']:7d} | {a[0]:6.2f} {a[1]:6.2f} {a[2]:6.2f} | {r[21]['t_stat_by_date']:5.1f} {r[21]['hit_rate_pct']:5.1f} | {r[21]['first_half_pct']:5.2f} / {r[21]['second_half_pct']:5.2f}")


if __name__ == "__main__":
    main()
