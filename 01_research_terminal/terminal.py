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
                       implied_price_from_comps, key_ratios, reverse_dcf,
                       excess_return, reverse_roe, bank_comps_table, bank_implied)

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
    try:                                   # balance sheet: the latest quarter is months fresher than the annual one
        qbs = t.quarterly_balance_sheet
        if not qbs.empty and (bs.empty or qbs.columns.max() > bs.columns.max()):
            bs = qbs
    except Exception:
        pass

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
    mcap = info.get("marketCap")       # ADRs (TSM, BABA...): one ADR can be several shares; trust Yahoo's market cap
    if mcap and shares and abs(float(hist.iloc[-1]) * shares / mcap - 1) > 0.2:
        shares = mcap / float(hist.iloc[-1])
    flows = _ttm(t, info, inc, cf, row)
    ebitda, fcf0 = flows["ebitda"], flows["fcf0"]
    sector, industry = info.get("sector") or "", info.get("industry") or ""
    # banks, insurers and lenders: valued on book value and ROE, not cash flow (see analyse_bank)
    is_bank = sector == "Financial Services" and (
        any(k in industry for k in ("Bank", "Insurance", "Mortgage")) or not np.isfinite(ebitda)
        or not np.isfinite(fcf0) or fcf0 <= 0)
    return _to_price_ccy({"kind": "bank" if is_bank else "company", "sector": sector, "industry": industry,
            "common_equity": row(bs, "Common Stock Equity", "Stockholders Equity"),
            "ni_common": flows["ni_common"], "flow_basis": flows["basis"], "consensus": _consensus(t, flows["revenue"], info),
            "fcf_margins": flows.get("margins", []), "pre_wc_margins": flows.get("pre_wc_margins", []),
            "dividend": float(info.get("dividendRate") or 0.0),"name": info.get("shortName", ticker), "ticker": ticker, "hist": hist, "ohlc": ohlc,
            "price": float(hist.iloc[-1]), "shares": float(shares),
            "beta": float(info.get("beta") or 1.0),
            "currency": info.get("currency", ""), "fin_currency": info.get("financialCurrency", ""),
            "debt": row(bs, "Total Debt"),
            # cash + short-term investments (Alphabet: $56B cash + $209B marketable securities)
            "cash": row(bs, "Cash Cash Equivalents And Short Term Investments", "Cash And Cash Equivalents"),
            "balance_date": str(bs.columns.max().date()) if not bs.empty else "",
            "revenue": flows["revenue"], "ebitda": ebitda, "net_income": flows["net_income"],
            "equity": row(bs, "Stockholders Equity", "Common Stock Equity"),
            "fcf0": fcf0, "fcf_hist": flows["fcf_hist"],
            "news": [x for x in news if x],
            "source": f"yfinance, pulled {date.today().isoformat()} · {flows['basis']}", "synthetic": False} | _fx_fix(info))


