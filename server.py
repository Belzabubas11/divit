"""Web server for the three finance tools + library.
Run:  .venv\\Scripts\\python server.py      then open http://localhost:8520
"""
import io
import os
import sys
import threading
import time

import numpy as np
import pandas as pd
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

ROOT = os.path.dirname(os.path.abspath(__file__))
for d in ("01_research_terminal", "02_statement_engine", "03_fpa_engine"):
    sys.path.insert(0, os.path.join(ROOT, d))
sys.path.insert(0, ROOT)

import terminal as T                       # noqa: E402
from excel_report import valuation_workbook, bank_workbook  # noqa: E402
import engine as E                         # noqa: E402
import yf_loader                           # noqa: E402
import sec_loader                          # noqa: E402
import bank as B                           # noqa: E402
import metrics as MX                       # noqa: E402
import checks as CK                        # noqa: E402
import market_stats                        # noqa: E402
import fpa as F                            # noqa: E402
from excel_model import build_workbook     # noqa: E402

app = FastAPI(title="Finance Projects")


@app.middleware("http")
async def no_cache(request, call_next):
    resp = await call_next(request)
    resp.headers.setdefault("Cache-Control", "no-cache")   # always serve the latest page files
    return resp
LOCK = threading.Lock()                    # terminal.py keeps assumptions as module globals
CACHE: dict = {}
TTL = 3600
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def cached(key, fn):
    hit = CACHE.get(key)
    if hit and time.time() - hit[0] < TTL:
        return hit[1]
    val = fn()
    if val is not None:                      # a failed lookup (None) is tried again next time
        CACHE[key] = (time.time(), val)
    return val


def num(x):
    if x is None:
        return None
    x = float(x)
    return None if not np.isfinite(x) else x


def frame(df, fmt=None):
    df = df.replace([np.inf, -np.inf], np.nan)
    return {"index": [str(i) for i in df.index], "columns": [str(c) for c in df.columns],
            "data": [[num(v) for v in row] for row in df.values]}


# =========================================================== Equity Research Terminal
def _retry(f, *a):
    """yfinance's SQLite cache can be locked by a parallel request ('database is locked'): try again once."""
    try:
        return f(*a)
    except Exception as e:
        if "locked" not in str(e):
            raise
        time.sleep(1.5)
        return f(*a)


def _equity(ticker, peers, offline, rf, erp, g, g0, fade, fcf_basis, beta, roe_lr=0.0, margin_lr=0.0):
    if offline:
        c, pe = T.synthetic_company(), T.synthetic_peers()
    else:
        c = cached(("co", ticker), lambda: _retry(T.fetch_live, ticker))
        pe = cached(("peers", peers), lambda: _retry(T.live_peers, list(peers)))
    c = dict(c)
    c["fcf_latest"] = c["fcf0"]
    c["fcf_basis"] = fcf_basis
    c["fcf_normalised"] = T.normalised_fcf(c) if not c.get("synthetic") else c["fcf0"]
    if fcf_basis == "avg3" and len(c.get("fcf_hist", [])) >= 3:
        c["fcf0"] = float(np.mean(c["fcf_hist"][:3]))
    elif fcf_basis == "normalised":
        c["fcf0"] = c["fcf_normalised"]
    if beta and beta > 0:
        c["beta"] = beta
    else:
        T.sane_beta(c, pe)                          # negative / near-zero Yahoo beta: competitors' median
    T.fix_negative_fcf(c, pe, margin_lr)          # negative cash flow: before working capital, or a margin path
    warns = T.check_inputs(c)
    dg0, dfade, gsrc = T.default_growth(c)
    c["growth_default"] = {"g0": dg0, "fade": dfade, "source": gsrc}
    if g0 is None or g0 <= -0.9:          # not set by the user: start from the analysts' consensus
        g0 = dg0
    if fade is None or fade < 0:
        fade = dfade
    path = [g0 - fade * i for i in range(5)]
    with LOCK:
        T.RF, T.ERP, T.G_TERM = rf, erp, g
        if c.get("kind") == "bank":                # banks, insurers, lenders: book value + ROE, not cash flow
            a = T.analyse_bank(c, pe, growth_path=path, roe_lr=roe_lr)
            tear = T.tear_sheet_bank(c, a)
        else:
            a = T.analyse(c, pe, growth_path=path)
            tear = T.tear_sheet(c, a, path=False)   # no disk write: hosts are read-only
        assumptions = {k: {"value": v, "source": s} for k, (v, s) in T.assumptions().items()}
    return c, pe, a, warns, tear, assumptions, path


