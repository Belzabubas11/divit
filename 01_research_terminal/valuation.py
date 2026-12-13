"""Project 1 core: DCF, WACC, comps. Pure functions, no network, easy to test."""
import numpy as np
import pandas as pd


# ---------- 1. Cost of capital ----------------------------------------------
def capm(rf, beta, erp):
    """Cost of equity = risk-free + beta x equity risk premium."""
    return rf + beta * erp


def wacc(mkt_cap, debt, cost_equity, cost_debt, tax):
    """Weighted average cost of capital with after-tax debt."""
    v = mkt_cap + debt
    return mkt_cap / v * cost_equity + debt / v * cost_debt * (1 - tax)


# ---------- 2. DCF ----------------------------------------------------------
def project_fcf(fcf0, growth_path, ramp=None):
    """Grow last year's free cash flow by a list of yearly growth rates.
    ramp = (revenue0, fcf0, margin): for a company with no positive cash flow yet, revenue grows by the path and
    year t's cash flow moves in a straight line from fcf0 (today's burn) to revenue_t x margin at the last year."""
    gp = np.cumprod(1 + np.asarray(growth_path, dtype=float))
    if ramp is not None:
        rev0, f0, m = ramp
        w = np.arange(1, len(gp) + 1) / len(gp)
        return (1 - w) * f0 + w * rev0 * gp * m
    return fcf0 * gp


def dcf(fcf0, growth_path, wacc_, g, net_debt, shares, ramp=None):
    """Two-stage DCF. Returns a dict with every step so you can audit it."""
    if wacc_ <= g:
        raise ValueError("WACC must exceed terminal growth, or the terminal value explodes")
    fcf = project_fcf(fcf0, growth_path, ramp)
    t = np.arange(1, len(fcf) + 1)
    disc = (1 + wacc_) ** t                        # end-of-year discounting
    pv_fcf = fcf / disc
    tv = fcf[-1] * (1 + g) / (wacc_ - g)           # Gordon growth terminal value
    pv_tv = tv / disc[-1]
    ev = pv_fcf.sum() + pv_tv
    equity = ev - net_debt
    return {"fcf": fcf, "pv_fcf": pv_fcf, "discount_factor": 1 / disc,
            "terminal_value": tv, "pv_terminal": pv_tv,
            "enterprise_value": ev, "equity_value": equity,
            "value_per_share": equity / shares, "tv_share_of_ev": pv_tv / ev}


def sensitivity(fcf0, growth_path, net_debt, shares, waccs, gs, ramp=None):
    """Value per share across WACC (rows) and terminal growth (columns)."""
    out = pd.DataFrame(index=[f"{w:.1%}" for w in waccs],
                       columns=[f"{x:.1%}" for x in gs], dtype=float)
    for w in waccs:
        for x in gs:
            out.loc[f"{w:.1%}", f"{x:.1%}"] = dcf(fcf0, growth_path, w, x, net_debt, shares, ramp)["value_per_share"]
    return out


def reverse_dcf(price, fcf0, wacc_, g, net_debt, shares, years=5, ramp=None):
    """Extension 3: flat FCF growth the market is pricing in (bisection on [-50%, +100%])."""
    f = lambda x: dcf(fcf0, [x] * years, wacc_, g, net_debt, shares, ramp)["value_per_share"] - price
    lo, hi = -0.5, 1.0
    flo, fhi = f(lo), f(hi)
    if flo * fhi > 0:
        raise ValueError("f(a) and f(b) must have different signs")   # same error brentq raised
    for _ in range(200):                                                # value per share rises with growth
        mid = (lo + hi) / 2
        fm = f(mid)
        if fm == 0 or hi - lo < 1e-15:
            break
        if (fm < 0) == (flo < 0):
            lo, flo = mid, fm
        else:
            hi = mid
    return (lo + hi) / 2


# ---------- 3. Comparable companies ----------------------------------------
def comps_table(peers: pd.DataFrame) -> pd.DataFrame:
    """peers needs columns: price, shares, debt, cash, ebitda, net_income, revenue. Index = ticker."""
    p = peers.copy()
    p["mkt_cap"] = p.price * p.shares
    p["ev"] = p.mkt_cap + p.debt - p.cash
    p["EV/EBITDA"] = p.ev / p.ebitda
    p["P/E"] = p.mkt_cap / p.net_income
    p["EV/Sales"] = p.ev / p.revenue
    return p[["mkt_cap", "ev", "EV/EBITDA", "P/E", "EV/Sales"]]


