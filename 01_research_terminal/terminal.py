"""Project 1: Equity Research Terminal.
Usage:  python terminal.py --offline            (fictional SynthCo, no network)
        python terminal.py KO PEP KDP MNST CELH   (target first, then 4-6 peers)
"""
import os
import sys
from datetime import date

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from valuation import (capm, wacc, dcf, sensitivity, comps_table,  # noqa: E402
                       implied_price_from_comps, key_ratios, reverse_dcf)

# ---------- Assumptions: every one has a source and a date ------------------
RF, ERP, G_TERM = 0.043, 0.050, 0.025   # update RF from FRED DGS10; ERP from Damodaran; both are assumptions
TAX, COST_DEBT = 0.21, 0.055
def assumptions():
    """Built on call so slider changes (T.RF = ...) show up in the tear sheet and Excel."""
    return {
    "Risk-free rate": (RF, "FRED DGS10 10-year Treasury - placeholder, update and date it"),
    "Equity risk premium": (ERP, "Damodaran implied ERP - placeholder, update and date it"),
    "Terminal growth": (G_TERM, "<= long-run nominal GDP; analyst assumption"),
    "Tax rate": (TAX, "US federal statutory rate"),
    "Pre-tax cost of debt": (COST_DEBT, "analyst assumption; check company's bond yields"),
    }
SCENARIO_PATHS = {                       # extension 1: bear / base / bull growth paths
    "Bear": (0.04, 0.035, 0.03, 0.025, 0.02),
    "Base": (0.08, 0.07, 0.06, 0.05, 0.04),
    "Bull": (0.12, 0.10, 0.08, 0.06, 0.05),
}
OUT = os.path.join(HERE, "outputs")


# ---------- 1. Data: live via yfinance, or synthetic for offline testing -----
def fetch_live(ticker):
    sys.path.insert(0, os.path.dirname(HERE))
    from yf_setup import yf as _yf
    t = _yf().Ticker(ticker)
    ohlc = t.history(period="5y", auto_adjust=True)
    if ohlc.empty:
        raise ValueError(f"No price history for {ticker!r} - check the ticker")
    hist = ohlc["Close"]
    info, cf, inc, bs = t.info, t.cashflow, t.income_stmt, t.balance_sheet

    def row(df, *names):
        for n in names:
            if n in df.index:
                s = df.loc[n].dropna()
                if len(s):
                    return float(s.iloc[0])
        return np.nan

    news = []
    for n in (t.news or [])[:5]:
        c = n.get("content", n) if isinstance(n, dict) else {}
        news.append(c.get("title", "") if isinstance(c, dict) else "")
    shares = info.get("sharesOutstanding") or row(bs, "Ordinary Shares Number", "Share Issued")
    return {"name": info.get("shortName", ticker), "ticker": ticker, "hist": hist, "ohlc": ohlc,
            "price": float(hist.iloc[-1]), "shares": float(shares),
            "beta": float(info.get("beta") or 1.0),
            "currency": info.get("currency", ""), "fin_currency": info.get("financialCurrency", ""),
            "debt": row(bs, "Total Debt"),
            "cash": row(bs, "Cash And Cash Equivalents", "Cash Cash Equivalents And Short Term Investments"),
            "revenue": row(inc, "Total Revenue", "Operating Revenue"), "ebitda": row(inc, "EBITDA", "Normalized EBITDA"),
            "net_income": row(inc, "Net Income"),
            "equity": row(bs, "Stockholders Equity", "Common Stock Equity"),
            "fcf0": row(cf, "Free Cash Flow"),
            "fcf_hist": (cf.loc["Free Cash Flow"].dropna().astype(float).tolist() if "Free Cash Flow" in cf.index else []),
            "news": [x for x in news if x],
            "source": f"yfinance, pulled {date.today().isoformat()}", "synthetic": False}


def live_peers(tickers):
    rows = {t: fetch_live(t) for t in tickers}
    return pd.DataFrame({t: {k: d[k] for k in ("price", "shares", "debt", "cash", "ebitda",
                                                  "net_income", "revenue")}
                         for t, d in rows.items()}).T.astype(float)


def _ohlc_from_close(close, seed=11):
    rng = np.random.default_rng(seed)
    o = close.shift(1).fillna(close.iloc[0])
    spread = close * np.abs(rng.normal(0, 0.008, len(close)))
    return pd.DataFrame({"Open": o, "High": np.maximum(o, close) + spread,
                         "Low": np.minimum(o, close) - spread, "Close": close})