@app.get("/api/equity/moves")
def equity_moves(ticker: str = "GOOGL"):
    """Beta, alpha, volatility vs the S&P 500 and the sector companies whose prices move most alike."""
    t = ticker.strip().upper()
    try:
        return cached(("moves", t), lambda: market_stats.analyse(t, rf=T.RF))
    except Exception as e:
        raise HTTPException(422, f"Could not measure price moves: {e}")


def _competitors(t):
    """Top-5 competitors: prebuilt list for every NASDAQ/NYSE stock; other tickers fall back to the price-based ranking."""
    hit = market_stats.competitors(t)
    if hit:
        return hit
    m = cached(("moves", t), lambda: market_stats.analyse(t, rf=T.RF))
    return {"competitors": m["competitors"], "universe": None, "fallback": True}


@app.get("/api/equity/competitors")
def equity_competitors(ticker: str = "GOOGL"):
    try:
        return _competitors(ticker.strip().upper())
    except Exception as e:
        raise HTTPException(422, f"Could not rank competitors: {e}")


def _peers(tk, peers, offline):
    """The peers as given, or (fewer than two given) the company's top-5 competitors, found automatically."""
    pl = tuple(p.strip().upper() for p in peers.split(",") if p.strip() and p.strip().upper() != tk)
    if offline or len(pl) >= 2:
        return pl
    try:
        return tuple(c["ticker"] for c in _competitors(tk)["competitors"])
    except Exception as e:
        raise HTTPException(422, f"Could not find competitors for {tk}: {e}")


@app.get("/api/equity")
def equity(ticker: str = "GOOGL", peers: str = "", offline: bool = False, rf: float = 0.043,
           erp: float = 0.05, g: float = 0.025, g0: float = -1.0, fade: float = -1.0, fcf_basis: str = "normalised",
           beta: float = 0.0, roe_lr: float = 0.0, margin_lr: float = 0.0):
    tk = ticker.strip().upper()
    pl = _peers(tk, peers, offline)
    try:
        c, pe, a, warns, tear, assumptions, path = _equity(tk, pl, offline, rf, erp, g, g0, fade, fcf_basis, beta, roe_lr, margin_lr)
    except Exception as e:
        raise HTTPException(422, f"Could not value {tk}: {e}")
    o = c["ohlc"].dropna()
    candles = [{"time": int(pd.Timestamp(i).timestamp()), "open": round(r.Open, 4), "high": round(r.High, 4),
                "low": round(r.Low, 4), "close": round(r.Close, 4),
                "volume": float(r.Volume) if "Volume" in o.columns and np.isfinite(r.Volume) else 0}
               for i, r in o.iterrows()]
    d = a["dcf"]
    return {
        "name": c["name"], "ticker": c["ticker"], "synthetic": c.get("synthetic", False), "source": c["source"],
        "price": c["price"], "beta": c["beta"], "currency": c.get("currency", ""), "warnings": warns,
        "candles": candles, "news": c["news"],
        "inputs": {k: num(c[k]) for k in ("shares", "debt", "cash", "revenue", "ebitda", "net_income", "equity", "fcf0")},
        "wacc": a["wacc"], "ke": a["ke"], "growth_path": path, "assumptions": assumptions,
        "dcf": {"value_per_share": d["value_per_share"], "enterprise_value": d["enterprise_value"],
                "equity_value": d["equity_value"], "pv_fcf": float(d["pv_fcf"].sum()), "pv_terminal": d["pv_terminal"],
                "tv_share": d["tv_share_of_ev"], "fcf": [float(x) for x in d["fcf"]],
                "pv_fcf_years": [float(x) for x in d["pv_fcf"]]},
        "upside": d["value_per_share"] / c["price"] - 1,
        "sens": frame(a["sens"]), "scenarios": a["scenarios"], "implied_growth": num(a["implied_growth"]),
        "comps": frame(a["comps"]), "implied": {k: num(v) for k, v in a["implied"].items()},
        "ratios": {k: num(v) for k, v in a["ratios"].items()}, "tear_sheet": tear, "peers": list(pl),
        "kind": a.get("kind", "company"), "industry": c.get("industry", ""),
        "growth_default": c.get("growth_default"), "flow_basis": c.get("flow_basis", ""),
        "fcf_options": {"latest": num(c.get("fcf_latest")), "normalised": num(c.get("fcf_normalised")),
                        "margins": [float(x) for x in c.get("fcf_margins", [])]},
        "fcf_mode": c.get("fcf_mode"),
        "bank": {"roe": num(a.get("roe")), "roe_lr": num(a.get("roe_lr")), "roe_lr_default": num(a.get("roe_lr_default")),
                 "implied_roe": num(a.get("implied_roe")), "book_value": num(a.get("book_value")),
                 "roe_path": [float(x) for x in a["dcf"].get("roe_path", [])]} if a.get("kind") == "bank" else None,
    }