def _ttm(t, info, inc, cf, row):
    """Revenue, EBITDA, net income and free cash flow for the LAST 12 MONTHS, not the last fiscal year.
    The fiscal year can be up to a year old (Broadcom in Dec 2026: FY ended Oct 2025, net income $23B,
    while the last 12 months earned $45B). Sum of the last 4 quarterly statements; when Yahoo's summary
    already includes a newer quarter (results announced, 10-Q not yet parsed), its 12-month figures win."""
    out = {"revenue": row(inc, "Total Revenue", "Operating Revenue"), "ebitda": row(inc, "EBITDA", "Normalized EBITDA"),
           "net_income": row(inc, "Net Income"), "ni_common": row(inc, "Net Income Common Stockholders", "Net Income"),
           "fcf0": row(cf, "Free Cash Flow"),
           "fcf_hist": cf.loc["Free Cash Flow"].dropna().astype(float).tolist() if "Free Cash Flow" in cf.index else [],
           "basis": f"fiscal year to {inc.columns.max().date()}" if not inc.empty else "fiscal year"}
    try:      # free cash flow margin of each fiscal year (for the normalised starting cash flow)
        rn = next((n for n in ("Total Revenue", "Operating Revenue") if n in inc.index), None)
        rv = inc.loc[rn] if rn else None
        fc = cf.loc["Free Cash Flow"] if "Free Cash Flow" in cf.index else None
        out["margins"] = [float(fc[c] / rv[c]) for c in sorted(inc.columns, reverse=True)[:3]
                          if rv is not None and fc is not None and c in fc.index and pd.notna(fc[c]) and pd.notna(rv[c]) and rv[c]]
        # the same margin before working capital (Grab: a growing loan book eats the operating cash flow)
        wc = cf.loc["Change In Working Capital"] if "Change In Working Capital" in cf.index else None
        out["pre_wc_margins"] = [float((fc[c] - wc[c]) / rv[c]) for c in sorted(inc.columns, reverse=True)[:3]
                                 if rv is not None and fc is not None and wc is not None and c in fc.index and c in wc.index
                                 and pd.notna(fc[c]) and pd.notna(wc[c]) and pd.notna(rv[c]) and rv[c]]
    except Exception:
        out["margins"], out["pre_wc_margins"] = [], []
    try:
        qi, qc = t.quarterly_income_stmt, t.quarterly_cashflow
        last_fy = inc.columns.max() if not inc.empty else None
        if qi.empty or (last_fy is not None and qi.columns.max() <= last_fy):
            return out
        cols = sorted(qi.columns, reverse=True)[:4]

        def q4(df, *names):
            for n in names:
                if n in df.index:
                    v = df.loc[n, [c for c in cols if c in df.columns]]
                    if len(v) == 4 and v.notna().all():
                        return float(v.sum())
            return np.nan
        ttm = {"revenue": q4(qi, "Total Revenue", "Operating Revenue"), "ebitda": q4(qi, "EBITDA", "Normalized EBITDA"),
               "net_income": q4(qi, "Net Income"), "ni_common": q4(qi, "Net Income Common Stockholders", "Net Income"),
               "fcf0": q4(qc, "Free Cash Flow")}
        end = cols[0]
        mrq = info.get("mostRecentQuarter")
        if mrq and pd.Timestamp(mrq, unit="s") > end + pd.Timedelta(days=20):   # a newer quarter is out
            for k, f in (("revenue", "totalRevenue"), ("ebitda", "ebitda"), ("net_income", "netIncomeToCommon"),
                         ("ni_common", "netIncomeToCommon")):
                if info.get(f):
                    ttm[k] = float(info[f])
            end = pd.Timestamp(mrq, unit="s")
            out["basis"] = (f"last 12 months to {end.date()} (free cash flow to {cols[0].date()}, "
                            f"the latest quarterly filing)")
        else:
            out["basis"] = f"last 12 months to {end.date()}"
        for k, v in ttm.items():
            if np.isfinite(v):
                out[k] = v
        if np.isfinite(ttm["fcf0"]):
            out["fcf_hist"] = [ttm["fcf0"]] + out["fcf_hist"]
            out["ttm_fcf_margin"] = ttm["fcf0"] / q4(qi, "Total Revenue", "Operating Revenue")
            wc4 = q4(qc, "Change In Working Capital")
            if np.isfinite(wc4):
                out["ttm_pre_wc_margin"] = (ttm["fcf0"] - wc4) / q4(qi, "Total Revenue", "Operating Revenue")
    except Exception:
        pass
    if "ttm_fcf_margin" in out:
        out["margins"] = [out["ttm_fcf_margin"]] + out.get("margins", [])
    if np.isfinite(out.get("ttm_pre_wc_margin", np.nan)):
        out["pre_wc_margins"] = [out["ttm_pre_wc_margin"]] + out.get("pre_wc_margins", [])
    return out


def normalised_fcf(c):
    """Starting cash flow = last-12-month revenue x the MEDIAN free-cash-flow margin of the last 12 months and the
    last 3 fiscal years. One year of record capex (Alphabet 2026: FCF margin 4% vs ~20% before) or a one-off
    payment (Coca-Cola's Fairlife payout) then no longer sets the value of every future year."""
    m = [x for x in c.get("fcf_margins", []) if np.isfinite(x)]
    if len(m) < 2 or not np.isfinite(c.get("revenue", np.nan)):
        return c["fcf0"]
    return float(np.median(m) * c["revenue"])


def peer_fcf_margin(peers):
    """Long-run free-cash-flow margin for a company not yet making cash: the median of its competitors that do,
    kept between 5% and 25%."""
    try:
        m = (peers["fcf0"] / peers["revenue"]).replace([np.inf, -np.inf], np.nan).dropna()
        m = m[m > 0]
        if len(m):
            return float(np.clip(m.median(), 0.05, 0.25)), f"median of {len(m)} competitors with positive cash flow"
    except Exception:
        pass
    return 0.10, "10% (no competitor with positive cash flow)"