def implied_price_from_comps(target: dict, table: pd.DataFrame) -> pd.Series:
    """Apply peer MEDIAN multiples to the target's own metrics. Median resists outliers."""
    med = table[["EV/EBITDA", "P/E", "EV/Sales"]].median()
    net_debt = target["debt"] - target["cash"]
    return pd.Series({
        "EV/EBITDA": (med["EV/EBITDA"] * target["ebitda"] - net_debt) / target["shares"],
        "P/E": med["P/E"] * target["net_income"] / target["shares"],
        "EV/Sales": (med["EV/Sales"] * target["revenue"] - net_debt) / target["shares"],
    })


# ---------- 4. Ratios for the tear sheet -----------------------------------
def key_ratios(price, shares, debt, cash, revenue, ebitda, net_income, equity):
    mc = price * shares
    ev = mc + debt - cash
    return {"Market cap": mc, "Enterprise value": ev, "P/E": mc / net_income,
            "EV/EBITDA": ev / ebitda, "EV/Sales": ev / revenue,
            "EBITDA margin": ebitda / revenue, "Net margin": net_income / revenue,
            "ROE": net_income / equity, "Net debt/EBITDA": (debt - cash) / ebitda}


# ---------- 5. Banks and other lenders: excess-return model + book multiples ----------
# EBITDA and free cash flow mean little for a bank (deposits are its raw material, not financing), so banks are
# valued on book value and the return they earn on it (the standard "residual income" / excess-return model).
def excess_return(bv0, roe, growth_path, ke, g, shares, roe_lr=None):
    """Value = book value today + PV of (ROE - cost of equity) x book value, 5 years + terminal.
    ROE moves in a straight line from today's to the long-run ROE (roe_lr) by year 5 and stays there.
    Book value grows by growth_path, then by g forever. Same dict keys as dcf() so the page can share code."""
    if ke <= g:
        raise ValueError("Cost of equity must exceed terminal growth, or the terminal value explodes")
    gp = np.asarray(growth_path, dtype=float)
    bv_start = bv0 * np.concatenate([[1.0], np.cumprod(1 + gp)[:-1]])    # book value at the start of each year
    lr = roe if roe_lr is None else roe_lr
    roes = np.linspace(roe, lr, len(gp))
    er = (roes - ke) * bv_start                                            # profit above the shareholders' required return
    t = np.arange(1, len(gp) + 1)
    disc = (1 + ke) ** t
    pv = er / disc
    bv5 = bv0 * np.prod(1 + gp)
    tv = (lr - ke) * bv5 / (ke - g)
    pv_tv = tv / disc[-1]
    equity = bv0 + pv.sum() + pv_tv
    return {"fcf": er, "pv_fcf": pv, "discount_factor": 1 / disc, "terminal_value": tv, "pv_terminal": pv_tv,
            "enterprise_value": equity, "equity_value": equity, "value_per_share": equity / shares,
            "tv_share_of_ev": pv_tv / equity if equity else np.nan, "book_value": bv0, "book_start": bv_start,
            "roe_path": roes}


def reverse_roe(price, bv0, growth_path, ke, g, shares):
    """The ROE today's price implies (value rises with ROE: bisection on [-50%, +100%])."""
    f = lambda r: excess_return(bv0, r, growth_path, ke, g, shares)["value_per_share"] - price
    lo, hi = -0.5, 1.0
    if f(lo) * f(hi) > 0:
        return np.nan
    for _ in range(100):
        mid = (lo + hi) / 2
        if (f(mid) < 0) == (f(lo) < 0):
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def bank_comps_table(peers: pd.DataFrame) -> pd.DataFrame:
    p = peers.copy()
    eq = p["common_equity"].where(p["common_equity"] > 0, p.equity) if "common_equity" in p else p.equity
    ni = p["ni_common"].fillna(p.net_income) if "ni_common" in p else p.net_income
    p["mkt_cap"] = p.price * p.shares
    p["P/E"] = p.mkt_cap / ni
    p["P/B"] = p.mkt_cap / eq
    p["ROE"] = ni / eq
    return p[["mkt_cap", "P/E", "P/B", "ROE"]]


def bank_implied(target: dict, table: pd.DataFrame, ni, bv) -> pd.Series:
    """Peer MEDIAN P/E and P/B (loss-makers and negative book left out) applied to the target."""
    pe = table["P/E"][table["P/E"] > 0].median()
    pb = table["P/B"][table["P/B"] > 0].median()
    return pd.Series({"P/E": pe * ni / target["shares"] if ni > 0 else np.nan, "P/B": pb * bv / target["shares"]})