@app.get("/api/equity/excel")
def equity_excel(ticker: str = "GOOGL", peers: str = "", offline: bool = False, rf: float = 0.043,
                 erp: float = 0.05, g: float = 0.025, g0: float = -1.0, fade: float = -1.0, fcf_basis: str = "normalised",
                 beta: float = 0.0, roe_lr: float = 0.0, margin_lr: float = 0.0):
    tk = ticker.strip().upper()
    pl = _peers(tk, peers, offline)
    c, pe, a, *_ = _equity(tk, pl, offline, rf, erp, g, g0, fade, fcf_basis, beta, roe_lr, margin_lr)
    buf = io.BytesIO()
    with LOCK:
        T.RF, T.ERP, T.G_TERM = rf, erp, g
        (bank_workbook if a.get("kind") == "bank" else valuation_workbook)(c, pe, a, buf)
    return Response(buf.getvalue(), media_type=XLSX,
                    headers={"Content-Disposition": f'attachment; filename="{c["ticker"]}_valuation.xlsx"'})


# =========================================================== Statement Analysis Engine
FLOWS = ["Revenue", "COGS", "Operating Income", "Interest Expense", "Net Income", "Depreciation",
         "Operating Cash Flow", "Capex"]


def _from_filings(t, quarterly):
    """SEC 10-Q/10-K data first; Yahoo fills single blank cells and replaces it for non-SEC filers."""
    why = None
    try:
        df = sec_loader.from_sec(t, quarterly)
    except sec_loader.SecUnavailable as e:
        df, why = None, str(e)
    if df is not None and any(f["form"].startswith(("20-F", "40-F", "6-K")) for f in df.attrs.get("filings", [])):
        df, why = None, "foreign filer (20-F), Yahoo keeps one currency"
    if df is None or df.shape[1] < (4 if quarterly else 2):
        y = yf_loader.from_yfinance(t, verbose=False, quarterly=quarterly)
        y.attrs = {**y.attrs, "source": "Yahoo Finance", "filings": [],
                   "notes": [f"Yahoo Finance used: {why or 'not an SEC 10-Q/10-K filer'}"] + list(y.attrs.get("notes", []))}
        return y
    if df.attrs.get("kind") == "bank":      # bank lines have no Yahoo twin; optional blanks are shown as —
        return _fill_shares(sec_loader.clean(df), t, quarterly)
    if df.isna().any().any():
        try:
            y = yf_loader.from_yfinance(t, verbose=False, quarterly=quarterly)
        except Exception:
            y = None
        if y is not None:
            filled = {}
            for r in df.index:
                for c in df.columns:
                    if pd.isna(df.loc[r, c]) and c in y.columns and r in y.index and pd.notna(y.loc[r, c]):
                        df.loc[r, c] = y.loc[r, c]
                        filled.setdefault(r, []).append(c)
            df.attrs["notes"] = list(df.attrs.get("notes", [])) + [
                f"{r} not in the filing data for {', '.join(cs)}: taken from Yahoo Finance" for r, cs in filled.items()]
        for r, why in df.attrs.get("soft_zero", {}).items():       # in neither source: the honest value is 0
            blank = df.loc[r].isna()
            if blank.all():                           # partly found: clean() fills the rest from the nearest period
                df.attrs["notes"] = list(df.attrs["notes"]) + [f"{r} set to 0 for {', '.join(df.columns[blank])}: {why}"]
                df.loc[r] = df.loc[r].fillna(0.0)
    out = sec_loader.clean(df)
    if out.drop(index=out.attrs.get("optional", []), errors="ignore").isna().any().any():   # still holes: Yahoo instead
        y = yf_loader.from_yfinance(t, verbose=False, quarterly=quarterly)
        y.attrs = {**y.attrs, "source": "Yahoo Finance", "filings": [],
                   "notes": ["Yahoo Finance used: the SEC filing data is incomplete for this company"] + list(y.attrs.get("notes", []))}
        return y
    return _fill_shares(out, t, quarterly)