def fix_negative_fcf(c, peers, margin_lr=0.0):
    """A DCF needs a positive starting cash flow. When it is negative, in this order:
    1. cash before working capital - capex (median margin of the last 12 months + 3 years) x revenue, if positive:
       a lender or marketplace whose loan book / receivables grow (Grab) is not burning cash, it is investing it;
    2. otherwise (a real loss-maker: Rivian) project revenue with the growth path; each year's cash flow moves in
       a straight line from today's burn (in dollars, not as a margin: a startup tripling revenue does not triple
       its burn) to revenue x a long-run margin by year 5 (default: competitors' median).
    The chosen route is in c['fcf_mode'] and shown to the user."""
    if c.get("kind") == "bank" or not np.isfinite(c.get("fcf0", np.nan)) or c["fcf0"] > 0:
        return
    rev = c.get("revenue", np.nan)
    if not np.isfinite(rev) or rev <= 0:
        return                                         # no revenue yet: check_inputs explains
    c["fcf_negative"] = c["fcf0"]
    m = [x for x in c.get("pre_wc_margins", []) if np.isfinite(x)]
    if m and np.median(m) > 0 and not (margin_lr and margin_lr > 0):
        c["fcf0"] = float(np.median(m) * rev)
        c["fcf_mode"] = {"mode": "pre_wc", "margin": float(np.median(m)),
                         "text": f"Free cash flow is negative ({c['fcf_negative'] / 1e6:,.0f}M) because working capital "
                                 f"absorbed cash (for lenders and marketplaces: a growing loan book or receivables). "
                                 f"Starting point: cash before working capital minus capex, a {np.median(m):.1%} margin "
                                 f"(median of the last 12 months and 3 years) on {rev / 1e6:,.0f}M revenue."}
        return
    # the burn in dollars: the last 12 months, not the 'normalised' median margin x revenue (Joby: margins of
    # -3,500% from years with almost no revenue x today's revenue = a $25.6B burn instead of the real $0.8B)
    if c.get("fcf_basis") == "normalised" and np.isfinite(c.get("fcf_latest", np.nan)) and c["fcf_latest"] <= 0:
        c["fcf0"] = c["fcf_latest"]
    m0 = c["fcf0"] / rev
    t_def, src_def = peer_fcf_margin(peers)
    target, src = (margin_lr, "your setting") if margin_lr and margin_lr > 0 else (t_def, src_def)
    c["ramp"] = (rev, c["fcf0"], target)
    c["fcf_mode"] = {"mode": "ramp", "start_margin": m0, "target": target, "target_source": src,
                     "target_default": t_def,
                     "text": f"No positive cash flow yet ({c['fcf0'] / 1e6:,.0f}M a year, a {m0:.1%} margin). Revenue grows "
                             f"with the growth path; cash flow moves in a straight line from today's burn to revenue x "
                             f"{target:.1%} by year 5 ({src}) and grows with the terminal rate after."}


def sane_beta(c, peers):
    """Yahoo's beta can be negative or near zero (PDD -0.11, Shell -0.21 in Dec 2026): the cost of equity would
    then sit below a Treasury bond and the DCF breaks. Below 0.3 use the competitors' median beta (1.0 if none)."""
    b = c.get("beta")
    if b is not None and np.isfinite(b) and b >= 0.3:
        return
    try:
        pb = peers["beta"].astype(float)
        pb = pb[pb >= 0.3]
        new, src = (float(pb.median()), f"median of {len(pb)} competitors") if len(pb) else (1.0, "market average")
    except Exception:
        new, src = 1.0, "market average"
    c["beta_note"] = (f"Yahoo's beta {b:.2f} is unusable (it puts the cost of equity below a Treasury bond); "
                      f"using {new:.2f}, the {src}") if b is not None and np.isfinite(b) else f"No beta from Yahoo; using {new:.2f}, the {src}"
    c["beta"] = new