def synthetic_company(seed=7):
    """OFFLINE TESTING ONLY. Invented numbers for a fictional company. Never present as real."""
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range(end="2026-12-04", periods=1260)
    hist = pd.Series(100 * np.exp(np.cumsum(rng.normal(0.0004, 0.014, len(idx)))), index=idx)
    return {"name": "SynthCo (fictional)", "ticker": "SYNTH", "hist": hist, "ohlc": _ohlc_from_close(hist),
            "price": float(hist.iloc[-1]), "shares": 500e6, "beta": 1.1, "currency": "USD",
            "fin_currency": "USD", "debt": 4e9, "cash": 3e9, "revenue": 20e9, "ebitda": 5e9,
            "net_income": 2.6e9, "equity": 14e9, "fcf0": 2.4e9,
            "news": ["(synthetic) no real headlines offline"],
            "source": "SYNTHETIC - invented data", "synthetic": True}


def synthetic_peers():
    return pd.DataFrame({"price": [80, 120, 60, 95], "shares": [400e6, 300e6, 700e6, 350e6],
                         "debt": [3e9, 2e9, 6e9, 1e9], "cash": [2e9, 1e9, 2e9, 2e9],
                         "ebitda": [4e9, 3.5e9, 7e9, 3e9],
                         "net_income": [2.1e9, 1.9e9, 3.0e9, 1.7e9],
                         "revenue": [16e9, 12e9, 30e9, 11e9]},
                        index=["PEER1", "PEER2", "PEER3", "PEER4"])


def check_inputs(c):
    """Fail loudly instead of valuing garbage."""
    need = ["price", "shares", "debt", "cash", "revenue", "ebitda", "net_income", "equity", "fcf0"]
    bad = [k for k in need if c.get(k) is None or not np.isfinite(c[k])]
    if bad:
        raise ValueError(f"{c.get('ticker')}: missing inputs {bad} - fill them from the annual report")
    if c["fcf0"] <= 0:
        raise ValueError(f"{c.get('ticker')}: free cash flow is {c['fcf0']:,.0f} (<= 0); a DCF is meaningless here")
    warn = []
    if c.get("currency") and c.get("fin_currency") and c["currency"] != c["fin_currency"]:
        warn.append(f"Price in {c['currency']} but financials in {c['fin_currency']}: convert before trusting ratios")
    return warn


# ---------- 2. Analysis ------------------------------------------------------
def analyse(c, peers, growth_path=SCENARIO_PATHS["Base"]):
    mc = c["price"] * c["shares"]
    ke = capm(RF, c["beta"], ERP)
    w = wacc(mc, c["debt"], ke, COST_DEBT, TAX)
    nd = c["debt"] - c["cash"]
    d = dcf(c["fcf0"], growth_path, w, G_TERM, nd, c["shares"])
    comps = comps_table(peers)
    implied = implied_price_from_comps(c, comps)
    ratios = key_ratios(c["price"], c["shares"], c["debt"], c["cash"], c["revenue"],
                        c["ebitda"], c["net_income"], c["equity"])
    sens = sensitivity(c["fcf0"], growth_path, nd, c["shares"],
                       [w - .01, w, w + .01], [G_TERM - .005, G_TERM, G_TERM + .005])
    scen = {k: dcf(c["fcf0"], p, w, G_TERM, nd, c["shares"])["value_per_share"]
            for k, p in SCENARIO_PATHS.items()}
    try:
        implied_g = reverse_dcf(c["price"], c["fcf0"], w, G_TERM, nd, c["shares"])
    except ValueError:
        implied_g = np.nan
    return {"wacc": w, "ke": ke, "dcf": d, "comps": comps, "implied": implied, "ratios": ratios,
            "sens": sens, "scenarios": scen, "implied_growth": implied_g, "growth_path": list(growth_path)}


# ---------- 3. Charts (dark terminal style) -----------------------------------
DARK = {"figure.facecolor": "#0b0d12", "axes.facecolor": "#11141b", "axes.edgecolor": "#2a2f3a",
        "axes.labelcolor": "#c9ced8", "xtick.color": "#8b93a3", "ytick.color": "#8b93a3",
        "text.color": "#e8ebf1", "grid.color": "#1d222c", "axes.grid": True, "legend.frameon": False,
        "font.family": "DejaVu Sans Mono"}


def _plt():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    return plt