def _fill_shares(df, t, quarterly):
    """Shares outstanding and diluted EPS that a company files under its own tags (Berkshire) are not in the SEC
    feed: take Yahoo's for those periods, put on today's split basis by checking them against net income / diluted
    shares, and drop any value that still disagrees (so nothing unchecked reaches the metrics)."""
    ex = df.attrs.get("extras")
    if not ex:
        return df
    need = [c for c in df.columns if c not in ex.get("Shares Outstanding", {}) or c not in ex.get("EPS Diluted", {})]
    if not need:
        return df
    try:
        y = yf_loader.from_yfinance(t, verbose=False, quarterly=quarterly)
    except Exception:
        return df
    yx = y.attrs.get("extras", {})
    ks = (1.0,) + tuple(float(k) for k in sec_loader.SPLITS) + tuple(1.0 / k for k in sec_loader.SPLITS)
    took = {}
    for c in need:
        sh, ni = df.loc["Shares", c] if "Shares" in df.index else None, df.loc["Net Income", c]
        if c not in ex.setdefault("Shares Outstanding", {}) and c in yx.get("Shares Outstanding", {}) and sh:
            v = yx["Shares Outstanding"][c]
            k = min(ks, key=lambda k: abs(v * k / sh - 1))
            if abs(v * k / sh - 1) < 0.10:            # within 10 % of the year's diluted average share count
                ex["Shares Outstanding"][c] = v * k
                took.setdefault("Shares outstanding", []).append(c)
        if c not in ex.setdefault("EPS Diluted", {}) and c in yx.get("EPS Diluted", {}) and sh and ni:
            v, implied = yx["EPS Diluted"][c], ni / sh
            k = min(ks, key=lambda k: abs(v / k - implied))
            if abs(v / k / implied - 1) < 0.05:
                ex["EPS Diluted"][c] = v / k
                took.setdefault("Diluted EPS", []).append(c)
    if took:
        df.attrs["notes"] = list(df.attrs.get("notes", [])) + [
            f"{r} for {', '.join(cs)}: from Yahoo Finance (filed under the company's own tags), checked against "
            f"net income / diluted shares" for r, cs in took.items()]
    return df


def _checked(t):
    """Both tables of a ticker after the accounting checks (checks.py): a value that fails one (assets != liabilities
    + equity, quarters that do not add up to the year, EPS x shares != net income...) is marked unverified, so the
    metrics and the page show it blank instead of a wrong number. Works the same for every company."""
    a = cached(("st", t, False), lambda: _from_filings(t, False))
    try:
        q = cached(("st", t, True), lambda: _from_filings(t, True))
    except Exception:
        q = None
    n = [0]
    res = CK.run(a, q, n)
    return {"annual": CK.apply(a, res, "annual"), "quarterly": CK.apply(q, res, "quarterly"), "results": res, "tests": n[0]}


def _statements(source, ticker, file_bytes, filename, quarterly=False):
    if source == "ticker":
        t = ticker.strip().upper()
        df = cached(("chk", t), lambda: _checked(t))["quarterly" if quarterly else "annual"]
        if df is None:                                # quarterly tables failed to load: show why
            df = cached(("st", t, quarterly), lambda: _from_filings(t, quarterly))
        return df, t, False
    if source == "upload":
        if not file_bytes:
            raise ValueError("No file uploaded")
        bio = io.BytesIO(file_bytes)
        raw = pd.read_excel(bio, index_col=0) if filename.lower().endswith(("xlsx", "xls")) else pd.read_csv(bio, index_col=0)
        return raw, os.path.splitext(filename)[0], False
    troubled = source == "troubled"
    return E.sample_statements(troubled), ("Troubled" if troubled else "Healthy") + " sample (synthetic)", True


def _filed_eps(df):
    """Diluted EPS as filed, without values that failed an accounting check."""
    bad = set((df.attrs.get("unverified") or {}).get("EPS Diluted", []))
    return {c: v for c, v in ((df.attrs.get("extras") or {}).get("EPS Diluted", {}) or {}).items() if c not in bad}


def _eps_sum(qdf, cols):
    """Quarters' diluted EPS as filed, added up; net income / shares only where a quarter has none."""
    f = _filed_eps(qdf)
    return float(sum(f[c] if c in f else float(qdf.loc["Net Income", c]) / float(qdf.loc["Shares", c]) for c in cols))