def _consensus(t, base_revenue, info=None):
    """Analysts' revenue growth for the next two fiscal years, measured from the revenue the DCF starts on.
    Yahoo's '0y' row is the fiscal year in progress: if it is almost over (its year-ago revenue is far below
    the last 12 months) the next year ('+1y') is the first forecast year instead."""
    try:
        re_ = t.revenue_estimate
        if re_ is None or re_.empty or not np.isfinite(base_revenue) or base_revenue <= 0:
            return None
        def val(p, c):
            return float(re_.loc[p, c]) if p in re_.index and c in re_.columns and pd.notna(re_.loc[p, c]) else np.nan
        y0, y0_ago, y1 = val("0y", "avg"), val("0y", "yearAgoRevenue"), val("+1y", "avg")
        n = val("0y", "numberOfAnalysts")
        info = info or {}
        fye, mrq = info.get("lastFiscalYearEnd"), info.get("mostRecentQuarter")
        # months of Yahoo's '0y' fiscal year still ahead of the last reported quarter
        left = 12.0 if not (fye and mrq) else 12 - (pd.Timestamp(mrq, unit="s") - pd.Timestamp(fye, unit="s")).days / 30.4
        if not np.isfinite(y0):
            return None
        if left >= 11:                                        # the year just ended: '0y' is entirely ahead
            g1, g2 = y0 / base_revenue - 1, (y1 / y0 - 1) if np.isfinite(y1) else np.nan
        elif left <= 6 and np.isfinite(y1):                   # '0y' is mostly reported: next year is the forecast
            g1, g2 = y1 / y0 - 1, np.nan
        elif np.isfinite(y0_ago) and y0_ago > 0:              # mid-year: the year's growth rate
            g1, g2 = y0 / y0_ago - 1, (y1 / y0 - 1) if np.isfinite(y1) else np.nan
        else:
            return None
        return {"g1": g1, "g2": None if not np.isfinite(g2) else g2, "analysts": int(n) if np.isfinite(n) else None}
    except Exception:
        return None


def default_growth(c):
    """Default growth path: start at the analysts' revenue growth, fade in a straight line to 6% by year 5
    (or stay flat if already below). FCF is assumed to grow with revenue (constant FCF margin)."""
    cons = c.get("consensus")
    if c.get("kind") == "bank":
        return 0.08, 0.01, "analyst assumption (book value growth)"
    if not cons:
        return 0.08, 0.01, "no analyst estimates: 8% placeholder"
    g0 = float(min(max(cons["g1"], -0.2), 1.0))
    target = min(max(g0, G_TERM), 0.06)            # year-5 growth: 6% for fast growers, terminal rate for shrinking ones
    fade = (g0 - target) / 4
    src = f"analysts' revenue growth ({cons['analysts'] or '?'} analysts), moving to {target:.1%} by year 5"
    return g0, fade, src


FIN_KEYS = ("debt", "cash", "revenue", "ebitda", "net_income", "equity", "fcf0", "common_equity", "ni_common")


def _fx_rate(src, dst):
    """Price currency per 1 unit of reporting currency (e.g. CAD->USD), from Yahoo's FX quote."""
    sys.path.insert(0, os.path.dirname(HERE))
    from yf_setup import yf as _yf
    h = _yf().Ticker(f"{src}{dst}=X").history(period="5d")["Close"].dropna()
    return float(h.iloc[-1]) if len(h) else np.nan


def _fx_fix(info):
    """Foreign filers (RY, TM, TSM...) quote the share price in USD but report in CAD/JPY/TWD.
    Returns the FX rate; fetch_live then converts every statement figure into the price currency."""
    cur, fin = info.get("currency") or "", info.get("financialCurrency") or ""
    return {"fx": _fx_rate(fin, cur) if cur and fin and cur != fin else 1.0}


def _to_price_ccy(d):
    fx = d.get("fx", 1.0)
    if fx != 1.0 and np.isfinite(fx):
        for k in FIN_KEYS:
            if isinstance(d.get(k), float):
                d[k] = d[k] * fx
        d["fcf_hist"] = [x * fx for x in d.get("fcf_hist", [])]
        d["converted"] = f"Statements in {d['fin_currency']} converted to {d['currency']} at {fx:.4f}"
        d["fin_currency"] = d["currency"]
    return d