def price_chart(c, path=None):
    plt = _plt()
    path = path or os.path.join(OUT, "price.png")
    h = c["hist"]
    with plt.rc_context(DARK):
        fig, ax = plt.subplots(figsize=(9, 4))
        ax.plot(h, lw=1, color="#e8ebf1", label="Price")
        ax.plot(h.rolling(50).mean(), color="#ff8a3d", lw=1.2, label="SMA 50")
        ax.plot(h.rolling(200).mean(), color="#4c8dff", lw=1.2, label="SMA 200")
        ax.set(title=f"{c['name']}: 5-year price", ylabel="Price")
        ax.legend()
        fig.tight_layout()
        fig.savefig(path, dpi=150)
        plt.close(fig)


def football_field(c, a, path=None):
    plt = _plt()
    path = path or os.path.join(OUT, "football_field.png")
    lo_hi = {"DCF (WACC ±1%, g ±0.5%)": (a["sens"].values.min(), a["sens"].values.max()),
             "DCF bear-bull": (min(a["scenarios"].values()), max(a["scenarios"].values())),
             "Peer multiples": (a["implied"].min(), a["implied"].max())}
    colors = ["#4c8dff", "#7a5cff", "#ff8a3d"]
    with plt.rc_context(DARK):
        fig, ax = plt.subplots(figsize=(8, 3))
        for i, (k, (lo, hi)) in enumerate(lo_hi.items()):
            ax.barh(i, hi - lo, left=lo, height=.5, color=colors[i])
            ax.text(lo, i + .32, f"{lo:.1f}", fontsize=8, ha="left")
            ax.text(hi, i + .32, f"{hi:.1f}", fontsize=8, ha="right")
        ax.axvline(c["price"], c="#ff4d4f", ls="--", label=f"Price {c['price']:.2f}")
        ax.set_yticks(range(len(lo_hi)))
        ax.set_yticklabels(lo_hi)
        ax.legend(loc="lower right")
        ax.set(title="Valuation range per share (football field)", xlabel="Value per share")
        fig.tight_layout()
        fig.savefig(path, dpi=150)
        plt.close(fig)


def tear_sheet(c, a, path=None):
    """path=None -> outputs/tear_sheet.md (command line); path=False -> return the text only (website)."""
    if path is None:
        path = os.path.join(OUT, "tear_sheet.md")
    d, r = a["dcf"], a["ratios"]
    up = d["value_per_share"] / c["price"] - 1
    sc = a["scenarios"]
    lines = [f"# {c['name']}: research summary", "",
             f"*Data: {c['source']}*", "",
             f"- Price {c['price']:.2f}; DCF value {d['value_per_share']:.2f} ({up:+.0%}); "
             f"WACC {a['wacc']:.2%}, terminal growth {G_TERM:.1%}.",
             f"- Terminal value is {d['tv_share_of_ev']:.0%} of enterprise value, so the answer rests on long-run assumptions.",
             f"- Bear / base / bull DCF: {sc['Bear']:.2f} / {sc['Base']:.2f} / {sc['Bull']:.2f}.",
             f"- Reverse DCF: today's price implies {a['implied_growth']:.1%} FCF growth a year for 5 years.",
             f"- Peer-multiple range: {a['implied'].min():.2f} to {a['implied'].max():.2f} per share.",
             f"- P/E {r['P/E']:.1f}, EV/EBITDA {r['EV/EBITDA']:.1f}, EBITDA margin {r['EBITDA margin']:.1%}, "
             f"ROE {r['ROE']:.1%}, net debt/EBITDA {r['Net debt/EBITDA']:.1f}.",
             "", "## Assumptions"] + \
            [f"- {k}: {v:.2%} ({src})" for k, (v, src) in assumptions().items()] + \
            ["", "## Headlines"] + [f"- {n}" for n in c["news"]] + \
            ["", "*Educational, not investment advice.*"]
    text = "\n".join(lines)
    if path:
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
    return text


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    offline = "--offline" in sys.argv or len(sys.argv) < 2
    if offline:
        c, peers = synthetic_company(), synthetic_peers()
    else:
        c = fetch_live(sys.argv[1].upper())
        peer_list = [t.upper() for t in sys.argv[2:]]
        if len(peer_list) < 2:
            sys.exit("Give the target and at least 2 peers, e.g. python terminal.py KO PEP KDP MNST")
        peers = live_peers(peer_list)
    for w in check_inputs(c):
        print("WARNING:", w)
    a = analyse(c, peers)
    price_chart(c)
    football_field(c, a)
    print(tear_sheet(c, a))
    print("\nValue per share by WACC (rows) and terminal growth (columns):")
    print(a["sens"].round(1))
    from excel_report import valuation_workbook
    p = valuation_workbook(c, peers, a, os.path.join(OUT, f"{c['ticker']}_valuation.xlsx"))
    print("\nExcel model:", p)