def _fy_estimate(t, df):
    """The fiscal year in progress (last 10-K year + 1), once at least one of its quarters is filed:
    analyst consensus for the full year (Yahoo), split into the quarters already reported (SEC) and the rest."""
    try:
        qdf, _, _ = _statements("ticker", t, None, "", quarterly=True)
        last_rev = float(df.loc["Revenue"].iloc[-1])
        qr = qdf.loc["Revenue"].astype(float)
        fy_end, q_ends = df.attrs.get("ends", {}).get(df.columns[-1]), qdf.attrs.get("ends", {})
        if fy_end and all(c in q_ends for c in qdf.columns):          # quarters that end after the fiscal year did
            cut = pd.Timestamp(fy_end) + pd.Timedelta(days=20)
            done = [c for c in qdf.columns if pd.Timestamp(q_ends[c]) > cut]
        else:                                        # no dates: the 4 quarters before them must add up to the year
            done = None
            for k in range(1, 4):
                win = qr.iloc[len(qr) - 4 - k: len(qr) - k]
                if len(win) == 4 and abs(win.sum() / last_rev - 1) < 0.005:
                    done = list(qr.index[len(qr) - k:])
                    break
        if not done or len(done) > 3:
            return None
        ya = lambda c: f"{c[:3]}{int(c[3:]) - 1}"                     # "Q3 2026" -> "Q3 2025"
        prev = [ya(c) for c in done]                                  # the same quarters a year earlier
        if not all(c in qdf.columns for c in prev):
            prev = []
        n = len(qdf.columns)
        sm = lambda row, cols: float(qdf.loc[row, cols].astype(float).sum())
        L = qdf.columns[-1]
        inv = qdf.attrs.get("investments", {}).get(L, 0.0)
        ytd = sm("Revenue", done)
        out = {"year": f"FY{int(str(df.columns[-1])[2:]) + 1}", "quarters_reported": len(done),
               "quarters": [done[0], done[-1]], "quarters_prev": [prev[0], prev[-1]] if prev else None,
               "ytd_revenue": ytd, "ytd_op": sm("Operating Income", done), "ytd_fcf": sm("Operating Cash Flow", done) - sm("Capex", done),
               "prev_revenue": sm("Revenue", prev) if prev else None, "prev_op": sm("Operating Income", prev) if prev else None,
               "prev_fcf": sm("Operating Cash Flow", prev) - sm("Capex", prev) if prev else None,
               "ytd_eps": _eps_sum(qdf, done), "prev_eps": _eps_sum(qdf, prev) if prev else None,
               "eps_filed": all(c in _filed_eps(qdf) for c in list(done) + list(prev or [])),
               "one_off": bool(sm("Net Income", done) > 1.2 * sm("Operating Income", done)
                               or (prev and sm("Net Income", prev) > 1.2 * sm("Operating Income", prev))),
               "last_q": L, "last_q_ya": ya(L) if ya(L) in qdf.columns else None,
               "last_q_growth": float(qdf.loc["Revenue", L] / qdf.loc["Revenue", ya(L)] - 1) if ya(L) in qdf.columns else None,
               "net_cash": float(qdf.loc["Cash", L]) + inv - float(qdf.loc["Total Debt", L]),
               "cash": float(qdf.loc["Cash", L]), "investments": inv, "debt": float(qdf.loc["Total Debt", L]),
               "revenue": None, "revenue_growth": None, "rest_revenue": None, "analysts": 0,
               "eps": None, "eps_year_ago": None, "eps_growth": None, "eps_analysts": 0}
        try:                                             # analyst consensus for the full year (Yahoo)
            from yf_setup import yf
            tk = yf().Ticker(t)
            rv, ev = tk.revenue_estimate, tk.earnings_estimate
        except Exception:
            return out
        r = rv.loc["0y"] if rv is not None and "0y" in rv.index else None
        if r is not None and r.get("yearAgoRevenue") and abs(float(r["yearAgoRevenue"]) / last_rev - 1) <= 0.03:
            out.update(revenue=float(r["avg"]), revenue_growth=float(r["avg"]) / last_rev - 1,
                       rest_revenue=float(r["avg"]) - ytd, analysts=int(r.get("numberOfAnalysts") or 0))
        else:
            return out                                   # consensus year does not follow the last filed year
        e = ev.loc["0y"] if ev is not None and "0y" in ev.index else None
        if e is not None and e.get("yearAgoEps") and float(e["yearAgoEps"]) > 0:
            out.update(eps=float(e["avg"]), eps_year_ago=float(e["yearAgoEps"]),
                       eps_growth=float(e["avg"]) / float(e["yearAgoEps"]) - 1, eps_analysts=int(e.get("numberOfAnalysts") or 0))
        return out
    except Exception:
        return None