def live_peers(tickers):
    rows = {t: fetch_live(t) for t in tickers}
    return pd.DataFrame({t: {k: d[k] for k in ("price", "shares", "debt", "cash", "ebitda", "fcf0", "beta",
                                                  "net_income", "revenue", "equity", "common_equity", "ni_common")}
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
    if c.get("kind") == "bank":
        need = ["price", "shares", "net_income", "equity"]
        bad = [k for k in need if c.get(k) is None or not np.isfinite(c[k])]
        if bad:
            raise ValueError(f"{c.get('ticker')}: missing inputs {bad} - fill them from the annual report")
        if c["equity"] <= 0:
            raise ValueError(f"{c.get('ticker')}: book value is negative; a book-value model is meaningless here")
        return []
    need = ["price", "shares", "debt", "cash", "revenue", "ebitda", "net_income", "equity", "fcf0"]
    bad = [k for k in need if c.get(k) is None or not np.isfinite(c[k])]
    if bad:
        raise ValueError(f"{c.get('ticker')}: missing inputs {bad} - fill them from the annual report")
    if c["fcf0"] <= 0 and not c.get("ramp"):
        if not np.isfinite(c.get("revenue", np.nan)) or c["revenue"] <= 0:
            raise ValueError(f"{c.get('ticker')}: no revenue yet, so there is no cash flow to value; "
                             f"compare it with its competitors' multiples instead")
        raise ValueError(f"{c.get('ticker')}: free cash flow is {c['fcf0']:,.0f} (<= 0); a DCF is meaningless here")
    warn = []
    if c.get("currency") and c.get("fin_currency") and c["currency"] != c["fin_currency"]:
        warn.append(f"Price in {c['currency']} but financials in {c['fin_currency']}: convert before trusting ratios")
    if c.get("converted"):
        warn.append(c["converted"])
    if c.get("beta_note"):
        warn.append(c["beta_note"])
    return warn


# ---------- 2. Analysis ------------------------------------------------------
def scenario_paths(base):
    """Bear / bull around the company's own base path: each year's growth -/+ 35% of itself (at least 3 points).
    Fixed 4% / 12% paths were meaningless next to a +68% consensus (Broadcom) or a shrinking company."""
    b = np.asarray(base, dtype=float)
    d = np.maximum(0.03, 0.35 * np.abs(b))
    return {"Bear": tuple(b - d), "Base": tuple(b), "Bull": tuple(b + d)}

def analyse(c, peers, growth_path=SCENARIO_PATHS["Base"]):
    mc = c["price"] * c["shares"]
    ke = capm(RF, c["beta"], ERP)
    w = wacc(mc, c["debt"], ke, COST_DEBT, TAX)
    nd = c["debt"] - c["cash"]
    rp = c.get("ramp")
    d = dcf(c["fcf0"], growth_path, w, G_TERM, nd, c["shares"], rp)
    comps = comps_table(peers)
    implied = implied_price_from_comps(c, comps)
    ratios = key_ratios(c["price"], c["shares"], c["debt"], c["cash"], c["revenue"],
                        c["ebitda"], c["net_income"], c["equity"])
    sens = sensitivity(c["fcf0"], growth_path, nd, c["shares"],
                       [w - .01, w, w + .01], [G_TERM - .005, G_TERM, G_TERM + .005], rp)
    scen = {k: dcf(c["fcf0"], p, w, G_TERM, nd, c["shares"], rp)["value_per_share"]
            for k, p in scenario_paths(growth_path).items()}
    try:
        implied_g = reverse_dcf(c["price"], c["fcf0"], w, G_TERM, nd, c["shares"], ramp=rp)
    except ValueError:
        implied_g = np.nan
    return {"wacc": w, "ke": ke, "dcf": d, "comps": comps, "implied": implied, "ratios": ratios,
            "sens": sens, "scenarios": scen, "implied_growth": implied_g, "growth_path": list(growth_path)}


def default_roe_lr(roe, ke):
    """Long-run ROE: half of today's edge over the cost of equity lasts (profitability mean-reverts);
    a company earning less than its cost of equity recovers to it (no value destroyed forever)."""
    return ke + (roe - ke) / 2 if roe > ke else ke


def analyse_bank(c, peers, growth_path=SCENARIO_PATHS["Base"], roe_lr=0.0):
    """Banks / insurers / lenders: excess-return model on common equity, cost of equity from CAPM (no WACC:
    deposits and borrowings are the raw material), peer P/E and P/B, and the ROE the price implies."""
    ke = capm(RF, c["beta"], ERP)
    bv = c["common_equity"] if np.isfinite(c.get("common_equity", np.nan)) and c["common_equity"] > 0 else c["equity"]
    ni = c["ni_common"] if np.isfinite(c.get("ni_common", np.nan)) else c["net_income"]
    roe = ni / bv
    lr = roe_lr if roe_lr and roe_lr > 0 else default_roe_lr(roe, ke)
    d = excess_return(bv, roe, growth_path, ke, G_TERM, c["shares"], lr)
    comps = bank_comps_table(peers)
    implied = bank_implied(c, comps, ni, bv)
    mc = c["price"] * c["shares"]
    ratios = {"Market cap": mc, "P/E": mc / ni if ni > 0 else np.nan, "P/B": mc / bv, "ROE": roe,
              "Book value / share": bv / c["shares"], "Dividend yield": c.get("dividend", 0) / c["price"]}
    kes, gs = [ke - .01, ke, ke + .01], [G_TERM - .005, G_TERM, G_TERM + .005]
    sens = pd.DataFrame([[excess_return(bv, roe, growth_path, k, x, c["shares"], lr)["value_per_share"] for x in gs]
                         for k in kes], index=[f"{k:.1%}" for k in kes], columns=[f"{x:.1%}" for x in gs])
    scen = {k: excess_return(bv, roe, p, ke, G_TERM, c["shares"], lr)["value_per_share"] for k, p in scenario_paths(growth_path).items()}
    return {"kind": "bank", "wacc": ke, "ke": ke, "dcf": d, "comps": comps, "implied": implied, "ratios": ratios,
            "sens": sens, "scenarios": scen, "implied_growth": np.nan, "roe": roe, "book_value": bv, "roe_lr": lr,
            "roe_lr_default": default_roe_lr(roe, ke),
            "implied_roe": reverse_roe(c["price"], bv, growth_path, ke, G_TERM, c["shares"]),
            "growth_path": list(growth_path)}


def tear_sheet_bank(c, a):
    d, r = a["dcf"], a["ratios"]
    up = d["value_per_share"] / c["price"] - 1
    sc = a["scenarios"]
    lines = [f"# {c['name']}: research summary", "", f"*Data: {c['source']}*", "",
             f"- Valued as a financial company ({c.get('industry') or 'bank'}): on book value and the return it earns on it, "
             f"not on cash flow (deposits and borrowings are its raw material).",
             f"- Price {c['price']:.2f}; excess-return value {d['value_per_share']:.2f} ({up:+.0%}); "
             f"cost of equity {a['ke']:.2%}, terminal growth {G_TERM:.1%}.",
             f"- ROE {a['roe']:.1%} today vs cost of equity {a['ke']:.1%}: "
             + ("it earns more than shareholders require." if a["roe"] > a["ke"] else "it earns less than shareholders require.")
             + f" The model moves ROE to {a['roe_lr']:.1%} by year 5 and keeps it there (profitability tends to revert to average).",
             f"- Today's price implies a lasting ROE of {a['implied_roe']:.1%}." if np.isfinite(a["implied_roe"]) else "",
             f"- Bear / base / bull: {sc['Bear']:.2f} / {sc['Base']:.2f} / {sc['Bull']:.2f}.",
             f"- Peer multiples: {a['implied'].min():.2f} to {a['implied'].max():.2f} per share.",
             f"- P/E {r['P/E']:.1f}, P/B {r['P/B']:.2f}, book value {r['Book value / share']:.2f} a share, "
             f"dividend yield {r['Dividend yield']:.1%}.",
             "", "## Assumptions"] + \
            [f"- {k}: {v:.2%} ({src})" for k, (v, src) in assumptions().items() if k not in ("Tax rate", "Pre-tax cost of debt")] + \
            ["", "## Headlines"] + [f"- {n}" for n in c["news"]] + ["", "*Educational, not investment advice.*"]
    return "\n".join(x for x in lines if x is not None)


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
             (f"- Starting cash flow: {c['fcf_mode']['text']}" if c.get("fcf_mode") else None),
             f"- Reverse DCF: today's price implies {a['implied_growth']:.1%} "
             f"{'revenue' if c.get('ramp') else 'FCF'} growth a year for 5 years.",
             f"- Peer-multiple range: {a['implied'].min():.2f} to {a['implied'].max():.2f} per share.",
             f"- P/E {r['P/E']:.1f}, EV/EBITDA {r['EV/EBITDA']:.1f}, EBITDA margin {r['EBITDA margin']:.1%}, "
             f"ROE {r['ROE']:.1%}, net debt/EBITDA {r['Net debt/EBITDA']:.1f}.",
             "", "## Assumptions"] + \
            [f"- {k}: {v:.2%} ({src})" for k, (v, src) in assumptions().items()] + \
            ["", "## Headlines"] + [f"- {n}" for n in c["news"]] + \
            ["", "*Educational, not investment advice.*"]
    text = "\n".join(x for x in lines if x is not None)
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