def _analyse(source, ticker, fb, filename, period):
    """Annual: the engine as is. Quarterly (ticker only): ratios and scores on the quarter x 4
    (annualised run-rate, so ROE/turnover/days read like annual ones); statements stay as reported;
    growth both vs the same quarter a year earlier (YoY) and vs the previous quarter (QoQ)."""
    q = period == "quarter" and source == "ticker"
    df, name, synthetic = _statements(source, ticker, fb, filename, quarterly=q)
    if q and df.shape[1] > 8:                # 12 quarters are read for the TTM metrics; the page shows the last 8
        keep = list(df.columns[-8:])
        df = df.loc[:, keep]
        df.attrs = {**df.attrs, "filings": [f for f in df.attrs.get("filings", []) if f["period"] in keep]}
    notes = list(getattr(df, "attrs", {}).get("notes", []))
    meta = {"data_source": df.attrs.get("source", "") if source == "ticker" else "",
            "filings": df.attrs.get("filings", []) if source == "ticker" else [],
            "investments": df.attrs.get("investments", {}) if source == "ticker" else {},
            # diluted EPS as filed (split-adjusted); the cards fall back to net income / shares only without it
            "eps": {c: v for c, v in _filed_eps(df).items() if c in df.columns} if source == "ticker" else {},
            "unverified": {r: [c for c in cs if c in df.columns]
                           for r, cs in (df.attrs.get("unverified") or {}).items()} if source == "ticker" else {}}
    is_bank = df.attrs.get("kind") == "bank"
    M = B if is_bank else E                  # banks: their own ratios, flags and narrative (bank.py)
    meta["kind"] = "bank" if is_bank else "company"
    if not q and source == "ticker" and not is_bank:
        meta["estimate"] = cached(("est", ticker.strip().upper()), lambda: _fy_estimate(ticker.strip().upper(), df))
    if not q:
        res = M.analyse(df, name=name)
        res["data_notes"] = notes
        res.update(meta)
        return res, name, synthetic, None
    df = M.validate(df)
    ann = df.copy()
    fl = B.FLOWS if is_bank else FLOWS
    ann.loc[fl] = ann.loc[fl] * 4
    res = M.analyse(ann, name=name)
    res["statements"] = df
    if not is_bank:
        res["ratios"].loc["Free cash flow"] = df.loc["Operating Cash Flow"] - df.loc["Capex"]
    res["yoy"] = df / df.shift(4, axis=1).where(df.shift(4, axis=1) != 0) - 1   # vs same quarter last year
    res["yoy"] = res["yoy"].where(df.shift(4, axis=1).notna())
    qoq = df.pct_change(axis=1)
    n = df.shape[1]
    if n >= 5:   # flags and Piotroski: latest quarter vs the same quarter a year earlier (no seasonality)
        res["flags"] = M.red_flags(ann.iloc[:, [n - 5, n - 1]])
        if not is_bank:
            res["piotroski"] = pd.Series({ann.columns[i]: int(E.piotroski(ann.iloc[:, [i - 4, i]]).iloc[0])
                                          for i in range(4, n)})
    rev_yoy = res["yoy"].loc["Revenue"].iloc[-1]
    res["cagr"] = {"Revenue": rev_yoy, "Net Income": res["yoy"].loc["Net Income"].iloc[-1]}
    res["narrative"] = M.narrative(name, res).replace("grew revenue at ", "grew revenue ", 1).replace(" a year,", " year on year,", 1)
    res["data_notes"] = notes
    res.update(meta)
    return res, name, synthetic, qoq


@app.post("/api/statements")
async def statements(source: str = Form("ticker"), ticker: str = Form("GOOGL"), period: str = Form("annual"),
                     file: UploadFile | None = File(None)):
    try:
        fb = await file.read() if file else None
        res, name, synthetic, qoq = _analyse(source, ticker, fb, file.filename if file else "", period)
    except Exception as e:
        raise HTTPException(422, f"Engine stopped: {e}")
    s = res["statements"]
    return {"name": name, "synthetic": synthetic, "years": list(s.columns),
            "period": "quarter" if qoq is not None else "annual", "data_notes": res.get("data_notes", []),
            "source": res.get("data_source", ""), "filings": res.get("filings", []), "investments": res.get("investments", {}), "eps": res.get("eps", {}), "unverified": res.get("unverified", {}), "estimate": res.get("estimate"), "qoq": frame(qoq) if qoq is not None else None,
            "statements": frame(s), "ratios": frame(res["ratios"]), "yoy": frame(res["yoy"]),
            "dupont": frame(res["dupont"]), "cagr": {k: num(v) for k, v in res["cagr"].items()},
            "altman_z": {k: num(v) for k, v in res["altman_z"].items()},
            "piotroski": {k: int(v) for k, v in res["piotroski"].items()},
            "flags": res["flags"], "narrative": res["narrative"], "rules": B.RULES if res.get("kind") == "bank" else E.RULES,
            "balance": E.check_balance(s), "required": B.REQUIRED if res.get("kind") == "bank" else E.REQUIRED,
            "kind": res.get("kind", "company")}


def _prices(t, start):
    """Daily prices since the first fiscal year (Yahoo: Close is split-adjusted, like the engine's share counts),
    SPY for beta and relative strength, and Yahoo's market cap (all share classes)."""
    from yf_setup import yf
    Y = yf()
    tk = Y.Ticker(t)
    hist = _retry(lambda: tk.history(start=start, auto_adjust=False))
    bench = cached(("spy",), lambda: _retry(lambda: Y.Ticker("SPY").history(period="3y", auto_adjust=False)))
    try:
        mc, quote = float(tk.fast_info["marketCap"]), tk.fast_info["currency"]
    except Exception:
        mc, quote = None, None
    return (hist if hist is not None and len(hist) else None), bench, mc, quote, tk


def _metrics(t):
    annual, _, _ = _statements("ticker", t, None, "", quarterly=False)
    try:
        quarterly, _, _ = _statements("ticker", t, None, "", quarterly=True)
    except Exception:
        quarterly = None
    ends = annual.attrs.get("ends", {})
    start = (pd.Timestamp(min(ends.values())) - pd.Timedelta(days=10)).strftime("%Y-%m-%d") if ends else "2019-01-01"
    try:
        hist, bench, mc, quote, tk = _prices(t, start)
    except Exception:
        hist, bench, mc, quote, tk = None, None, None, None, None
    fin = annual.attrs.get("currency")
    if not fin and tk is not None:                # Yahoo-loaded statements: ask Yahoo which currency they are in
        try:
            fin = tk.info.get("financialCurrency")
        except Exception:
            fin = None
    fx = None
    if quote and fin and quote != fin:            # e.g. a USD-quoted ADR with TWD statements: convert the price side
        from yf_setup import yf
        fx = _retry(lambda: yf().Ticker(f"{quote}{fin}=X").history(start=start, auto_adjust=False))
        if fx is None or not len(fx):
            hist, mc = None, None                 # no rate: no valuation rather than a wrong one
    # Yahoo's market cap is kept even when price x reported shares differs (Berkshire reports Class A-equivalent
    # shares, ~1,500 B shares each): past caps are scaled from it, so share classes and ADR ratios cancel out
    out = MX.analyse(annual, quarterly, hist, bench, mc, fx)
    out["currency"] = fin or "USD"
    out["quote_currency"] = quote
    out["price_date"] = str(hist.index[-1].date()) if hist is not None else None
    out["kind"] = annual.attrs.get("kind", "company")
    c = cached(("chk", t), lambda: _checked(t))
    out["checks"] = CK.summary(c["results"], c["tests"])
    return out


@app.get("/api/statements/metrics")
def statements_metrics(ticker: str = "GOOGL"):
    t = ticker.strip().upper()
    try:
        return JSONResponse(cached(("metrics", t), lambda: _metrics(t)))
    except Exception as e:
        raise HTTPException(422, f"Metrics stopped: {e}")


@app.post("/api/statements/excel")
async def statements_excel(source: str = Form("ticker"), ticker: str = Form("GOOGL"), period: str = Form("annual"),
                           file: UploadFile | None = File(None)):
    try:
        fb = await file.read() if file else None
        res, name, _, qoq = _analyse(source, ticker, fb, file.filename if file else "", period)
    except Exception as e:                        # same clear message as the page, not a bare 500
        raise HTTPException(422, f"Engine stopped: {e}")
    buf = io.BytesIO()
    E.write_report(res, buf, name, rules=B.RULES if res.get("kind") == "bank" else None)
    return Response(buf.getvalue(), media_type=XLSX,
                    headers={"Content-Disposition": f'attachment; filename="{name.split()[0]}_report.xlsx"'})


@app.get("/api/statements/template")
def statements_template():
    csv = E.sample_statements().round(1).to_csv(index_label="Line item")
    return Response(csv, media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="statements_template.csv"'})


# =========================================================== FP&A Forecasting Engine
class FpaIn(BaseModel):
    live: dict | None = None
    case: str = "Base"
    threshold: float = 0.05
    closed: int = 3


def _fpa_runs(live):
    scen = dict(F.SCENARIOS)
    scen["Live"] = {k: float((live or {}).get(k, F.SCENARIOS["Base"][k])) for k in F.SCENARIOS["Base"]}
    return scen, F.run_scenarios(scen)


@app.post("/api/fpa")
def fpa(body: FpaIn):
    scen, runs = _fpa_runs(body.live)
    if body.case not in runs:
        raise HTTPException(400, "case must be Worst, Base, Best or Live")
    summ = F.scenario_summary(runs)
    act = runs[body.case]
    budget = runs["Base"]
    actual = F.fake_actuals(budget)
    v = F.variance(budget, actual)
    fl = F.flag_variances(v, body.threshold)
    fy = v.groupby("Line")[["Budget", "Actual"]].sum()
    torn = F.tornado(base=scen[body.case])
    mc = F.monte_carlo(base=scen[body.case], n=1500)
    hist, edges = np.histogram(mc, bins=40)
    roll = F.rolling_forecast(budget, actual, body.closed)
    months = [str(m) for m in F.MONTHS]
    vr = v.reset_index(names="Month")
    vr["Month"] = vr["Month"].astype(str)
    flr = fl.reset_index(names="Month")
    flr["Month"] = flr["Month"].astype(str)
    return {
        "drivers": {k: {"label": F.DRIVER_LABELS[k], **{s: scen[s][k] for s in scen}} for k in F.DRIVER_LABELS},
        "months": months, "case": body.case,
        "revenue": {k: [float(x) for x in f.Revenue] for k, f in runs.items()},
        "ebit": {k: [float(x) for x in f.EBIT] for k, f in runs.items()},
        "summary": frame(summ), "pl": frame(act.T),
        "break_even": F.break_even(act),
        "tornado": {"drivers": [F.DRIVER_LABELS[k] for k in torn.index], "down": [float(x) for x in torn["-10%"]],
                    "up": [float(x) for x in torn["+10%"]]},
        "variance": {"rows": [{k: (num(x) if isinstance(x, (float, np.floating)) else (bool(x) if isinstance(x, (bool, np.bool_)) else x))
                               for k, x in r.items()} for r in flr.to_dict("records")],
                     "total_lines": len(v), "flagged": len(fl),
                     "fy": {ln: {"budget": float(fy.loc[ln, "Budget"]), "actual": float(fy.loc[ln, "Actual"])} for ln in fy.index},
                     "budget_ebit": [float(x) for x in budget.EBIT], "actual_ebit": [float(x) for x in actual.EBIT],
                     "commentary": F.commentary(v), "simulated": True},
        "rolling": {"closed": body.closed, "ebit": float(roll.EBIT.sum()), "budget_ebit": float(budget.EBIT.sum())},
        "monte_carlo": {"bins": [float((edges[i] + edges[i + 1]) / 2) for i in range(len(hist))],
                        "counts": [int(x) for x in hist], "p10": float(mc.quantile(.1)), "p50": float(mc.quantile(.5)),
                        "p90": float(mc.quantile(.9)), "p_loss": float((mc < 0).mean())},
    }


@app.post("/api/fpa/excel")
def fpa_excel(body: FpaIn):
    _, runs = _fpa_runs(body.live)
    r3 = {k: runs[k] for k in ("Worst", "Base", "Best")}
    buf = io.BytesIO()
    build_workbook(r3, F.scenario_summary(r3), F.tornado(), buf, runs["Base"], F.fake_actuals(runs["Base"]))
    return Response(buf.getvalue(), media_type=XLSX, headers={"Content-Disposition": 'attachment; filename="FPA_Model.xlsx"'})


# =========================================================== static site
WEB = os.path.join(ROOT, "web")


_ETAGS = {}


def _etag(path):
    """ETag from the file's bytes: Vercel gives every deployed file the same date, so the default
    (size + date) ETag let browsers keep an old page after a deploy."""
    if path not in _ETAGS:
        import hashlib
        with open(path, "rb") as f:
            _ETAGS[path] = '"' + hashlib.md5(f.read()).hexdigest()[:20] + '"'
    return _ETAGS[path]


@app.get("/")
def index():
    p = os.path.join(WEB, "index.html")
    return FileResponse(p, headers={"Cache-Control": "public, max-age=0, must-revalidate, s-maxage=31536000", "ETag": _etag(p)})


class _Static(StaticFiles):
    def file_response(self, full_path, stat_result, scope, status_code=200):
        r = super().file_response(full_path, stat_result, scope, status_code)
        r.headers["etag"] = _etag(str(full_path))
        versioned = b"v=" in (scope.get("query_string") or b"")
        # browser: a year for ?v= files (a new version is a new URL), else ask again; edge: until the next deploy
        r.headers["cache-control"] = ("public, max-age=31536000, immutable" if versioned
                                      else "public, max-age=0, must-revalidate, s-maxage=31536000")
        return r


app.mount("/", _Static(directory=WEB), name="web")


@app.exception_handler(HTTPException)
async def http_err(_, exc):
    return JSONResponse({"error": exc.detail}, status_code=exc.status_code)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("PORT", 8520)))
